"""Tests for the registration -> alert -> owner response -> service-centre workflow.

Run from the backend folder (no FastAPI needed):
    python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="autoguard_test_")
os.environ["AUTOGUARD_DB_PATH"] = os.path.join(_TMP, "test.db")
os.environ["AUTOGUARD_PUBLIC_URL"] = "https://autoguard.example.com"
os.environ["AUTOGUARD_SERVICE_CENTER_EMAIL"] = "centre@example.com"
for key in ("AUTOGUARD_SMTP_HOST", "RESEND_API_KEY", "AUTOGUARD_ADMIN_KEY"):
    os.environ.pop(key, None)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database  # noqa: E402
import mailer  # noqa: E402
import service_workflow as wf  # noqa: E402
import workflow_db as wdb  # noqa: E402
from diagnosis_agent import diagnose_vehicle  # noqa: E402
from email_templates import center_request_email, owner_alert_email, owner_confirmation_email  # noqa: E402
from ml_detector import detect_anomaly  # noqa: E402
from pdf_reports import build_pdf  # noqa: E402


def rules(vehicle):
    """Same thresholds as main.detect_early_warnings (kept here so tests do not import FastAPI)."""
    out = []
    if vehicle["temp"] >= 80:
        out.append({"type": "High Temperature"})
    if vehicle["vibration"] >= 7:
        out.append({"type": "Abnormal Vibration"})
    if vehicle["voltage"] <= 11.5:
        out.append({"type": "Low Voltage"})
    if vehicle["rpm"] >= 3500:
        out.append({"type": "High RPM"})
    return out


def health_and_status(v):
    pen = max(0, v["temp"] - 60) * 0.5 + max(0, v["vibration"] - 3) * 5 + max(0, 12.2 - v["voltage"]) * 8
    v["health"] = round(max(0, min(100, 100 - pen)))
    v["status"] = "Healthy" if v["health"] >= 75 else "Warning" if v["health"] >= 40 else "Critical"


def assess(vehicle):
    ml = detect_anomaly(vehicle)
    warnings = rules(vehicle)
    return diagnose_vehicle(vehicle, ml, warnings), warnings, ml


GOOD = {
    "registration_number": "tn 37-ab 1234", "owner_name": "Asha Raman", "owner_email": "Asha@Example.com",
    "owner_phone": "+91 98765 43210", "make": "Hyundai", "model": "Creta", "year": 2022, "fuel_type": "Petrol",
    "odometer_km": 18250, "vin": "", "city": "Coimbatore", "preferred_center_id": "",
}


def seeded_fleet():
    fleet = [{"id": "AG-101", "model": "Tata Nexon EV", "location": "Chennai", "temp": 38.8, "vibration": 2.41,
              "rpm": 1601, "voltage": 12.05}]
    for v in fleet:
        health_and_status(v)
    return fleet


class WorkflowTestCase(unittest.TestCase):
    def setUp(self):
        database.initialize_database()
        wdb.initialize_workflow_tables()
        with wdb.tx() as conn:
            for table in ("registered_vehicles", "service_requests", "service_center_contacts",
                          "email_notifications", "audit_events"):
                conn.execute(f"DELETE FROM {table}")
        wf._streaks.clear()
        self.fleet = seeded_fleet()

    def register(self, **overrides):
        payload = {**GOOD, **overrides}
        return wf.register_vehicle(payload, self.fleet, health_and_status)

    def make_faulty_request(self, **overrides):
        record, live = self.register(**overrides)
        wf.set_demo_fault(live, health_and_status)
        self.assertEqual(wf.run_fault_check(self.fleet, assess, force=True), [wf.wdb.latest_request_for_vehicle(
            record["vehicle_id"])["request_id"]])
        return record, live, wdb.latest_request_for_vehicle(record["vehicle_id"])


class RegistrationTests(WorkflowTestCase):
    def test_valid_registration_joins_live_fleet(self):
        record, live = self.register()
        self.assertEqual(record["vehicle_id"], "AG-111")
        self.assertEqual(record["registration_number"], "TN37AB1234")
        self.assertEqual(record["owner_email"], "asha@example.com")
        self.assertIn(live, self.fleet)
        self.assertEqual(live["model"], "Hyundai Creta")
        self.assertEqual(live["status"], "Healthy")  # starts with healthy telemetry
        self.assertEqual(len(wdb.list_registered_vehicles()), 1)

    def test_ids_increment_and_duplicates_rejected(self):
        self.register()
        second, _ = self.register(registration_number="KA01XY9999")
        self.assertEqual(second["vehicle_id"], "AG-112")
        with self.assertRaises(wf.ValidationFailed) as ctx:
            self.register(registration_number="TN37-AB-1234")
        self.assertIn("registration_number", ctx.exception.errors)

    def test_validation_errors_are_per_field(self):
        bad = {"registration_number": "!!", "owner_name": "A", "owner_email": "nope", "owner_phone": "abc",
               "make": "", "model": "", "year": 1800, "fuel_type": "Steam", "odometer_km": -4,
               "vin": "123", "city": "", "preferred_center_id": "SC-999"}
        _, errors = wf.validate_registration(bad)
        for field in bad:
            self.assertIn(field, errors, field)

    def test_registered_vehicles_reload_after_restart(self):
        self.register()
        fresh_fleet = seeded_fleet()
        self.assertEqual(wf.load_registered_into_fleet(fresh_fleet, health_and_status), 1)
        self.assertEqual(fresh_fleet[-1]["registration_number"], "TN37AB1234")
        self.assertEqual(wf.load_registered_into_fleet(fresh_fleet, health_and_status), 0)  # idempotent


class FaultDetectionTests(WorkflowTestCase):
    def test_healthy_registered_vehicle_creates_nothing(self):
        self.register()
        self.assertEqual(wf.run_fault_check(self.fleet, assess), [])

    def test_needs_consecutive_cycles_before_alerting(self):
        record, live = self.register()
        wf.set_demo_fault(live, health_and_status)
        self.assertEqual(wf.run_fault_check(self.fleet, assess), [])      # cycle 1: only noted
        created = wf.run_fault_check(self.fleet, assess)                  # cycle 2: confirmed
        self.assertEqual(len(created), 1)
        self.assertEqual(wf.run_fault_check(self.fleet, assess), [])      # already has an open request

    def test_one_good_reading_resets_the_streak(self):
        record, live = self.register()
        wf.set_demo_fault(live, health_and_status)
        wf.run_fault_check(self.fleet, assess)
        wf.reset_telemetry(live, health_and_status)
        wf.run_fault_check(self.fleet, assess)
        wf.set_demo_fault(live, health_and_status)
        self.assertEqual(wf.run_fault_check(self.fleet, assess), [])      # streak restarted at 1

    def test_seeded_fleet_vehicles_are_never_emailed(self):
        seed = self.fleet[0]
        seed.update(temp=95, vibration=9, voltage=11.0, rpm=4000)
        health_and_status(seed)
        for _ in range(3):
            self.assertEqual(wf.run_fault_check(self.fleet, assess), [])

    def test_request_contents(self):
        record, live, req = self.make_faulty_request()
        self.assertEqual(req["status"], "Awaiting Owner")
        self.assertEqual(req["risk_level"], "High")
        cats = req["requirements"]["categories"]
        self.assertEqual(cats[:3], ["temperature", "vibration", "voltage"])
        self.assertEqual(req["requirements"]["bay"], "Lift bay")
        self.assertTrue(req["proposed_slot"] and req["proposed_center_id"])
        self.assertGreater(len(req["token"]), 30)
        flagged = [t["category"] for t in req["fault"]["telemetry"] if t["flagged"]]
        self.assertEqual(flagged[:3], ["temperature", "vibration", "voltage"])

    def test_declined_request_respects_cooldown(self):
        record, live, req = self.make_faulty_request()
        wf.respond_to_request(req["token"], "decline")
        self.assertFalse(wf.may_open_new_request(record["vehicle_id"]))
        with mock.patch.dict(os.environ, {"AUTOGUARD_DECLINE_COOLDOWN_MIN": "0"}):
            self.assertTrue(wf.may_open_new_request(record["vehicle_id"]))

    def test_preferred_center_is_used_for_proposal(self):
        _, _, req = self.make_faulty_request(preferred_center_id="SC-103")
        self.assertEqual(req["proposed_center_id"], "SC-103")


class RequirementTests(unittest.TestCase):
    def test_single_category_estimate(self):
        r = wf.estimate_requirements(["temperature"], "Petrol")
        self.assertEqual(r["service_types"], ["Cooling System Inspection"])
        self.assertEqual(r["labour_text"], "approx. 1.5-2.5 hours")
        self.assertIn("Thermostat", r["parts"])

    def test_multi_category_combines_without_duplicates(self):
        r = wf.estimate_requirements(["temperature", "voltage", "vibration"], "Diesel")
        self.assertEqual(len(r["service_types"]), 3)
        self.assertEqual(len(r["parts"]), len(set(r["parts"])))
        self.assertEqual(r["bay"], "Lift bay")

    def test_electric_vehicle_overrides(self):
        r = wf.estimate_requirements(["temperature"], "Electric")
        self.assertIn("HV-certified EV technician", r["skills"])
        self.assertTrue(any("HV" in n for n in r["notes"]))
        self.assertNotIn("Thermostat", r["parts"])

    def test_no_prices_are_invented(self):
        r = wf.estimate_requirements(["temperature", "vibration", "voltage", "rpm"], "Petrol")
        blob = str(r)
        self.assertNotIn("\u20b9", blob)
        self.assertNotIn("Rs", blob)


class OwnerDecisionTests(WorkflowTestCase):
    def test_accept_books_proposed_slot(self):
        record, live, req = self.make_faulty_request()
        updated, err = wf.respond_to_request(req["token"], "accept")
        self.assertIsNone(err)
        self.assertEqual(updated["status"], "Accepted")
        self.assertEqual(updated["final_slot"], req["proposed_slot"])
        self.assertEqual(updated["final_center_id"], req["proposed_center_id"])
        self.assertEqual(updated["center_email_status"], "Queued")

    def test_schedule_chooses_another_slot(self):
        _, _, req = self.make_faulty_request()
        slots = wf.available_slots()
        pick = slots[3]
        updated, err = wf.respond_to_request(req["token"], "schedule", pick["slot"], "SC-101", "Mornings suit me")
        self.assertIsNone(err)
        self.assertEqual(updated["status"], "Scheduled")
        self.assertEqual(updated["final_slot"], pick["slot"])
        self.assertEqual(updated["owner_note"], "Mornings suit me")

    def test_invalid_slot_rejected(self):
        _, _, req = self.make_faulty_request()
        _, err = wf.respond_to_request(req["token"], "schedule", "2001-01-01 09:00", "SC-101")
        self.assertEqual(err[0], 400)
        _, err = wf.respond_to_request(req["token"], "schedule", wf.available_slots()[0]["slot"], "SC-XXX")
        self.assertEqual(err[0], 400)

    def test_cannot_answer_twice(self):
        _, _, req = self.make_faulty_request()
        wf.respond_to_request(req["token"], "accept")
        _, err = wf.respond_to_request(req["token"], "decline")
        self.assertEqual(err[0], 409)

    def test_unknown_token_and_action(self):
        self.assertEqual(wf.respond_to_request("nope", "accept")[1][0], 404)
        self.assertEqual(wf.respond_to_request("nope", "explode")[1][0], 400)

    def test_expired_link_is_rejected(self):
        _, _, req = self.make_faulty_request()
        wdb.update_service_request(req["request_id"],
                                   expires_at=wf.iso(wf.utcnow() - timedelta(minutes=1)))
        _, err = wf.respond_to_request(req["token"], "accept")
        self.assertEqual(err[0], 410)
        self.assertEqual(wdb.get_service_request(req["request_id"])["status"], "Expired")

    def test_slot_capacity_is_enforced(self):
        """Centre SC-102 holds 2 per slot: the third owner is told the slot is taken."""
        slot = wf.available_slots()[0]["slot"]
        tokens = []
        for i in range(3):
            reg, live = self.register(registration_number=f"TN01AA{i:04d}", owner_email=f"o{i}@example.com")
            wf.set_demo_fault(live, health_and_status)
        wf.run_fault_check(self.fleet, assess, force=True)
        for r in wdb.list_service_requests():
            tokens.append(r["token"])
        self.assertEqual(len(tokens), 3)
        results = [wf.respond_to_request(t, "schedule", slot, "SC-102") for t in tokens]
        statuses = sorted(("ok" if e is None else str(e[0])) for _, e in results)
        self.assertEqual(statuses, ["409", "ok", "ok"])
        remaining = next(c for c in wf.available_slots()[0]["centers"] if c["center_id"] == "SC-102")["remaining"]
        self.assertEqual(remaining, 0)


class ContentTests(WorkflowTestCase):
    def accepted(self):
        record, live, req = self.make_faulty_request(vin="MALHB51CLNM123456", owner_phone="+91 98765 43210")
        wf.respond_to_request(req["token"], "accept", note="Please call before 9am")
        return wdb.get_service_request(req["request_id"])

    def test_pdfs_render_for_all_three_documents(self):
        req = self.accepted()
        ctx = wf.build_context(req)
        for kind in ("owner_alert", "owner_confirmation", "center_jobcard"):
            data = build_pdf(kind, ctx)
            self.assertTrue(data.startswith(b"%PDF"), kind)
            self.assertGreater(len(data), 3000, kind)

    def test_owner_and_centre_emails_differ(self):
        req = self.accepted()
        ctx = wf.build_context(req)
        o_subject, o_text, o_html = owner_alert_email(ctx)
        c_subject, c_text, c_html = center_request_email(ctx)
        k_subject, k_text, k_html = owner_confirmation_email(ctx)
        self.assertEqual(len({o_subject, c_subject, k_subject}), 3)
        # owner alert has the response links; the centre never gets them
        self.assertIn(f'?respond={req["token"]}&amp;intent=accept', o_html)
        self.assertIn(req["token"], o_text)
        self.assertNotIn(req["token"], c_html + c_text + k_html + k_text)
        # centre gets technical detail the owner does not
        for needle in ("MALHB51CLNM123456", "Parts to keep ready", "+91 98765 43210", "Odometer"):
            self.assertIn(needle, c_html)
            self.assertNotIn(needle, o_html)
        # owner gets plain-language wording and safety advice
        self.assertIn("Safety first", o_html)
        self.assertNotIn("Safety first", c_html)
        self.assertIn("Please call before 9am", k_html)

    def test_html_is_escaped(self):
        record, live = self.register(owner_name="<script>alert(1)</script> Raman")
        wf.set_demo_fault(live, health_and_status)
        wf.run_fault_check(self.fleet, assess, force=True)
        req = wdb.latest_request_for_vehicle(record["vehicle_id"])
        _, _, html = owner_alert_email(wf.build_context(req))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_public_view_hides_private_fields(self):
        req = self.accepted()
        reg = wdb.get_registered_vehicle(req["vehicle_id"])
        blob = str(wf.public_view(req, reg))
        for secret in (req["token"], reg["owner_email"], reg["owner_phone"], reg["vin"]):
            self.assertNotIn(secret, blob)


class SendingTests(WorkflowTestCase):
    def test_owner_alert_attaches_pdf_and_records_status(self):
        record, live, req = self.make_faulty_request()
        with mock.patch.object(wf, "send_rich_email", return_value={"status": "Sent", "detail": "ok"}) as m:
            wf.dispatch_pending_emails()
        to, subject, text, html, attachments = m.call_args.args
        self.assertEqual(to, "asha@example.com")
        self.assertEqual(attachments[0][2], "application/pdf")
        self.assertTrue(attachments[0][1].startswith(b"%PDF"))
        row = wdb.get_service_request(req["request_id"])
        self.assertEqual(row["owner_alert_status"], "Sent")
        history = database.list_email_notifications()
        self.assertEqual(history[0]["recipient_type"], "owner_alert")

    def test_not_configured_is_recorded_and_not_spammed(self):
        _, _, req = self.make_faulty_request()
        wf.dispatch_pending_emails()
        self.assertEqual(wdb.get_service_request(req["request_id"])["owner_alert_status"], "Not configured")
        with mock.patch.object(wf, "send_rich_email") as m:
            wf.dispatch_pending_emails()
        m.assert_not_called()

    def test_failed_alert_retries_up_to_three_times(self):
        _, _, req = self.make_faulty_request()
        fail = {"status": "Failed", "detail": "boom"}
        with mock.patch.object(wf, "send_rich_email", return_value=fail) as m:
            wf.dispatch_pending_emails()
            self.assertEqual(m.call_count, 1)
            wf.dispatch_pending_emails()  # too soon to retry
            self.assertEqual(m.call_count, 1)
            for _ in range(3):
                wdb.update_service_request(req["request_id"], owner_alert_last_attempt=wf.iso(
                    wf.utcnow() - timedelta(minutes=5)))
                wf.dispatch_pending_emails()
        self.assertEqual(wdb.get_service_request(req["request_id"])["owner_alert_attempts"], 3)

    def test_decision_sends_different_emails_to_centre_and_owner(self):
        _, _, req = self.make_faulty_request()
        wf.respond_to_request(req["token"], "accept")
        sent = []

        def fake(to, subject, text, html=None, attachments=()):
            sent.append((to, subject, [a[0] for a in attachments]))
            return {"status": "Sent", "detail": "ok"}

        with mock.patch.object(wf, "send_rich_email", side_effect=fake):
            wf.send_confirmation_emails(req["request_id"])
        by_to = {s[0]: s for s in sent}
        self.assertEqual(set(by_to), {"centre@example.com", "asha@example.com"})
        self.assertIn("Job_Card", by_to["centre@example.com"][2][0])
        self.assertIn("Appointment_Confirmation", by_to["asha@example.com"][2][0])
        row = wdb.get_service_request(req["request_id"])
        self.assertEqual((row["center_email_status"], row["owner_confirm_status"]), ("Sent", "Sent"))

    def test_centre_without_email_is_flagged_not_crashed(self):
        _, _, req = self.make_faulty_request()
        wf.respond_to_request(req["token"], "accept")
        with mock.patch.dict(os.environ, {"AUTOGUARD_SERVICE_CENTER_EMAIL": ""}):
            with mock.patch.object(wf, "send_rich_email", return_value={"status": "Sent", "detail": "ok"}):
                result = wf.send_confirmation_emails(req["request_id"])
        self.assertEqual(result["service_center"]["status"], "No contact")
        self.assertEqual(result["owner_confirmation"]["status"], "Sent")

    def test_centre_contact_overrides_fallback(self):
        _, _, req = self.make_faulty_request()
        updated, _ = wf.respond_to_request(req["token"], "accept")
        wdb.upsert_center_contact(updated["final_center_id"], "south@example.com", "+91 44 5555 1212",
                                  wf.iso(wf.utcnow()))
        sent = []
        with mock.patch.object(wf, "send_rich_email",
                               side_effect=lambda to, *a, **k: sent.append(to) or {"status": "Sent", "detail": ""}):
            wf.send_center_request(req["request_id"])
        self.assertEqual(sent, ["south@example.com"])

    def test_queued_emails_are_recovered_after_restart(self):
        _, _, req = self.make_faulty_request()
        wdb.update_service_request(req["request_id"], owner_alert_status="Sent")
        wf.respond_to_request(req["token"], "accept")   # leaves center/owner statuses 'Queued'
        with mock.patch.object(wf, "send_rich_email", return_value={"status": "Sent", "detail": ""}) as m:
            wf.dispatch_pending_emails()
        self.assertEqual(m.call_count, 2)


class MailerTests(unittest.TestCase):
    def test_not_configured(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(mailer.active_provider())
            self.assertEqual(mailer.send_rich_email("a@b.co", "s", "t")["status"], "Not configured")

    def test_smtp_builds_multipart_with_pdf(self):
        env = {"AUTOGUARD_SMTP_HOST": "smtp.test", "AUTOGUARD_SMTP_PORT": "587", "AUTOGUARD_SMTP_USERNAME": "u",
               "AUTOGUARD_SMTP_PASSWORD": "p", "AUTOGUARD_EMAIL_FROM": "from@test.com"}
        sent = {}

        class FakeSMTP:
            def __init__(self, host, port, timeout=None): sent["hp"] = (host, port)
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def starttls(self): sent["tls"] = True
            def login(self, u, p): sent["login"] = (u, p)
            def send_message(self, msg): sent["msg"] = msg

        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(mailer.smtplib, "SMTP", FakeSMTP):
            out = mailer.send_rich_email("to@x.com", "Subj", "plain", "<b>html</b>",
                                         [("a.pdf", b"%PDF-1.4 x", "application/pdf")])
        self.assertEqual(out["status"], "Sent")
        msg = sent["msg"]
        self.assertTrue(sent["tls"])
        self.assertEqual(msg["To"], "to@x.com")
        parts = [p.get_content_type() for p in msg.walk()]
        self.assertIn("text/plain", parts)
        self.assertIn("text/html", parts)
        self.assertIn("application/pdf", parts)
        self.assertEqual(msg.get_body(("plain",)).get_content().strip(), "plain")

    def test_smtp_timeout_gives_helpful_detail_without_secrets(self):
        env = {"AUTOGUARD_SMTP_HOST": "smtp.test", "AUTOGUARD_SMTP_PORT": "587", "AUTOGUARD_SMTP_USERNAME": "u",
               "AUTOGUARD_SMTP_PASSWORD": "s3cret", "AUTOGUARD_EMAIL_FROM": "from@test.com"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(mailer.smtplib, "SMTP", side_effect=TimeoutError("timed out")):
            out = mailer.send_rich_email("to@x.com", "S", "t")
        self.assertEqual(out["status"], "Failed")
        self.assertIn("TimeoutError", out["detail"])
        self.assertIn("Resend", out["detail"])
        self.assertNotIn("s3cret", out["detail"])

    def test_resend_provider_payload(self):
        captured = {}

        class FakeResp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["body"] = req.data
            captured["auth"] = req.headers.get("Authorization")
            return FakeResp()

        with mock.patch.dict(os.environ, {"RESEND_API_KEY": "re_key", "RESEND_FROM_EMAIL": "a@b.dev"}, clear=True), \
                mock.patch.object(mailer.urllib.request, "urlopen", fake_urlopen):
            self.assertEqual(mailer.active_provider(), "resend")
            out = mailer.send_rich_email("to@x.com", "S", "t", "<p>h</p>", [("a.pdf", b"PDFDATA", "application/pdf")])
        import base64
        import json
        body = json.loads(captured["body"])
        self.assertEqual(out["status"], "Sent")
        self.assertEqual(captured["url"], "https://api.resend.com/emails")
        self.assertEqual(captured["auth"], "Bearer re_key")
        self.assertEqual(body["to"], ["to@x.com"])
        self.assertEqual(base64.b64decode(body["attachments"][0]["content"]), b"PDFDATA")


if __name__ == "__main__":
    unittest.main()
