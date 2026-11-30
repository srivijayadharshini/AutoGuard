"""Email content for the service workflow. Each function returns (subject, text, html).

The owner and the service centre receive deliberately different messages:
  owner_alert_email         owner  - plain language, what we saw, proposed slot, Accept / Choose another time buttons
  owner_confirmation_email  owner  - appointment confirmed, what to bring, what happens next
  center_request_email      centre - technical job summary: vehicle, owner contact, readings, approx. requirements

HTML uses table layout and inline styles for broad email-client support; every dynamic value is escaped.
"""
from html import escape

BRAND = "#1d4ed8"
DARK = "#0f172a"
INK = "#1e293b"
MUTED = "#64748b"
LINE = "#e2e8f0"
SOFT = "#f1f5f9"


def _e(value):
    return escape("" if value is None else str(value))


def _shell(preheader, pill_text, pill_bg, pill_fg, body_html, footer_html):
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AutoGuard</title></head>
<body style="margin:0;padding:0;background:#f4f7fb;font-family:Segoe UI,Helvetica,Arial,sans-serif;color:{INK};">
<span style="display:none;max-height:0;overflow:hidden;opacity:0;">{_e(preheader)}</span>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f7fb;padding:24px 10px;">
<tr><td align="center">
<table role="presentation" width="620" cellpadding="0" cellspacing="0"
 style="max-width:620px;width:100%;background:#ffffff;border:1px solid {LINE};border-radius:14px;overflow:hidden;">
<tr><td style="background:{DARK};padding:18px 26px;border-left:6px solid {BRAND};">
 <div style="font-size:20px;font-weight:700;color:#ffffff;letter-spacing:.2px;">AutoGuard</div>
 <div style="font-size:10.5px;letter-spacing:1.4px;color:#93c5fd;margin-top:2px;">INTELLIGENCE PLATFORM</div>
</td></tr>
<tr><td style="padding:24px 26px 6px;">
 <span style="display:inline-block;background:{pill_bg};color:{pill_fg};font-size:11.5px;font-weight:700;
 letter-spacing:.6px;padding:5px 11px;border-radius:999px;">{_e(pill_text)}</span>
</td></tr>
<tr><td style="padding:6px 26px 22px;font-size:14.5px;line-height:1.6;">{body_html}</td></tr>
<tr><td style="background:{SOFT};padding:16px 26px;font-size:11.5px;line-height:1.55;color:{MUTED};
 border-top:1px solid {LINE};">{footer_html}</td></tr>
</table></td></tr></table></body></html>"""


def _h(text):
    return (f'<div style="font-size:11.5px;font-weight:700;letter-spacing:1px;color:{BRAND};'
            f'margin:22px 0 8px;text-transform:uppercase;">{_e(text)}</div>')


def _p(html, style=""):
    return f'<p style="margin:0 0 12px;{style}">{html}</p>'


def _kv_table(pairs):
    rows = "".join(
        f'<tr><td style="padding:8px 12px;width:38%;font-size:12px;color:{MUTED};border-bottom:1px solid {LINE};'
        f'background:{SOFT};">{_e(k)}</td><td style="padding:8px 12px;font-size:13.5px;'
        f'border-bottom:1px solid {LINE};">{_e(v) if v not in (None, "") else "-"}</td></tr>'
        for k, v in pairs)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border:1px solid {LINE};border-radius:8px;border-collapse:separate;overflow:hidden;">{rows}</table>')


def _button(url, label, bg, fg, border=None):
    border_css = f"border:1.5px solid {border};" if border else f"border:1.5px solid {bg};"
    return (f'<a href="{_e(url)}" style="display:inline-block;background:{bg};color:{fg};{border_css}'
            f'text-decoration:none;font-weight:700;font-size:14px;padding:12px 22px;border-radius:9px;'
            f'margin:4px 8px 4px 0;">{_e(label)}</a>')


def _readings_html(ctx, show_status=True):
    head = ("<tr>" + "".join(
        f'<th align="left" style="padding:8px 10px;font-size:11px;color:#ffffff;background:{DARK};">{h}</th>'
        for h in ("Parameter", "Reading", "Alert threshold", "Status")) + "</tr>")
    body = ""
    for item in ctx["fault"]["telemetry"]:
        bad = item["flagged"]
        color = "#b91c1c" if bad else "#15803d"
        label = "Outside limit" if bad else "Normal"
        body += (f'<tr><td style="padding:8px 10px;font-size:13px;border-bottom:1px solid {LINE};">{_e(item["label"])}</td>'
                 f'<td style="padding:8px 10px;font-size:13px;border-bottom:1px solid {LINE};">'
                 f'{_e(item["value"])} {_e(item["unit"])}</td>'
                 f'<td style="padding:8px 10px;font-size:13px;color:{MUTED};border-bottom:1px solid {LINE};">'
                 f'{_e(item["threshold_text"])}</td>'
                 f'<td style="padding:8px 10px;font-size:13px;font-weight:700;color:{color};'
                 f'border-bottom:1px solid {LINE};">{label}</td></tr>')
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border:1px solid {LINE};border-collapse:collapse;">{head}{body}</table>')


def _vehicle_line(ctx):
    v = ctx["vehicle"]
    return f'{v["year"]} {v["make"]} {v["model"]} ({v["registration_number"]})'


def _data_note(ctx):
    return _e(ctx["brand"]["data_note"])


# ------------------------------------------------------------------ owner: fault alert

def owner_alert_email(ctx):
    r, req, o = ctx["request"], ctx["requirements"], ctx["owner"]
    c = ctx["center_proposed"]
    subject = f'Action needed: immediate service recommended for {ctx["vehicle"]["registration_number"]}'
    accept_url = f'{ctx["respond_url"]}&intent=accept'
    change_url = f'{ctx["respond_url"]}&intent=schedule'
    findings = [f["owner_text"] for f in ctx["fault"]["findings"]]

    text = "\n".join([
        f'Hello {o["name"]},',
        "",
        f'AutoGuard monitoring detected readings on your {_vehicle_line(ctx)} that need prompt attention.',
        "We recommend a service inspection as soon as possible.",
        "",
        "What we noticed:",
        *[f"  - {f}" for f in findings],
        "",
        "Proposed appointment:",
        f'  Date and time : {ctx["fmt"]["proposed_slot"]}',
        f'  Service centre: {c["name"]}',
        f'  Inspection    : {" + ".join(req["service_types"])}',
        f'  Estimated time: {req["labour_text"]}',
        "",
        f'Accept this appointment : {accept_url}',
        f'Choose a different time : {change_url}',
        f'(Link valid until {ctx["fmt"]["expires_at"]})',
        "",
        "Safety: if you see a warning light, smoke, a burning smell or the vehicle loses power, pull over safely "
        "and contact your service centre or roadside assistance.",
        "",
        "These are monitoring indicators, not a confirmed mechanical diagnosis. A printable summary is attached.",
        "",
        "Regards,",
        "AutoGuard Vehicle Care",
    ])

    items = "".join(f'<li style="margin:0 0 6px;">{_e(f)}</li>' for f in findings) or "<li>Unusual sensor pattern.</li>"
    body = "".join([
        _p(f'Hello {_e(o["name"])},', "font-size:16px;font-weight:600;"),
        _p(f'AutoGuard monitoring detected readings on your <b>{_e(_vehicle_line(ctx))}</b> that need prompt '
           f'attention. We recommend a <b>service inspection as soon as possible</b> and have already proposed an '
           f'appointment for you.'),
        _h("What we noticed"),
        f'<ul style="margin:0 0 12px;padding-left:20px;">{items}</ul>',
        _readings_html(ctx),
        _h("Your proposed appointment"),
        _kv_table([("Date and time", ctx["fmt"]["proposed_slot"]), ("Service centre", c["name"]),
                   ("Zone", c.get("location", "")), ("Inspection", " + ".join(req["service_types"])),
                   ("Estimated time", req["labour_text"])]),
        '<div style="margin:20px 0 6px;">'
        + _button(accept_url, "Accept this appointment", "#15803d", "#ffffff")
        + _button(change_url, "Choose a different time", "#ffffff", BRAND, border=BRAND) + "</div>",
        _p(f'This link is valid until <b>{_e(ctx["fmt"]["expires_at"])}</b>. Nothing is booked until you respond.',
           f"font-size:12.5px;color:{MUTED};"),
        _h("What happens next"),
        '<ol style="margin:0 0 12px;padding-left:20px;">'
        '<li style="margin:0 0 6px;">You accept the slot or pick a time that suits you.</li>'
        '<li style="margin:0 0 6px;">We send your vehicle details and an approximate requirement list to the service centre.</li>'
        '<li>You receive a confirmation email with a printable appointment summary.</li></ol>',
        f'<div style="background:#fef3c7;border-left:4px solid #b45309;padding:11px 14px;border-radius:6px;'
        f'font-size:13px;margin-top:14px;"><b>Safety first:</b> if you see a warning light, smoke, a burning smell or '
        f'the vehicle loses power, pull over safely and contact your service centre or roadside assistance.</div>',
    ])
    footer = (f'Ref {_e(r["request_id"])}. A printable PDF summary is attached. These are monitoring indicators, '
              f'not a confirmed mechanical diagnosis. {_data_note(ctx)}.<br>If the buttons do not work, copy this '
              f'link: {_e(ctx["respond_url"])}')
    html = _shell(f'Immediate service recommended for {ctx["vehicle"]["registration_number"]}',
                  "ACTION REQUIRED - IMMEDIATE SERVICE RECOMMENDED", "#fee2e2", "#b91c1c", body, footer)
    return subject, text, html


# ------------------------------------------------------------------ owner: confirmation

def owner_confirmation_email(ctx):
    r, req, o = ctx["request"], ctx["requirements"], ctx["owner"]
    c = ctx["center_final"]
    rescheduled = r["status"] == "Scheduled"
    subject = f'Appointment scheduled: {ctx["vehicle"]["registration_number"]} on {ctx["fmt"]["final_slot_short"]}'
    lead = ("your appointment is scheduled for the time you chose." if rescheduled
            else "your appointment is confirmed exactly as proposed.")

    text = "\n".join([
        f'Hello {o["name"]},',
        "",
        f'Thank you - {lead}',
        "",
        f'  Vehicle        : {_vehicle_line(ctx)}',
        f'  Date and time  : {ctx["fmt"]["final_slot"]}',
        f'  Service centre : {c["name"]} ({c.get("location", "")})',
        f'  Inspection     : {" + ".join(req["service_types"])}',
        f'  Estimated time : {req["labour_text"]}',
        "",
        "We have sent the service centre your vehicle details, the detected readings and an approximate "
        "requirement list. They will contact you if the slot needs to change.",
        "",
        "Before you go:",
        "  - Bring your registration certificate (RC), insurance copy and keys.",
        "  - Note any warning lights, noises or smells and when they happen.",
        "  - Arrive about 10 minutes early.",
        "",
        "The estimate is indicative; final scope and cost are confirmed by the service centre after inspection.",
        "A printable appointment summary is attached.",
        "",
        "Regards,",
        "AutoGuard Vehicle Care",
    ])
    note = (_h("Your note to the service centre") + _p(_e(r["owner_note"]))) if r.get("owner_note") else ""
    body = "".join([
        _p(f'Hello {_e(o["name"])},', "font-size:16px;font-weight:600;"),
        _p(f'Thank you - {_e(lead)} The service centre now has everything it needs to prepare for your visit.'),
        _kv_table([("Vehicle", _vehicle_line(ctx)), ("Date and time", ctx["fmt"]["final_slot"]),
                   ("Service centre", f'{c["name"]} ({c.get("location", "")})'),
                   ("Inspection", " + ".join(req["service_types"])), ("Estimated time", req["labour_text"]),
                   ("Reference", r["request_id"])]),
        note,
        _h("Before you go"),
        '<ul style="margin:0 0 12px;padding-left:20px;">'
        '<li style="margin:0 0 6px;">Bring your registration certificate (RC), insurance copy and keys.</li>'
        '<li style="margin:0 0 6px;">Note any warning lights, noises or smells and when they happen.</li>'
        '<li>Arrive about 10 minutes early.</li></ul>',
        _p("They will contact you if the slot needs to change. The estimate is indicative; final scope and cost are "
           "confirmed by the service centre after inspection.", f"font-size:13px;color:{MUTED};"),
    ])
    footer = (f'Ref {_e(r["request_id"])}. A printable appointment summary is attached. {_data_note(ctx)}.')
    html = _shell(f'Appointment scheduled for {ctx["fmt"]["final_slot"]}', "APPOINTMENT SCHEDULED",
                  "#dcfce7", "#15803d", body, footer)
    return subject, text, html


# ------------------------------------------------------------------ service centre: job request

def center_request_email(ctx):
    r, req, o, v = ctx["request"], ctx["requirements"], ctx["owner"], ctx["vehicle"]
    c = ctx["center_final"]
    decision = "accepted the proposed slot" if r["status"] == "Accepted" else "chose a different slot"
    subject = (f'[AutoGuard] Service request {r["request_id"]} - {v["registration_number"]} - '
               f'{ctx["fmt"]["final_slot_short"]} - {ctx["priority_label"]}')
    reading_lines = [f'  {i["label"]}: {i["value"]} {i["unit"]} (threshold {i["threshold_text"]}) '
                     f'{"** OUTSIDE LIMIT **" if i["flagged"] else "ok"}' for i in ctx["fault"]["telemetry"]]

    text = "\n".join([
        f'Service request {r["request_id"]} - priority {ctx["priority_label"]}',
        f'To: {c["name"]}',
        "",
        f'The vehicle owner has {decision}.',
        f'Requested slot : {ctx["fmt"]["final_slot"]}',
        "",
        "VEHICLE",
        f'  Registration : {v["registration_number"]}   Fleet ID: {v["vehicle_id"]}',
        f'  Vehicle      : {_vehicle_line(ctx)}  ({v["fuel_type"]})',
        f'  VIN          : {v.get("vin") or "not provided"}   Odometer: {v["odometer_km"]:,} km',
        "",
        "OWNER CONTACT",
        f'  {o["name"]}  |  {o["phone"] or "phone not provided"}  |  {o["email"]}',
        f'  Owner note: {r.get("owner_note") or "none"}',
        "",
        f'ASSESSMENT: risk {r["risk_level"]}, health {r["health"]}%, anomaly model '
        f'{ctx["fault"]["ml_status"]} (score {ctx["fault"]["anomaly_score"]})',
        *reading_lines,
        "",
        "APPROXIMATE REQUIREMENTS (indicative - confirm on inspection)",
        f'  Services : {" + ".join(req["service_types"])}',
        f'  Time/bay : {req["labour_text"]} - {req["bay"]}',
        f'  Parts    : {"; ".join(req["parts"])}',
        f'  Tools    : {"; ".join(req["tools"])}',
        f'  Skills   : {"; ".join(req["skills"])}',
        *[f"  Note     : {n}" for n in req.get("notes", [])],
        "",
        "ACTION: please reserve a bay and technician for the slot above, or contact the owner to rearrange. "
        "Record the outcome in AutoGuard > Repair & Feedback. The job card PDF is attached.",
    ])

    pill = "#fee2e2", "#b91c1c"
    notes = "".join(f'<li style="margin:0 0 5px;">{_e(n)}</li>' for n in req.get("notes", []))
    body = "".join([
        _p(f'<b>{_e(c["name"])}</b> - the vehicle owner has <b>{_e(decision)}</b>. Please prepare for the visit below.'),
        _kv_table([("Request", r["request_id"]), ("Priority", ctx["priority_label"]),
                   ("Requested slot", ctx["fmt"]["final_slot"]),
                   ("Primary service", req["service_types"][0] if req["service_types"] else "General Diagnostic Inspection"),
                   ("Fault detected at", ctx["fmt"]["detected_at"])]),
        _h("Vehicle"),
        _kv_table([("Registration", v["registration_number"]), ("Fleet ID", v["vehicle_id"]),
                   ("Vehicle", _vehicle_line(ctx)), ("Fuel / drive", v["fuel_type"]),
                   ("VIN", v.get("vin") or "Not provided"), ("Odometer", f'{v["odometer_km"]:,} km')]),
        _h("Owner contact"),
        _kv_table([("Name", o["name"]), ("Phone", o["phone"] or "Not provided"), ("Email", o["email"]),
                   ("Owner note", r.get("owner_note") or "None")]),
        _h(f'Fault indicators - risk {r["risk_level"]}, health {r["health"]}%'),
        _readings_html(ctx),
        _p(f'Anomaly model: <b>{_e(ctx["fault"]["ml_status"])}</b> (score {_e(ctx["fault"]["anomaly_score"])}). '
           f'Evidence is monitoring data, not a confirmed fault.', f"font-size:12.5px;color:{MUTED};margin-top:8px;"),
        _h("Approximate requirements (indicative)"),
        _kv_table([("Services", " + ".join(req["service_types"])), ("Estimated labour / bay time", req["labour_text"]),
                   ("Bay / lift", req["bay"]), ("Parts to keep ready", "; ".join(req["parts"])),
                   ("Tools and equipment", "; ".join(req["tools"])),
                   ("Technician skills", "; ".join(req["skills"]))]),
        (f'<ul style="margin:10px 0 0;padding-left:20px;font-size:13px;">{notes}</ul>' if notes else ""),
        _h("Action requested"),
        '<ol style="margin:0 0 6px;padding-left:20px;">'
        '<li style="margin:0 0 6px;">Reserve a bay and technician for the slot above, or contact the owner to rearrange.</li>'
        '<li style="margin:0 0 6px;">Inspect the listed systems and record observations and parts replaced.</li>'
        '<li>Submit the outcome in AutoGuard &gt; Repair &amp; Feedback.</li></ol>',
    ])
    footer = (f'Ref {_e(r["request_id"])}. Job card PDF attached. Requirements are estimates generated from monitoring '
              f'indicators; confirm scope on inspection. {_data_note(ctx)}.')
    html = _shell(f'Service request {r["request_id"]} for {v["registration_number"]}',
                  f'SERVICE REQUEST - {ctx["priority_label"].upper()}', pill[0], pill[1], body, footer)
    return subject, text, html
