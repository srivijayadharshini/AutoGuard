"""Registration -> live monitoring -> fault alert -> owner response -> service-centre notification.

This module is framework-independent (no FastAPI imports) so it can be unit-tested directly.
main.py / workflow_routes.py only wire it to HTTP and to the live telemetry list.

Existing AutoGuard agents (ML detector, diagnosis agent, scheduler constants) are reused unchanged.
"""
import os
import random
import re
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone

import workflow_db as wdb
from database import log_event, save_email_notification
from email_templates import center_request_email, owner_alert_email, owner_confirmation_email
from mailer import active_provider, send_rich_email
from pdf_reports import build_pdf, pdf_filename
from service_scheduler import (SERVICE_CENTERS, determine_preferred_center, determine_service_type,
                               generate_service_slots)

FUEL_TYPES = ["Petrol", "Diesel", "Electric", "Hybrid", "CNG"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,17}$")
VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
REG_RE = re.compile(r"^[A-Z0-9]{4,14}$")

_check_lock = threading.Lock()
_streaks = {}


# ------------------------------------------------------------------ configuration

def env_int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def public_url():
    return (os.getenv("AUTOGUARD_PUBLIC_URL") or "http://localhost:5173").rstrip("/")


def respond_url(token):
    return f"{public_url()}/?respond={token}"


def expiry_hours():
    return env_int("AUTOGUARD_REQUEST_EXPIRY_HOURS", 72)


def confirm_cycles():
    return max(1, env_int("AUTOGUARD_FAULT_CONFIRM_CYCLES", 2))


def watch_interval():
    return max(2, env_int("AUTOGUARD_FAULT_CHECK_SECONDS", 5))


def decline_cooldown_minutes():
    return env_int("AUTOGUARD_DECLINE_COOLDOWN_MIN", 60)


def demo_tools_enabled():
    return (os.getenv("AUTOGUARD_DEMO_TOOLS", "1").strip().lower() in ("1", "true", "yes", "on"))


def tz_label():
    return os.getenv("AUTOGUARD_TIMEZONE_LABEL", "IST")


def data_note():
    return os.getenv("AUTOGUARD_DATA_SOURCE_NOTE", "Telemetry source: AutoGuard prototype simulation")


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.isoformat()


# ------------------------------------------------------------------ formatting

def fmt_slot(slot, short=False):
    if not slot:
        return "Not scheduled"
    dt = datetime.strptime(slot, "%Y-%m-%d %H:%M")
    if short:
        return dt.strftime("%d %b, %I:%M %p").lstrip("0")
    return f'{dt.strftime("%a, %d %b %Y, %I:%M %p")} ({tz_label()})'


def fmt_iso(value):
    if not value:
        return ""
    dt = datetime.fromisoformat(value)
    return f'{dt.astimezone().strftime("%d %b %Y, %I:%M %p")} ({tz_label()})'


# ------------------------------------------------------------------ registration

class ValidationFailed(ValueError):
    def __init__(self, errors):
        super().__init__("Validation failed")
        self.errors = errors


def normalize_registration(value):
    return re.sub(r"[\s\-]", "", str(value or "")).upper()


def validate_registration(payload):
    """Return (clean_record_without_ids, errors)."""
    errors = {}
    g = lambda k: str(payload.get(k, "") if payload.get(k) is not None else "").strip()  # noqa: E731

    reg = normalize_registration(payload.get("registration_number"))
    if not REG_RE.match(reg):
        errors["registration_number"] = "Enter the number plate using 4-14 letters/digits (e.g. TN37AB1234)."

    name = g("owner_name")
    if not 2 <= len(name) <= 80:
        errors["owner_name"] = "Owner name must be 2-80 characters."

    email = g("owner_email").lower()
    if not EMAIL_RE.match(email) or len(email) > 254:
        errors["owner_email"] = "Enter a valid email address - service alerts are sent here."

    phone = g("owner_phone")
    if phone and not PHONE_RE.match(phone):
        errors["owner_phone"] = "Enter a valid phone number (digits, spaces, dashes, optional +)."

    make, model = g("make"), g("model")
    if not 1 <= len(make) <= 40:
        errors["make"] = "Enter the vehicle make."
    if not 1 <= len(model) <= 40:
        errors["model"] = "Enter the vehicle model."

    try:
        year = int(payload.get("year"))
        if not 1990 <= year <= datetime.now().year + 1:
            raise ValueError
    except (TypeError, ValueError):
        year = None
        errors["year"] = f"Enter a model year between 1990 and {datetime.now().year + 1}."

    fuel = g("fuel_type")
    if fuel not in FUEL_TYPES:
        errors["fuel_type"] = "Choose a fuel type."

    try:
        odo = int(payload.get("odometer_km") if payload.get("odometer_km") not in (None, "") else 0)
        if not 0 <= odo <= 2_000_000:
            raise ValueError
    except (TypeError, ValueError):
        odo = 0
        errors["odometer_km"] = "Odometer must be a number between 0 and 2,000,000 km."

    vin = g("vin").upper()
    if vin and not VIN_RE.match(vin):
        errors["vin"] = "VIN must be 17 characters (letters/digits, no I, O or Q)."

    city = g("city")
    if not 2 <= len(city) <= 60:
        errors["city"] = "Enter the city where the vehicle is based."

    center_id = g("preferred_center_id")
    if center_id and center_id not in {c["id"] for c in SERVICE_CENTERS}:
        errors["preferred_center_id"] = "Choose one of the listed service centres."

    clean = {
        "registration_number": reg, "vin": vin, "make": make, "model": model, "year": year,
        "fuel_type": fuel, "odometer_km": odo, "owner_name": name, "owner_email": email,
        "owner_phone": phone, "city": city, "preferred_center_id": center_id,
    }
    return clean, errors


def _initial_telemetry():
    """Healthy starting readings for a newly registered vehicle (live engine takes over from here)."""
    return {
        "temp": round(random.uniform(40, 50), 1),
        "vibration": round(random.uniform(1.4, 2.4), 2),
        "rpm": random.randint(1100, 1800),
        "voltage": round(random.uniform(13.0, 13.6), 2),
    }


def attach_to_fleet(reg, vehicles, refresh):
    """Create the in-memory live-telemetry vehicle for a registered record and add it to the fleet."""
    live = {
        "id": reg["vehicle_id"],
        "model": f'{reg["make"]} {reg["model"]}',
        "location": reg["city"],
        "registration_number": reg["registration_number"],
        **_initial_telemetry(),
    }
    refresh(live)
    vehicles.append(live)
    return live


def register_vehicle(payload, vehicles, refresh):
    clean, errors = validate_registration(payload)
    if errors:
        raise ValidationFailed(errors)
    if wdb.get_registered_by_registration(clean["registration_number"]):
        raise ValidationFailed({"registration_number": "This registration number is already registered."})
    number = wdb.next_vehicle_number(v["id"] for v in vehicles)
    record = {"vehicle_id": f"AG-{number}", **clean, "registered_at": iso(utcnow())}
    try:
        wdb.create_registered_vehicle(record)
    except ValueError as exc:
        raise ValidationFailed({"registration_number": str(exc)}) from exc
    live = attach_to_fleet(record, vehicles, refresh)
    log_event("Vehicle registered", f'{record["vehicle_id"]} | {record["registration_number"]}', record["registered_at"])
    return record, live


def load_registered_into_fleet(vehicles, refresh):
    """On startup: put previously registered vehicles back into the live fleet."""
    existing = {v["id"] for v in vehicles}
    count = 0
    for reg in reversed(wdb.list_registered_vehicles()):
        if reg["vehicle_id"] not in existing:
            attach_to_fleet(reg, vehicles, refresh)
            count += 1
    return count


def set_demo_fault(live, refresh):
    live["temp"] = round(random.uniform(86, 92), 1)
    live["vibration"] = round(random.uniform(7.6, 8.6), 2)
    live["voltage"] = round(random.uniform(11.0, 11.4), 2)
    live["rpm"] = random.randint(2200, 2800)
    refresh(live)


def reset_telemetry(live, refresh):
    live.update(_initial_telemetry())
    refresh(live)


# ------------------------------------------------------------------ slots and centres

def center_by_id(center_id):
    return next((c for c in SERVICE_CENTERS if c["id"] == center_id), None)


def center_capacity(center_id):
    c = center_by_id(center_id)
    return c["capacity_per_slot"] if c else None


def center_with_contact(center_id):
    c = dict(center_by_id(center_id) or {"id": center_id, "name": "AutoGuard Service Centre", "location": ""})
    contact = wdb.list_center_contacts().get(center_id, {})
    c["email"] = contact.get("email") or os.getenv("AUTOGUARD_SERVICE_CENTER_EMAIL", "")
    c["phone"] = contact.get("phone", "")
    return c


def available_slots():
    """Every upcoming slot with per-centre remaining capacity (confirmed bookings deducted)."""
    booked = wdb.booked_counts()
    out = []
    for slot in generate_service_slots():
        dt = datetime.strptime(slot, "%Y-%m-%d %H:%M")
        centers = []
        for c in SERVICE_CENTERS:
            remaining = c["capacity_per_slot"] - booked.get((c["id"], slot), 0)
            centers.append({"center_id": c["id"], "name": c["name"], "location": c["location"],
                            "remaining": max(0, remaining)})
        out.append({"slot": slot, "day": dt.strftime("%a, %d %b"), "time": dt.strftime("%I:%M %p").lstrip("0"),
                    "centers": centers})
    return out


def pick_proposal(preferred_center_id):
    """Earliest free slot, preferring the owner's service centre."""
    order = list(SERVICE_CENTERS)
    if preferred_center_id:
        order.sort(key=lambda c: c["id"] != preferred_center_id)
    for entry in available_slots():
        remaining = {c["center_id"]: c["remaining"] for c in entry["centers"]}
        for c in order:
            if remaining[c["id"]] > 0:
                return c["id"], entry["slot"]
    raise ValueError("No service capacity is available in the upcoming slots.")


# ------------------------------------------------------------------ fault assessment -> request content

_CATEGORY_ORDER = ["temperature", "vibration", "voltage", "rpm", "anomaly"]
_WARNING_TO_CATEGORY = {"High Temperature": "temperature", "Abnormal Vibration": "vibration",
                        "Low Voltage": "voltage", "High RPM": "rpm"}

# Display-only text; the real trigger rules stay in main.detect_early_warnings (>=80, >=7, <=11.5, >=3500).
_READINGS = [
    ("temperature", "Temperature", "temp", "\u00b0C", "\u2265 80 \u00b0C"),
    ("vibration", "Vibration", "vibration", "mm/s", "\u2265 7 mm/s"),
    ("voltage", "Supply voltage", "voltage", "V", "\u2264 11.5 V"),
    ("rpm", "Engine / motor speed", "rpm", "rpm", "\u2265 3,500 rpm"),
]

_OWNER_TEXT = {
    "temperature": "Temperature is running high ({value} \u00b0C; alert level is 80 \u00b0C). This can point to a "
                   "cooling or thermal-management problem.",
    "vibration": "Unusual vibration is being detected ({value} mm/s; alert level is 7 mm/s). This can come from worn "
                 "mounts, bearings or rotating parts.",
    "voltage": "Supply voltage is low ({value} V; alert level is 11.5 V). This can indicate a weak battery or a "
               "charging-system problem.",
    "rpm": "Engine/motor speed is unusually high ({value} rpm; alert level is 3,500 rpm).",
    "anomaly": "AutoGuard's anomaly model flagged an unusual combination of sensor readings.",
}

# (hours_low, hours_high), service name, bay, parts, tools, skills
_REQ = {
    "temperature": {
        "service": "Cooling System Inspection", "hours": (1.5, 2.5), "bay": "Standard bay",
        "parts": ["Coolant (top-up / flush quantity)", "Thermostat", "Coolant hose and clamp set",
                  "Coolant temperature sensor"],
        "tools": ["Cooling-system pressure tester", "OBD-II diagnostic scanner", "Infrared thermometer"],
        "skills": ["Cooling-system technician"],
    },
    "vibration": {
        "service": "Vibration & Mechanical Inspection", "hours": (2.0, 3.5), "bay": "Lift bay",
        "parts": ["Engine / transmission mount set", "Drive-belt and tensioner", "Wheel and hub bearings",
                  "Balancing weights"],
        "tools": ["Vehicle lift", "Vibration analyser / chassis ears", "Torque wrench set", "Wheel balancer"],
        "skills": ["Mechanical / drivetrain technician"],
    },
    "voltage": {
        "service": "Electrical System Inspection", "hours": (1.0, 2.0), "bay": "Standard bay",
        "parts": ["Battery (only if load test fails)", "Alternator drive belt", "Terminal and earth-strap set",
                  "Fuse and relay assortment"],
        "tools": ["Battery load / conductance tester", "Multimeter", "Alternator output tester"],
        "skills": ["Auto-electrical technician"],
    },
    "rpm": {
        "service": "Engine Performance Inspection", "hours": (1.5, 2.5), "bay": "Standard bay",
        "parts": ["Air filter", "Spark plugs / fuel filter (as indicated by scan)", "Throttle-body cleaner"],
        "tools": ["OBD-II diagnostic scanner", "Compression / fuel-pressure gauges"],
        "skills": ["Engine-performance technician"],
    },
    "anomaly": {
        "service": "General Diagnostic Inspection", "hours": (1.0, 1.5), "bay": "Standard bay",
        "parts": ["Consumables as indicated by full diagnostic scan"],
        "tools": ["OBD-II diagnostic scanner", "Multimeter"],
        "skills": ["Diagnostic technician"],
    },
}

_EV_OVERRIDES = {
    "temperature": {
        "parts": ["EV-spec coolant", "Coolant pump (inspect)", "Battery-pack / motor temperature sensor"],
        "tools": ["EV diagnostic scanner", "HV insulation tester", "Infrared thermometer"],
    },
    "voltage": {
        "parts": ["12 V auxiliary battery (only if load test fails)", "DC-DC converter (inspect)",
                  "Terminal and earth-strap set"],
        "tools": ["Battery conductance tester", "EV diagnostic scanner", "Multimeter"],
    },
    "rpm": {
        "service": "Engine Performance Inspection",
        "parts": ["Motor / drivetrain diagnostics (no consumables expected)"],
        "tools": ["EV diagnostic scanner", "HV insulation tester"],
    },
}


def classify_categories(warnings, ml_status):
    cats = [_WARNING_TO_CATEGORY[w["type"]] for w in warnings if w["type"] in _WARNING_TO_CATEGORY]
    if ml_status == "Anomaly":
        cats.append("anomaly")
    return [c for c in _CATEGORY_ORDER if c in cats]


def _hours_text(low, high):
    def f(x):
        return f"{x:g}"
    return f"approx. {f(low)}-{f(high)} hours" if low != high else f"approx. {f(low)} hours"


def estimate_requirements(categories, fuel_type):
    """Indicative parts/tools/time list for the service centre. Deliberately has no prices."""
    categories = categories or ["anomaly"]
    ev = fuel_type == "Electric"
    services, parts, tools, skills, lows, highs = [], [], [], [], [], []
    for cat in categories:
        spec = dict(_REQ[cat])
        if ev and cat in _EV_OVERRIDES:
            spec.update(_EV_OVERRIDES[cat])
        services.append(spec["service"])
        for bucket, key in ((parts, "parts"), (tools, "tools"), (skills, "skills")):
            for item in spec[key]:
                if item not in bucket:
                    bucket.append(item)
        lows.append(spec["hours"][0])
        highs.append(spec["hours"][1])
    # Related checks share set-up time, so combine at 75% of the straight sum (rounded to half hours).
    factor = 1.0 if len(categories) == 1 else 0.75
    low = round(sum(lows) * factor * 2) / 2
    high = round(sum(highs) * factor * 2) / 2
    notes = []
    if ev:
        skills.insert(0, "HV-certified EV technician")
        notes.append("Electric vehicle: HV isolation procedure and HV-certified technician required.")
    if len(categories) > 1:
        notes.append("Multiple systems flagged: inspect in the order listed and re-scan after each repair.")
    notes.append("Parts are items to keep ready, not a confirmed replacement list.")
    return {
        "service_types": services, "labour_text": _hours_text(low, high),
        "bay": "Lift bay" if "vibration" in categories else "Standard bay",
        "parts": parts, "tools": tools, "skills": skills, "notes": notes,
        "categories": categories,
    }


def build_fault_summary(vehicle, diagnosis, warnings, ml_result, fuel_type="Petrol"):
    flagged = {_WARNING_TO_CATEGORY[w["type"]] for w in warnings if w["type"] in _WARNING_TO_CATEGORY}
    telemetry = []
    for cat, label, key, unit, threshold in _READINGS:
        value = vehicle[key]
        telemetry.append({"category": cat, "label": label, "key": key, "unit": unit,
                          "value": f"{value:,}" if key == "rpm" else value,
                          "threshold_text": threshold, "flagged": cat in flagged})
    findings = []
    for cat in classify_categories(warnings, ml_result.get("ml_status")):
        value = vehicle.get({"temperature": "temp", "vibration": "vibration", "voltage": "voltage",
                             "rpm": "rpm"}.get(cat, ""), "")
        findings.append({"category": cat, "owner_text": _OWNER_TEXT[cat].format(value=value)})
    return {
        "telemetry": telemetry, "findings": findings,
        "ml_status": ml_result.get("ml_status", "Normal"), "anomaly_score": ml_result.get("anomaly_score"),
        "recommendations": diagnosis.get("recommendations", []),
        "evidence": diagnosis.get("evidence", []),
        "detected_at": iso(utcnow()),
    }


def needs_immediate_service(diagnosis, vehicle):
    return diagnosis.get("risk_level") == "High" or vehicle.get("status") == "Critical"


# ------------------------------------------------------------------ request lifecycle

def _now_local_slot_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def may_open_new_request(vehicle_id):
    latest = wdb.latest_request_for_vehicle(vehicle_id)
    if latest is None:
        return True
    status = latest["status"]
    if status == "Awaiting Owner":
        return False
    if status == "Expired":
        return True
    if status == "Declined":
        responded = datetime.fromisoformat(latest["responded_at"]) if latest["responded_at"] else utcnow()
        return utcnow() - responded >= timedelta(minutes=decline_cooldown_minutes())
    if status in ("Accepted", "Scheduled"):
        return bool(latest["final_slot"]) and latest["final_slot"] < _now_local_slot_str()
    return True


def create_request(vehicle, reg, diagnosis, warnings, ml_result):
    categories = classify_categories(warnings, ml_result.get("ml_status"))
    requirements = estimate_requirements(categories, reg["fuel_type"])
    fault = build_fault_summary(vehicle, diagnosis, warnings, ml_result, reg["fuel_type"])
    preferred = reg.get("preferred_center_id") or determine_preferred_center(vehicle) or ""
    center_id, slot = pick_proposal(preferred)
    now = utcnow()
    record = {
        "request_id": "SR-" + uuid.uuid4().hex[:8].upper(),
        "token": secrets.token_urlsafe(24),
        "vehicle_id": vehicle["id"], "registration_number": reg["registration_number"],
        "status": "Awaiting Owner", "risk_level": diagnosis.get("risk_level", "High"),
        "health": int(vehicle.get("health", 0)),
        "service_type": determine_service_type(diagnosis),
        "fault": fault, "requirements": requirements,
        "proposed_center_id": center_id, "proposed_slot": slot,
        "created_at": iso(now), "expires_at": iso(now + timedelta(hours=expiry_hours())),
    }
    created = wdb.create_service_request(record)
    log_event("Service request created", f'{created["request_id"]} | {vehicle["id"]} | {slot}', iso(now))
    return created


def build_context(req, reg=None):
    """Everything the PDFs/emails need, assembled from stored records (so reprints always match)."""
    reg = reg or wdb.get_registered_vehicle(req["vehicle_id"])
    if reg is None:
        raise LookupError("Registered vehicle record not found.")
    proposed = center_with_contact(req["proposed_center_id"])
    final = center_with_contact(req["final_center_id"]) if req["final_center_id"] else proposed
    final_slot = req["final_slot"] or req["proposed_slot"]
    priority = "Urgent" if req["risk_level"] == "High" else "High"
    return {
        "request": {k: req[k] for k in ("request_id", "status", "risk_level", "health", "owner_note")},
        "vehicle": {k: reg[k] for k in ("registration_number", "vehicle_id", "vin", "make", "model", "year",
                                         "fuel_type", "odometer_km", "city")},
        "owner": {"name": reg["owner_name"], "email": reg["owner_email"], "phone": reg["owner_phone"]},
        "fault": req["fault"], "requirements": req["requirements"],
        "center_proposed": proposed, "center_final": final,
        "priority_label": priority,
        "respond_url": respond_url(req["token"]),
        "fmt": {
            "proposed_slot": fmt_slot(req["proposed_slot"]), "final_slot": fmt_slot(final_slot),
            "final_slot_short": fmt_slot(final_slot, short=True),
            "expires_at": fmt_iso(req["expires_at"]), "detected_at": fmt_iso(req["fault"].get("detected_at", "")),
        },
        "brand": {"data_note": data_note()},
        "generated_at": fmt_iso(iso(utcnow())),
    }


def _log_email(vehicle_id, slot, recipient_type, recipient, subject, outcome):
    now = iso(utcnow())
    try:
        save_email_notification({"vehicle_id": vehicle_id, "appointment_slot": slot or "-",
                                 "recipient_type": recipient_type, "recipient_email": recipient,
                                 "subject": subject, "status": outcome["status"],
                                 "detail": outcome.get("detail", ""), "created_at": now})
    except Exception:  # history is best-effort; never block the workflow
        pass
    log_event("Email " + outcome["status"], f"{vehicle_id} | {recipient_type} | {recipient}", now)


def send_owner_alert(request_id):
    req = wdb.get_service_request(request_id)
    if req is None:
        raise LookupError("Service request not found.")
    ctx = build_context(req)
    subject, text, html = owner_alert_email(ctx)
    pdf = build_pdf("owner_alert", ctx)
    outcome = send_rich_email(ctx["owner"]["email"], subject, text, html,
                              [(pdf_filename("owner_alert", ctx), pdf, "application/pdf")])
    wdb.update_service_request(
        request_id, owner_alert_status=outcome["status"], owner_alert_detail=outcome["detail"],
        owner_alert_attempts=(req.get("owner_alert_attempts") or 0) + 1,
        owner_alert_last_attempt=iso(utcnow()))
    _log_email(req["vehicle_id"], req["proposed_slot"], "owner_alert", ctx["owner"]["email"], subject, outcome)
    return outcome


def send_center_request(request_id):
    req = wdb.get_service_request(request_id)
    if req is None or req["status"] not in ("Accepted", "Scheduled"):
        raise LookupError("Request has not been accepted by the owner.")
    ctx = build_context(req)
    center = ctx["center_final"]
    if not center.get("email"):
        outcome = {"status": "No contact", "detail": f'No email set for {center["name"]}. Add one under '
                                                       f'Service Requests > Service centre contacts.'}
        wdb.update_service_request(request_id, center_email_status=outcome["status"],
                                   center_email_detail=outcome["detail"])
        log_event("Email No contact", f'{req["vehicle_id"]} | service_center_request | {center["name"]}',
                  iso(utcnow()))
        return outcome
    subject, text, html = center_request_email(ctx)
    pdf = build_pdf("center_jobcard", ctx)
    outcome = send_rich_email(center["email"], subject, text, html,
                              [(pdf_filename("center_jobcard", ctx), pdf, "application/pdf")])
    wdb.update_service_request(request_id, center_email_status=outcome["status"],
                               center_email_detail=outcome["detail"])
    _log_email(req["vehicle_id"], req["final_slot"], "service_center_request", center["email"], subject, outcome)
    return outcome


def send_owner_confirmation(request_id):
    req = wdb.get_service_request(request_id)
    if req is None or req["status"] not in ("Accepted", "Scheduled"):
        raise LookupError("Request has not been accepted by the owner.")
    ctx = build_context(req)
    subject, text, html = owner_confirmation_email(ctx)
    pdf = build_pdf("owner_confirmation", ctx)
    outcome = send_rich_email(ctx["owner"]["email"], subject, text, html,
                              [(pdf_filename("owner_confirmation", ctx), pdf, "application/pdf")])
    wdb.update_service_request(request_id, owner_confirm_status=outcome["status"],
                               owner_confirm_detail=outcome["detail"])
    _log_email(req["vehicle_id"], req["final_slot"], "owner_confirmation", ctx["owner"]["email"], subject, outcome)
    return outcome


def send_confirmation_emails(request_id):
    """Both post-decision emails. One failing never stops the other."""
    results = {}
    for name, fn in (("service_center", send_center_request), ("owner_confirmation", send_owner_confirmation)):
        try:
            results[name] = fn(request_id)
        except Exception as exc:  # keep going; the status is visible and resendable in the UI
            results[name] = {"status": "Failed", "detail": f"{type(exc).__name__}"}
    return results


def resend(request_id, target):
    fns = {"owner_alert": send_owner_alert, "service_center": send_center_request,
           "owner_confirmation": send_owner_confirmation}
    if target not in fns:
        raise ValueError("Unknown resend target.")
    return fns[target](request_id)


def respond_to_request(token, action, slot=None, center_id=None, note=""):
    """Owner decision from the public page. Returns (request, error_tuple_or_None)."""
    note = (note or "").strip()[:500]
    if action not in ("accept", "schedule", "decline"):
        return None, (400, "Unknown action.")
    now_iso = iso(utcnow())
    req = wdb.get_service_request_by_token(token)
    if req is None:
        return None, (404, "This service link is not valid.")

    final_center, final_slot = None, None
    if action == "accept":
        final_center, final_slot = req["proposed_center_id"], req["proposed_slot"]
    elif action == "schedule":
        final_center, final_slot = center_id, slot
        entry = next((e for e in available_slots() if e["slot"] == slot), None)
        if entry is None or not any(c["center_id"] == center_id for c in entry["centers"]):
            return None, (400, "Please choose one of the listed time slots.")
    if action in ("accept", "schedule"):
        valid = {e["slot"] for e in available_slots()}
        if final_slot not in valid:
            return None, (409, "That slot is no longer available. Please choose another time.")

    return wdb.decide_request(token, action, now_iso, center_capacity, final_center, final_slot, note)


# ------------------------------------------------------------------ fault watcher

def run_fault_check(vehicles, assess, force=False):
    """One monitoring cycle over registered vehicles. Returns a list of created request ids.

    A request is only opened after `confirm_cycles()` consecutive high-risk readings (so a single noisy
    sample cannot email an owner), and never while the vehicle already has an open/active request.
    `assess(vehicle)` -> (diagnosis, warnings, ml_result).
    """
    created = []
    with _check_lock:
        wdb.expire_stale_requests(iso(utcnow()))
        registered = {r["vehicle_id"]: r for r in wdb.list_registered_vehicles()}
        for vehicle in vehicles:
            reg = registered.get(vehicle["id"])
            if reg is None:
                _streaks.pop(vehicle["id"], None)
                continue
            diagnosis, warnings, ml_result = assess(vehicle)
            if needs_immediate_service(diagnosis, vehicle):
                _streaks[vehicle["id"]] = _streaks.get(vehicle["id"], 0) + 1
            else:
                _streaks[vehicle["id"]] = 0
                continue
            if not force and _streaks[vehicle["id"]] < confirm_cycles():
                continue
            if not may_open_new_request(vehicle["id"]):
                continue
            try:
                req = create_request(vehicle, reg, diagnosis, warnings, ml_result)
            except ValueError as exc:
                log_event("Service request not created", f'{vehicle["id"]} | {exc}', iso(utcnow()))
                continue
            created.append(req["request_id"])
    return created


def dispatch_pending_emails():
    """Send owner alerts for new requests, retry failed ones (max 3, 2 min apart), and finish any
    post-decision emails that were queued when the server last stopped."""
    sent = []
    for req in wdb.list_service_requests():
        if req["status"] == "Awaiting Owner":
            status = req["owner_alert_status"]
            attempts = req.get("owner_alert_attempts") or 0
            last = req.get("owner_alert_last_attempt") or ""
            due = (status == "Pending"
                   or (status == "Not configured" and active_provider() is not None)
                   or (status == "Failed" and attempts < 3 and last
                       and utcnow() - datetime.fromisoformat(last) >= timedelta(minutes=2)))
            if due:
                send_owner_alert(req["request_id"])
                sent.append((req["request_id"], "owner_alert"))
        elif req["status"] in ("Accepted", "Scheduled"):
            if req["center_email_status"] == "Queued":
                send_center_request(req["request_id"])
                sent.append((req["request_id"], "service_center"))
            if req["owner_confirm_status"] == "Queued":
                send_owner_confirmation(req["request_id"])
                sent.append((req["request_id"], "owner_confirmation"))
    return sent


# ------------------------------------------------------------------ views for the API

def public_view(req, reg):
    """What the owner sees on the public response page (no token, VIN, email or phone)."""
    ctx = build_context(req, reg)
    view = {
        "request_id": req["request_id"], "status": req["status"],
        "vehicle": {"registration_number": reg["registration_number"], "make": reg["make"], "model": reg["model"],
                    "year": reg["year"], "fuel_type": reg["fuel_type"]},
        "owner_first_name": reg["owner_name"].split()[0],
        "risk_level": req["risk_level"], "health": req["health"],
        "findings": [f["owner_text"] for f in req["fault"]["findings"]],
        "readings": req["fault"]["telemetry"],
        "service_types": req["requirements"]["service_types"], "labour_text": req["requirements"]["labour_text"],
        "proposed": {"center_id": req["proposed_center_id"], "center_name": ctx["center_proposed"]["name"],
                     "center_location": ctx["center_proposed"].get("location", ""),
                     "slot": req["proposed_slot"], "slot_label": ctx["fmt"]["proposed_slot"]},
        "expires_at": req["expires_at"], "expires_label": ctx["fmt"]["expires_at"],
        "final": None, "slots": [],
    }
    if req["final_slot"]:
        view["final"] = {"center_id": req["final_center_id"], "center_name": ctx["center_final"]["name"],
                         "center_location": ctx["center_final"].get("location", ""),
                         "slot": req["final_slot"], "slot_label": ctx["fmt"]["final_slot"]}
    if req["status"] == "Awaiting Owner":
        view["slots"] = available_slots()
    return view


def admin_view(req):
    """Row for the dashboard (includes statuses of all three emails)."""
    reg = wdb.get_registered_vehicle(req["vehicle_id"]) or {}
    proposed = center_by_id(req["proposed_center_id"]) or {}
    final = center_by_id(req["final_center_id"]) or {}
    return {
        "request_id": req["request_id"], "vehicle_id": req["vehicle_id"],
        "registration_number": req["registration_number"],
        "vehicle": f'{reg.get("year", "")} {reg.get("make", "")} {reg.get("model", "")}'.strip(),
        "owner_name": reg.get("owner_name", ""), "owner_email": reg.get("owner_email", ""),
        "status": req["status"], "risk_level": req["risk_level"], "health": req["health"],
        "service_type": req["service_type"], "service_types": req["requirements"]["service_types"],
        "labour_text": req["requirements"]["labour_text"],
        "findings": [f["owner_text"] for f in req["fault"]["findings"]],
        "proposed_center": proposed.get("name", ""), "proposed_slot": req["proposed_slot"],
        "final_center": final.get("name", ""), "final_slot": req["final_slot"],
        "owner_note": req["owner_note"],
        "respond_url": respond_url(req["token"]) if req["status"] == "Awaiting Owner" else "",
        "created_at": req["created_at"], "expires_at": req["expires_at"], "responded_at": req["responded_at"],
        "owner_alert": {"status": req["owner_alert_status"], "detail": req["owner_alert_detail"],
                        "attempts": req.get("owner_alert_attempts") or 0},
        "center_email": {"status": req["center_email_status"], "detail": req["center_email_detail"]},
        "owner_confirmation": {"status": req["owner_confirm_status"], "detail": req["owner_confirm_detail"]},
    }
