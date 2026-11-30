# Deploying AutoGuard v0.5

AutoGuard is one FastAPI process (API + live telemetry + fault watcher) that can also serve the built React app, backed by a SQLite file.

## 1. Run locally (development)
```powershell
cd backend
python -m venv venv ; .\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy ..\.env.example .env        # then edit it
uvicorn main:app --reload
# second terminal
cd frontend ; npm install ; npm run dev     # http://localhost:5173
```
Or use `START_BACKEND.bat` and `START_FRONTEND.bat`.

## 2. Docker (single container, recommended)
```bash
cp .env.example .env        # edit: email provider, AUTOGUARD_PUBLIC_URL, AUTOGUARD_ADMIN_KEY ...
docker compose up --build   # http://localhost:8000
```
The image builds the frontend, serves it from the backend on one port, stores data in the `autoguard-data` volume and sets `TZ=Asia/Kolkata` (appointment slots use the server clock).

## 3. Hosted (Render, Railway, VPS)
- **Render**: `render.yaml` is a blueprint. Set `AUTOGUARD_PUBLIC_URL` to the service URL after the first deploy. A persistent disk needs a paid instance.
- **Any Docker host / VPS**: build the Dockerfile, mount a volume at `/data`, set the environment variables below, expose port 8000 behind HTTPS.
- Run **one worker/instance only**: live telemetry and the fault watcher keep state in memory.

## 4. Environment variables
See `.env.example` for the full annotated list. The ones that matter:

| Variable | Why |
|---|---|
| `AUTOGUARD_PUBLIC_URL` | Base URL used in the Accept / Choose another time links. Must be reachable by owners. |
| `AUTOGUARD_SMTP_*` + `AUTOGUARD_EMAIL_FROM` **or** `RESEND_API_KEY` + `RESEND_FROM_EMAIL` | Email delivery. |
| `AUTOGUARD_SERVICE_CENTER_EMAIL` | Default inbox for job cards; per-centre emails can be set in *Service Requests*. |
| `AUTOGUARD_ADMIN_KEY` | Protects the dashboard and all admin APIs. Owner links stay public (they use unguessable tokens). Set this on any public deployment. |
| `AUTOGUARD_DEMO_TOOLS=0` | Hides/disables "Simulate fault" in production. |
| `AUTOGUARD_DB_PATH` | Put the SQLite file on persistent storage. |

## 5. Email setup notes
- **SMTP** (Gmail): use an App Password, port 587. Many hosts and some campus/corporate networks block outbound SMTP; a `TimeoutError` in the request timeline usually means this.
- **Resend** (HTTPS, no SMTP port needed): create an API key. Until you verify a sending domain, Resend only delivers to your own account email, so verify a domain before emailing real owners.
- "Sent" means the provider accepted the message, not that it was delivered or read. Failed owner alerts are retried up to 3 times; everything can be resent from the Service Requests page.

## 6. Before real use
- **Rotate any credential that has ever been in a file you shared or zipped** (the originally supplied `.env`/`.env.example` contained live-looking SMTP and API secrets; they are not included in this package).
- Telemetry is still simulated; the app labels this in emails/PDFs (`AUTOGUARD_DATA_SOURCE_NOTE`).
- Add authentication/roles, rate limiting and monitoring beyond the single admin key if exposing to many users.
- Back up the SQLite file.
- PDFs use a built-in Latin font; names written in non-Latin scripts will show as `?`.
