"""Email delivery for the service workflow.

Providers
- SMTP   : uses the existing AUTOGUARD_SMTP_* / AUTOGUARD_EMAIL_FROM settings (same as the legacy flow).
- Resend : HTTPS API (RESEND_API_KEY + RESEND_FROM_EMAIL). Useful on hosts that block outbound SMTP ports.

AUTOGUARD_EMAIL_PROVIDER = auto (default) | smtp | resend
  auto -> SMTP if fully configured, otherwise Resend if an API key is present.

Results are always {"status": "Sent" | "Failed" | "Not configured", "detail": str}. "Sent" means the
provider accepted the message, not that the recipient read it. Secrets are never put in `detail`.
"""
import base64
import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

SMTP_KEYS = ("AUTOGUARD_SMTP_HOST", "AUTOGUARD_SMTP_PORT", "AUTOGUARD_SMTP_USERNAME",
             "AUTOGUARD_SMTP_PASSWORD", "AUTOGUARD_EMAIL_FROM")


def smtp_configured():
    return all(os.getenv(k) for k in SMTP_KEYS)


def resend_configured():
    return bool(os.getenv("RESEND_API_KEY"))


def active_provider():
    choice = (os.getenv("AUTOGUARD_EMAIL_PROVIDER") or "auto").strip().lower()
    if choice == "smtp":
        return "smtp" if smtp_configured() else None
    if choice == "resend":
        return "resend" if resend_configured() else None
    if smtp_configured():
        return "smtp"
    if resend_configured():
        return "resend"
    return None


def email_status():
    return {
        "provider": active_provider(),
        "smtp_configured": smtp_configured(),
        "resend_configured": resend_configured(),
    }


def _send_smtp(to, subject, text, html, attachments):
    msg = EmailMessage()
    msg["From"] = os.environ["AUTOGUARD_EMAIL_FROM"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    for filename, data, mime in attachments:
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype or "octet-stream", filename=filename)
    host = os.environ["AUTOGUARD_SMTP_HOST"]
    port = int(os.environ["AUTOGUARD_SMTP_PORT"])
    user = os.environ["AUTOGUARD_SMTP_USERNAME"]
    password = os.environ["AUTOGUARD_SMTP_PASSWORD"]
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)


def _send_resend(to, subject, text, html, attachments):
    sender = os.getenv("RESEND_FROM_EMAIL") or "onboarding@resend.dev"
    payload = {"from": sender, "to": [to], "subject": subject, "text": text}
    if html:
        payload["html"] = html
    if attachments:
        payload["attachments"] = [
            {"filename": name, "content": base64.b64encode(data).decode("ascii")}
            for name, data, _mime in attachments
        ]
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
                 "Content-Type": "application/json",
                 "User-Agent": "autoguard/0.5"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:  # noqa: S310 (fixed https URL)
        if resp.status >= 300:
            raise RuntimeError(f"HTTP {resp.status}")


def send_rich_email(to, subject, text, html=None, attachments=()):
    """attachments: iterable of (filename, bytes, mime_type)."""
    provider = active_provider()
    if provider is None:
        return {"status": "Not configured",
                "detail": "No email provider configured (set SMTP or RESEND settings in backend/.env)."}
    try:
        if provider == "smtp":
            _send_smtp(to, subject, text, html, list(attachments))
        else:
            _send_resend(to, subject, text, html, list(attachments))
        return {"status": "Sent", "detail": f"{provider.upper()} accepted the message."}
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:200]
        except Exception:  # pragma: no cover
            pass
        return {"status": "Failed", "detail": f"{provider.upper()} error: HTTP {exc.code} {body}".strip()}
    except Exception as exc:
        # Type + short message only (never credentials). Timeouts usually mean the host/network blocks SMTP.
        hint = " (outbound SMTP may be blocked on this network; try the Resend provider)" \
            if isinstance(exc, (TimeoutError, OSError)) and provider == "smtp" else ""
        return {"status": "Failed", "detail": f"{provider.upper()} error: {type(exc).__name__}{hint}"}
