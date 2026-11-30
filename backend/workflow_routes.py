"""HTTP API for the vehicle-registration -> service-alert workflow.

Mounted by main.py via build_router(). All business logic lives in service_workflow.py.

Public endpoints (no admin key, secured by an unguessable per-request token):
  GET  /api/respond/{token}        details + available slots for the owner page
  POST /api/respond/{token}        accept | schedule | decline
  GET  /api/respond/{token}/pdf    printable summary for the owner
"""
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

import service_workflow as wf
import workflow_db as wdb
from mailer import email_status
from pdf_reports import build_pdf, pdf_filename
from service_scheduler import SERVICE_CENTERS


class RegistrationIn(BaseModel):
    registration_number: str = Field(default="", max_length=40)
    owner_name: str = Field(default="", max_length=120)
    owner_email: str = Field(default="", max_length=254)
    owner_phone: str = Field(default="", max_length=40)
    make: str = Field(default="", max_length=80)
    model: str = Field(default="", max_length=80)
    year: Any = None
    fuel_type: str = Field(default="", max_length=20)
    odometer_km: Any = 0
    vin: str = Field(default="", max_length=40)
    city: str = Field(default="", max_length=120)
    preferred_center_id: str = Field(default="", max_length=20)


class RespondIn(BaseModel):
    action: str = Field(max_length=10)
    slot: Optional[str] = Field(default=None, max_length=20)
    center_id: Optional[str] = Field(default=None, max_length=20)
    note: str = Field(default="", max_length=500)


class ResendIn(BaseModel):
    target: str = Field(max_length=30)


class ContactIn(BaseModel):
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)


def _pdf_response(data, filename, inline=False):
    disposition = "inline" if inline else "attachment"
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'{disposition}; filename="{filename}"',
                             "Cache-Control": "no-store"})


def build_router(vehicles, refresh_vehicle, assess_vehicle):
    router = APIRouter(prefix="/api", tags=["Registration & service workflow"])

    def live_vehicle(vehicle_id):
        return next((v for v in vehicles if v["id"] == vehicle_id), None)

    def require_demo():
        if not wf.demo_tools_enabled():
            raise HTTPException(403, "Demo tools are disabled on this deployment.")

    # ---------------------------------------------------------------- status

    @router.get("/workflow/status")
    def workflow_status():
        return {
            "email": email_status(),
            "public_url": wf.public_url(),
            "check_interval_seconds": wf.watch_interval(),
            "confirm_cycles": wf.confirm_cycles(),
            "request_expiry_hours": wf.expiry_hours(),
            "demo_tools": wf.demo_tools_enabled(),
            "fuel_types": wf.FUEL_TYPES,
            "service_centers": [{"id": c["id"], "name": c["name"], "location": c["location"]}
                                for c in SERVICE_CENTERS],
        }

    # ---------------------------------------------------------------- registration

    @router.post("/registered-vehicles", status_code=201)
    def register_vehicle(payload: RegistrationIn):
        try:
            record, live = wf.register_vehicle(payload.model_dump(), vehicles, refresh_vehicle)
        except wf.ValidationFailed as exc:
            raise HTTPException(422, {"message": "Please correct the highlighted fields.", "errors": exc.errors})
        return {"message": f'{record["registration_number"]} registered and added to live monitoring as '
                           f'{record["vehicle_id"]}.',
                "vehicle": {**record, "health": live["health"], "status": live["status"]}}

    @router.get("/registered-vehicles")
    def list_registered():
        latest = {}
        for r in wdb.list_service_requests():
            latest.setdefault(r["vehicle_id"], r)
        rows = []
        for reg in wdb.list_registered_vehicles():
            live = live_vehicle(reg["vehicle_id"]) or {}
            last = latest.get(reg["vehicle_id"])
            rows.append({**reg,
                         "live": {k: live.get(k) for k in ("temp", "vibration", "rpm", "voltage", "health", "status")},
                         "latest_request": ({"request_id": last["request_id"], "status": last["status"]}
                                            if last else None)})
        return {"vehicles": rows, "total": len(rows)}

    @router.post("/registered-vehicles/{vehicle_id}/simulate-fault")
    def simulate_fault(vehicle_id: str):
        require_demo()
        live = live_vehicle(vehicle_id)
        if live is None or wdb.get_registered_vehicle(vehicle_id) is None:
            raise HTTPException(404, "Registered vehicle not found.")
        wf.set_demo_fault(live, refresh_vehicle)
        return {"message": f"{vehicle_id}: fault readings injected. The monitor will open a service request "
                           f"after {wf.confirm_cycles()} consecutive checks.",
                "live": {k: live[k] for k in ("temp", "vibration", "rpm", "voltage", "health", "status")}}

    @router.post("/registered-vehicles/{vehicle_id}/reset-telemetry")
    def reset_vehicle(vehicle_id: str):
        require_demo()
        live = live_vehicle(vehicle_id)
        if live is None or wdb.get_registered_vehicle(vehicle_id) is None:
            raise HTTPException(404, "Registered vehicle not found.")
        wf.reset_telemetry(live, refresh_vehicle)
        return {"message": f"{vehicle_id}: telemetry reset to healthy readings.",
                "live": {k: live[k] for k in ("temp", "vibration", "rpm", "voltage", "health", "status")}}

    # ---------------------------------------------------------------- service requests (dashboard)

    @router.get("/service-requests")
    def list_requests():
        rows = [wf.admin_view(r) for r in wdb.list_service_requests()]
        counts = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        return {"requests": rows, "counts": counts, "email": email_status()}

    @router.get("/service-requests/{request_id}")
    def get_request(request_id: str):
        req = wdb.get_service_request(request_id)
        if req is None:
            raise HTTPException(404, "Service request not found.")
        return wf.admin_view(req)

    @router.post("/fault-watch/run")
    def run_check_now():
        """Run one monitoring cycle immediately (also the way to trigger the flow without waiting)."""
        created = wf.run_fault_check(vehicles, assess_vehicle, force=True)
        sent = wf.dispatch_pending_emails()
        return {"created_requests": created, "emails_dispatched": [{"request_id": a, "email": b} for a, b in sent]}

    @router.post("/service-requests/{request_id}/resend")
    def resend_email(request_id: str, payload: ResendIn):
        try:
            outcome = wf.resend(request_id, payload.target)
        except LookupError as exc:
            raise HTTPException(409, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"target": payload.target, **outcome}

    @router.get("/service-requests/{request_id}/pdf")
    def request_pdf(request_id: str,
                    kind: str = Query("center_jobcard", pattern="^(owner_alert|owner_confirmation|center_jobcard)$"),
                    inline: bool = False):
        req = wdb.get_service_request(request_id)
        if req is None:
            raise HTTPException(404, "Service request not found.")
        if kind != "owner_alert" and req["status"] not in ("Accepted", "Scheduled"):
            raise HTTPException(409, "This document is available after the owner accepts or schedules an appointment.")
        ctx = wf.build_context(req)
        return _pdf_response(build_pdf(kind, ctx), pdf_filename(kind, ctx), inline)

    # ---------------------------------------------------------------- service-centre contacts

    @router.get("/service-center-contacts")
    def list_contacts():
        contacts = wdb.list_center_contacts()
        return {"contacts": [{"center_id": c["id"], "name": c["name"], "location": c["location"],
                              "capacity_per_slot": c["capacity_per_slot"],
                              "email": contacts.get(c["id"], {}).get("email", ""),
                              "phone": contacts.get(c["id"], {}).get("phone", "")} for c in SERVICE_CENTERS],
                "fallback_email_configured": bool(wf.os.getenv("AUTOGUARD_SERVICE_CENTER_EMAIL"))}

    @router.put("/service-center-contacts/{center_id}")
    def update_contact(center_id: str, payload: ContactIn):
        if wf.center_by_id(center_id) is None:
            raise HTTPException(404, "Service centre not found.")
        email = payload.email.strip().lower()
        phone = payload.phone.strip()
        if email and not wf.EMAIL_RE.match(email):
            raise HTTPException(422, {"message": "Enter a valid email address.", "errors": {"email": "Invalid email."}})
        if phone and not wf.PHONE_RE.match(phone):
            raise HTTPException(422, {"message": "Enter a valid phone number.", "errors": {"phone": "Invalid phone."}})
        wdb.upsert_center_contact(center_id, email, phone, wf.iso(wf.utcnow()))
        return {"message": "Service centre contact saved.", "center_id": center_id, "email": email, "phone": phone}

    # ---------------------------------------------------------------- public owner response

    def _load_by_token(token):
        req = wdb.get_service_request_by_token(token)
        if req is None:
            raise HTTPException(404, "This service link is not valid.")
        if req["status"] == "Awaiting Owner" and req["expires_at"] <= wf.iso(wf.utcnow()):
            wdb.expire_stale_requests(wf.iso(wf.utcnow()))
            req = wdb.get_service_request_by_token(token)
        reg = wdb.get_registered_vehicle(req["vehicle_id"])
        if reg is None:
            raise HTTPException(404, "Vehicle record not found.")
        return req, reg

    @router.get("/respond/{token}")
    def respond_details(token: str):
        req, reg = _load_by_token(token)
        return wf.public_view(req, reg)

    @router.post("/respond/{token}")
    def respond_submit(token: str, payload: RespondIn, background: BackgroundTasks):
        req, error = wf.respond_to_request(token, payload.action, payload.slot, payload.center_id, payload.note)
        if error:
            raise HTTPException(error[0], error[1])
        if req["status"] in ("Accepted", "Scheduled"):
            background.add_task(wf.send_confirmation_emails, req["request_id"])
        reg = wdb.get_registered_vehicle(req["vehicle_id"])
        return {"message": {"Accepted": "Appointment accepted. We are notifying the service centre.",
                            "Scheduled": "Appointment scheduled. We are notifying the service centre.",
                            "Declined": "Understood - no appointment has been booked."}[req["status"]],
                "request": wf.public_view(req, reg)}

    @router.get("/respond/{token}/pdf")
    def respond_pdf(token: str, inline: bool = False):
        req, reg = _load_by_token(token)
        kind = "owner_confirmation" if req["status"] in ("Accepted", "Scheduled") else "owner_alert"
        ctx = wf.build_context(req, reg)
        return _pdf_response(build_pdf(kind, ctx), pdf_filename(kind, ctx), inline)

    return router
