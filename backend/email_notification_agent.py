import os
import smtplib
from email.message import EmailMessage
from datetime import datetime, timezone


def _smtp_configured():
    required = ["AUTOGUARD_SMTP_HOST", "AUTOGUARD_SMTP_PORT",
                "AUTOGUARD_SMTP_USERNAME", "AUTOGUARD_SMTP_PASSWORD",
                "AUTOGUARD_EMAIL_FROM"]
    return all(os.getenv(key) for key in required)


def build_service_center_email(vehicle, diagnosis, schedule):
    evidence = diagnosis.get("evidence") or ["Inspection recommended from prototype assessment."]
    return (
        f"AutoGuard service request for {vehicle['id']} ({vehicle.get('model','')})\\n\\n"
        f"Priority: {schedule.get('priority','Service Review')}\\n"
        f"Risk assessment: {diagnosis.get('risk_level','Unknown')}\\n"
        f"Health score: {vehicle.get('health','N/A')}\\n"
        f"Proposed service: {schedule.get('service_type','Inspection')}\\n"
        f"Appointment proposal: {schedule.get('proposed_slot','Not available')}\\n"
        f"Service centre: {schedule.get('service_center_name','Not assigned')}\\n\\n"
        f"Assessment indicators (not confirmed faults):\\n- " + "\\n- ".join(map(str,evidence)) +
        "\\n\\nPlease review and confirm availability. This proposal is not a confirmed booking."
    )


def build_owner_email(vehicle, diagnosis, schedule):
    return (
        f"Hello,\\n\\nAutoGuard has identified monitoring indicators that may warrant "
        f"an inspection of your {vehicle.get('model','vehicle')} ({vehicle['id']}).\\n\\n"
        f"Recommended inspection: {schedule.get('service_type','Vehicle inspection')}\\n"
        f"Proposed service centre: {schedule.get('service_center_name','Not assigned')}\\n"
        f"Proposed appointment: {schedule.get('proposed_slot','Not available')}\\n"
        f"Priority: {schedule.get('priority','Service review')}\\n\\n"
        "These are monitoring indicators, not a confirmed mechanical diagnosis. "
        "Please contact the service centre to confirm the proposed appointment.\\n\\n"
        "Regards,\\nAutoGuard Vehicle Care"
    )


def send_email(recipient, subject, body):
    if not _smtp_configured():
        return {"status": "Not configured", "detail": "SMTP credentials/configuration are not set."}
    msg = EmailMessage()
    msg["From"] = os.environ["AUTOGUARD_EMAIL_FROM"]
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    host = os.environ["AUTOGUARD_SMTP_HOST"]
    port = int(os.environ["AUTOGUARD_SMTP_PORT"])
    username = os.environ["AUTOGUARD_SMTP_USERNAME"]
    password = os.environ["AUTOGUARD_SMTP_PASSWORD"]
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as server:
                server.login(username, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as server:
                server.starttls()
                server.login(username, password)
                server.send_message(msg)
        return {"status": "Sent", "detail": "SMTP server accepted the message."}
    except Exception as exc:
        return {"status": "Failed", "detail": f"SMTP error: {type(exc).__name__}"}


def create_notification_record(vehicle_id, slot, recipient_type, recipient, subject, result):
    return {
        "vehicle_id": vehicle_id,
        "appointment_slot": slot,
        "recipient_type": recipient_type,
        "recipient_email": recipient,
        "subject": subject,
        "status": result["status"],
        "detail": result.get("detail", ""),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
