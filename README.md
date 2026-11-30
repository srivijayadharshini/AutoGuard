# AutoGuard

Closed-loop automotive fleet monitoring and maintenance prototype.

## Current implementation
- Simulated fleet telemetry and rule-based early warnings
- Isolation Forest anomaly detection (synthetic baseline; not real-world validation)
- Evidence-based diagnosis assessment and Master Agent routing
- Capacity-aware, proposal-only service scheduling
- Customer message drafts
- Repair feedback, SQLite persistence and descriptive manufacturing summaries
- RCA/CAPA records and prototype audit trail
- Dual email notification workflow: separately composed owner and service-centre emails, SMTP delivery attempts and history
- **Vehicle registration -> alert -> service workflow (new in v0.5)** - see below

**Prototype scope:** Telemetry and service proposals are simulated. An appointment proposal is not a confirmed booking. The original manual Email Notifications page is unchanged; the new registration workflow sends emails automatically and requires an email provider (SMTP or Resend). The ML model is trained on synthetic baseline data. Manufacturing patterns are descriptive, not verified causal findings. The system is not certified for vehicle safety or production deployment.

## Vehicle registration -> service workflow (v0.5)
1. **Register a vehicle** (sidebar: *Vehicle Registration*): owner name/email/phone, registration number, make, model, year, fuel type, odometer, optional VIN, city and preferred service centre. The vehicle joins live monitoring immediately (it appears in Live Monitoring and Vehicle Fleet with its registration number).
2. **Live monitoring** works as before (telemetry, rules, Isolation Forest, diagnosis).
3. **Fault detected**: a background monitor checks registered vehicles every few seconds. When the existing diagnosis agent rates a vehicle High risk (or Critical health) for two consecutive checks, a *service request* is created with an earliest-free appointment proposal and the owner is emailed (HTML email + PDF alert). Only registered vehicles are emailed; the seeded demo fleet has no owner address.
4. **Owner responds** on a standalone page opened from the email (`/?respond=<token>`): *Accept*, *Choose a different time* (live capacity-aware slot picker) or *Not now*. Links expire after 72 hours and cannot be answered twice.
5. **Service centre notified**: on accept/schedule, the service centre receives a technical job-card email (vehicle, VIN, owner contact, readings, approximate parts/tools/labour/bay) with a PDF job card, and the owner receives a confirmation email with a PDF summary. The three emails are different in content and layout.
6. Everything is visible under *Service Requests*: status timeline, PDF downloads (owner alert, owner confirmation, service-centre job card), resend buttons for failed emails, and the service-centre contact editor.

Requirement estimates (parts, tools, time) are indicative, rule-based and contain no prices. Telemetry is still simulated. See `DEPLOY.md` for configuration and deployment.

## Running the tests
```powershell
cd backend
python -m unittest discover -s tests -v
```

## Windows setup
1. Extract the ZIP and open the `AutoGuard` folder in VS Code.
2. Backend terminal:
   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   copy ..\.env.example .env
   uvicorn main:app --reload
   ```
3. Frontend terminal:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
4. Open the Vite URL (normally http://localhost:5173). Backend API docs: http://127.0.0.1:8000/docs.

## Email configuration
Edit `backend/.env` (copy from `.env.example` at the project root). SMTP is shown below; an HTTPS provider (Resend) is also supported - see `DEPLOY.md`. Configure:

- `AUTOGUARD_SMTP_HOST` (Gmail: `smtp.gmail.com`)
- `AUTOGUARD_SMTP_PORT` (Gmail STARTTLS: `587`)
- `AUTOGUARD_SMTP_USERNAME` (sender account)
- `AUTOGUARD_SMTP_PASSWORD` (for Gmail, use an App Password where supported; do not use your normal account password)
- `AUTOGUARD_EMAIL_FROM` (sender address)

Restart the backend after changing the environment. In the **Email Notifications** dashboard page, select a vehicle, enter the owner's email and the service centre's email, then click **Send Separate Emails**. The service-centre message includes technical indicators and inspection request details; the owner message is customer-friendly. Both include the proposed slot, not a confirmed appointment. The backend stores each attempt in the SQLite email history. A message marked `Sent` means the SMTP server accepted it, not that the recipient read it.

Email attempts are idempotent for the same vehicle, appointment slot and recipient type after a successful `Sent` status. Failed or unconfigured attempts may be retried. Never commit `.env` or share email credentials.

## Deployment
See `DEPLOY.md` (Docker, Render, any VPS). `Dockerfile` and `docker-compose.yml` are included.

## Data storage
SQLite database: `backend/autoguard.db` (or `AUTOGUARD_DB_PATH`). Back up this file before deleting or resetting the project. It stores repair/CAPA/audit and notification records.

## API documentation
When the backend is running, open http://127.0.0.1:8000/docs.

## Remaining limitations / production hardening
- Live OBD/CAN/ESP32 data ingestion is not connected.
- LLM/LangGraph agent reasoning and RAG are not wired in.
- Optimization beyond heuristic scheduling is not implemented.
- Trust/Security is a basic audit trail, not UEBA, authentication, authorization, or security monitoring.
- CAPA verification is manually recorded, not automated recurrence evidence.
- Model evaluation and MLflow tracking are not configured.
- SMTP delivery was not tested with a real account in this environment.
- Frontend dependencies could not be installed and the production build could not be verified here.
- Before production use: add authentication, access controls, rate limiting, secret management, a persistent job queue, monitored retries, backups, validation and real-data/model testing.
