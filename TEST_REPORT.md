# AutoGuard smoke-test report (build work)

## Verified in this environment
- Python compilation: all backend `.py` modules compiled successfully.
- FastAPI import and TestClient startup: successful.
- GET endpoints smoke-tested: `/`, `/api/vehicles`, `/api/diagnostics`, `/api/ml-anomalies`, `/api/agent-diagnosis`, `/api/orchestrator`, `/api/service-schedules`, `/api/customer-engagement`, `/api/service-centers`, `/api/repairs`, `/api/manufacturing-insights`, `/api/capa`, `/api/audit-events`, `/api/email-notifications` returned HTTP 200.
- Email dispatch endpoint: returned HTTP 200 for a test vehicle and recorded the two recipient attempts as `Not configured` because no SMTP secrets were supplied. Test entries were removed afterward.
- Email notification storage schema and API integration: exercised.
- React/Vite production build: not verified; dependency installation timed out.
- SMTP live delivery: not verified; no live credentials were supplied.

## Important
Smoke tests do not constitute production certification. This prototype uses synthetic telemetry and generated scheduling proposals. It requires security hardening, real-data integration, tests and operational deployment controls before production use.

## v0.5 workflow verification (build environment)
Run in a sandbox without network access, so FastAPI and Vite could not be installed there:
- `python -m unittest discover -s tests`: 37 tests pass (validation, registration, fault trigger and streak logic, capacity, owner decisions, expiry, email content differences, PDF generation, SMTP/Resend request construction, retry and recovery).
- End-to-end HTTP + browser run: the real `main.py` and `workflow_routes.py` were executed behind a minimal FastAPI/pydantic stand-in (not the real framework) with a fake SMTP server; the compiled React app was driven in headless Chromium (register -> simulate fault -> owner email -> accept / reschedule on a phone-sized viewport -> service-centre and owner emails with PDFs -> dashboard downloads). All 18 pre-existing GET endpoints still returned 200. Admin-key sign-in tested.
- PDFs were rendered to images and inspected; HTML emails were rendered and inspected.
- NOT verified: the real FastAPI/uvicorn runtime, the real `vite build`, the Docker build, real SMTP/Resend delivery, rendering in Gmail/Outlook, Indic-script names in PDFs.
Please run `pip install -r requirements.txt`, the unit tests, `npm install && npm run build` and a real test email on your machine before relying on it.
