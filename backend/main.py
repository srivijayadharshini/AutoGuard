
import asyncio
import logging
import os
import random
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import uuid
from dotenv import load_dotenv
load_dotenv()
from database import initialize_database, save_repair, list_repairs, log_event, list_events, list_capa, save_capa, update_capa, save_email_notification, list_email_notifications
from email_notification_agent import build_service_center_email, build_owner_email, send_email, create_notification_record
from repair_feedback_agent import create_repair_record
from manufacturing_agent import generate_manufacturing_insights
from fastapi.middleware.cors import CORSMiddleware
from ml_detector import detect_anomaly
from diagnosis_agent import diagnose_vehicle
from master_agent import orchestrate_fleet
from customer_engagement_agent import generate_fleet_messages
from service_scheduler import (
    process_fleet_scheduling,
    get_service_centers,
)
import service_workflow as wf
from workflow_db import initialize_workflow_tables
from workflow_routes import build_router

logger = logging.getLogger("autoguard")
# --------------------------------------------------
# 1. INITIAL FLEET DATA
# --------------------------------------------------

vehicles = [
    {
        "id": "AG-101",
        "model": "Tata Nexon EV",
        "location": "Chennai",
        "temp": 38.8,
        "vibration": 2.41,
        "rpm": 1601,
        "voltage": 12.05,
    },
    {
        "id": "AG-102",
        "model": "Hyundai Creta",
        "location": "Bengaluru",
        "temp": 63.9,
        "vibration": 3.29,
        "rpm": 2533,
        "voltage": 11.73,
    },
    {
        "id": "AG-103",
        "model": "Mahindra XUV700",
        "location": "Coimbatore",
        "temp": 27.0,
        "vibration": 1.10,
        "rpm": 700,
        "voltage": 11.15,
    },
    {
        "id": "AG-104",
        "model": "Maruti Baleno",
        "location": "Chennai",
        "temp": 81.5,
        "vibration": 7.33,
        "rpm": 3181,
        "voltage": 12.40,
    },
    {
        "id": "AG-105",
        "model": "Kia Seltos",
        "location": "Hyderabad",
        "temp": 52.1,
        "vibration": 4.60,
        "rpm": 2785,
        "voltage": 12.68,
    },
    {
        "id": "AG-106",
        "model": "Toyota Innova",
        "location": "Mumbai",
        "temp": 61.8,
        "vibration": 5.78,
        "rpm": 1876,
        "voltage": 12.30,
    },
    {
        "id": "AG-107",
        "model": "Honda City",
        "location": "Pune",
        "temp": 39.9,
        "vibration": 4.07,
        "rpm": 1120,
        "voltage": 13.85,
    },
    {
        "id": "AG-108",
        "model": "Tata Harrier",
        "location": "Delhi",
        "temp": 81.6,
        "vibration": 7.42,
        "rpm": 2268,
        "voltage": 11.50,
    },
    {
        "id": "AG-109",
        "model": "Mahindra Thar",
        "location": "Jaipur",
        "temp": 45.0,
        "vibration": 2.80,
        "rpm": 1900,
        "voltage": 12.60,
    },
    {
        "id": "AG-110",
        "model": "MG Hector",
        "location": "Kochi",
        "temp": 58.0,
        "vibration": 3.10,
        "rpm": 2200,
        "voltage": 12.40,
    },
]


# --------------------------------------------------
# 2. HEALTH SCORING AND VEHICLE STATUS
# --------------------------------------------------

def calculate_health(vehicle):
    temperature_penalty = max(0, vehicle["temp"] - 60) * 0.5
    vibration_penalty = max(0, vehicle["vibration"] - 3) * 5
    voltage_penalty = max(0, 12.2 - vehicle["voltage"]) * 8

    total_penalty = (
        temperature_penalty
        + vibration_penalty
        + voltage_penalty
    )

    health = max(0, min(100, 100 - total_penalty))

    return round(health)


def update_status(vehicle):
    if vehicle["health"] >= 75:
        vehicle["status"] = "Healthy"
    elif vehicle["health"] >= 40:
        vehicle["status"] = "Warning"
    else:
        vehicle["status"] = "Critical"


def refresh_health_and_status():
    for vehicle in vehicles:
        vehicle["health"] = calculate_health(vehicle)
        update_status(vehicle)


# --------------------------------------------------
# 3. CENTRAL TELEMETRY ENGINE
# --------------------------------------------------

TELEMETRY_INTERVAL = 2

last_updated = None


def update_telemetry():
    """Update all shared fleet sensor readings."""

    global last_updated

    for vehicle in vehicles:

        # Simulated temperature fluctuation
        vehicle["temp"] = round(
            max(
                25,
                min(
                    110,
                    vehicle["temp"] + random.uniform(-2, 2)
                )
            ),
            1,
        )

        # Simulated vibration fluctuation
        vehicle["vibration"] = round(
            max(
                0.5,
                min(
                    10,
                    vehicle["vibration"] + random.uniform(-0.4, 0.4)
                )
            ),
            2,
        )

        # Simulated RPM fluctuation
        vehicle["rpm"] = int(
            max(
                700,
                min(
                    4500,
                    vehicle["rpm"] + random.randint(-150, 150)
                )
            )
        )

        # Simulated voltage fluctuation
        vehicle["voltage"] = round(
            max(
                10.5,
                min(
                    14.5,
                    vehicle["voltage"] + random.uniform(-0.15, 0.15)
                )
            ),
            2,
        )

        # Recalculate health and status
        vehicle["health"] = calculate_health(vehicle)
        update_status(vehicle)

    # Update timestamp AFTER all vehicles are updated
    last_updated = datetime.now(timezone.utc).isoformat()


# Initialize health, status and telemetry timestamp
refresh_health_and_status()
update_telemetry()


async def telemetry_loop():
    """Update fleet telemetry continuously."""

    while True:
        await asyncio.sleep(TELEMETRY_INTERVAL)
        update_telemetry()


# --------------------------------------------------
# 4. APPLICATION LIFECYCLE
# --------------------------------------------------

def run_workflow_cycle():
    """One pass of the service workflow: detect faults on registered vehicles, then send pending emails."""
    wf.run_fault_check(vehicles, assess_vehicle)
    wf.dispatch_pending_emails()


async def fault_watch_loop():
    """Watch registered vehicles; alert the owner when a vehicle needs immediate service."""

    while True:
        await asyncio.sleep(wf.watch_interval())

        try:
            # Blocking work (SQLite, PDF, SMTP) runs off the event loop so telemetry keeps updating.
            await asyncio.to_thread(run_workflow_cycle)
        except Exception:
            logger.exception("Fault-watch cycle failed")


@asynccontextmanager
async def lifespan(app: FastAPI):

    telemetry_task = asyncio.create_task(telemetry_loop())
    fault_watch_task = asyncio.create_task(fault_watch_loop())

    try:
        yield
    finally:
        for task in (fault_watch_task, telemetry_task):
            task.cancel()

            try:
                await task
            except asyncio.CancelledError:
                pass


# --------------------------------------------------
# 5. FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="AutoGuard API",
    description="Centralized simulated vehicle telemetry and diagnostic API",
    version="0.5.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# 6. CORS CONFIGURATION
# --------------------------------------------------

initialize_database()
initialize_workflow_tables()


# Optional admin key. When AUTOGUARD_ADMIN_KEY is set, every /api route except the owner's tokenised
# response links and the health check requires the X-Admin-Key header. Registered before CORS so that
# CORS headers are still added to 401 responses.
@app.middleware("http")
async def admin_key_guard(request: Request, call_next):
    key = os.getenv("AUTOGUARD_ADMIN_KEY", "")
    path = request.url.path

    if (
        key
        and path.startswith("/api/")
        and not path.startswith("/api/respond/")
        and path != "/api/health"
        and request.method != "OPTIONS"
    ):
        supplied = request.headers.get("x-admin-key", "")

        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse(
                {"detail": "Admin key required."},
                status_code=401,
            )

    return await call_next(request)


EXTRA_ORIGINS = [
    origin.strip()
    for origin in os.getenv("AUTOGUARD_CORS_ORIGINS", "").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        *EXTRA_ORIGINS,
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# 7. EARLY WARNING DETECTION
# --------------------------------------------------

def detect_early_warnings(vehicle):

    warnings = []

    if vehicle["temp"] >= 80:
        warnings.append({
            "type": "High Temperature",
            "severity": "High",
            "evidence": f"Temperature is {vehicle['temp']}°C",
        })

    if vehicle["vibration"] >= 7:
        warnings.append({
            "type": "Abnormal Vibration",
            "severity": "High",
            "evidence": f"Vibration is {vehicle['vibration']} mm/s",
        })

    if vehicle["voltage"] <= 11.5:
        warnings.append({
            "type": "Low Voltage",
            "severity": "Medium",
            "evidence": f"Voltage is {vehicle['voltage']} V",
        })

    if vehicle["rpm"] >= 3500:
        warnings.append({
            "type": "High RPM",
            "severity": "Medium",
            "evidence": f"RPM is {vehicle['rpm']}",
        })

    return warnings


# --------------------------------------------------
# 7B. REGISTRATION -> ALERT -> SERVICE WORKFLOW WIRING
# --------------------------------------------------

def refresh_vehicle(vehicle):
    """Recompute health and status for one vehicle (same rules as the fleet-wide refresh)."""

    vehicle["health"] = calculate_health(vehicle)
    update_status(vehicle)


def assess_vehicle(vehicle):
    """Existing agents, reused: ML detector + rule warnings + diagnosis."""

    ml_result = detect_anomaly(vehicle)
    warnings = detect_early_warnings(vehicle)
    diagnosis = diagnose_vehicle(vehicle, ml_result, warnings)

    return diagnosis, warnings, ml_result


# Registered vehicles from previous runs rejoin the live fleet.
wf.load_registered_into_fleet(vehicles, refresh_vehicle)

app.include_router(build_router(vehicles, refresh_vehicle, assess_vehicle))


# --------------------------------------------------
# 8. API ENDPOINTS
# --------------------------------------------------

FRONTEND_DIST = Path(
    os.getenv("AUTOGUARD_FRONTEND_DIST")
    or Path(__file__).resolve().parent.parent / "frontend" / "dist"
)


@app.get("/api/health")
def health_check():

    return {
        "status": "ok",
        "version": "0.5.0",
        "auth_required": bool(os.getenv("AUTOGUARD_ADMIN_KEY")),
        "vehicles_tracked": len(vehicles),
    }


@app.get("/api/auth-check")
def auth_check():

    # Reaching this handler means the admin-key guard (if enabled) accepted the request.
    return {"ok": True}


@app.get("/")
def home():

    # When the React build is present (Docker / production) serve it; otherwise keep the JSON status.
    index_file = FRONTEND_DIST / "index.html"

    if index_file.is_file():
        return FileResponse(index_file)

    return {
        "message": "AutoGuard API is running",
        "version": "0.5.0",
        "telemetry_interval_seconds": TELEMETRY_INTERVAL,
        "last_updated": last_updated,
    }


@app.get("/api/vehicles")
def get_vehicles():

    return vehicles


@app.get("/api/stats")
def get_stats():

    healthy = sum(
        vehicle["status"] == "Healthy"
        for vehicle in vehicles
    )

    warning = sum(
        vehicle["status"] == "Warning"
        for vehicle in vehicles
    )

    critical = sum(
        vehicle["status"] == "Critical"
        for vehicle in vehicles
    )

    return {
        "total": len(vehicles),
        "healthy": healthy,
        "warning": warning,
        "critical": critical,
        "last_updated": last_updated,
    }


@app.get("/api/alerts")
def get_alerts():

    return [
        vehicle
        for vehicle in vehicles
        if vehicle["status"] != "Healthy"
    ]


@app.get("/api/vehicles/{vehicle_id}")
def get_vehicle(vehicle_id: str):

    vehicle = next(
        (
            item
            for item in vehicles
            if item["id"] == vehicle_id
        ),
        None,
    )

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found",
        )

    return vehicle


@app.get("/api/diagnostics")
def get_diagnostics():

    results = []

    for vehicle in vehicles:

        warnings = detect_early_warnings(vehicle)

        if warnings:
            results.append({
                "vehicle_id": vehicle["id"],
                "model": vehicle["model"],
                "location": vehicle["location"],
                "health": vehicle["health"],
                "status": vehicle["status"],
                "warnings": warnings,
                "warning_count": len(warnings),
            })

    return results


@app.get("/api/telemetry-status")
def get_telemetry_status():

    return {
        "engine": "running",
        "update_interval_seconds": TELEMETRY_INTERVAL,
        "last_updated": last_updated,
        "vehicles_tracked": len(vehicles),
    }


# --------------------------------------------------
# 9. MACHINE LEARNING ANOMALY API
# --------------------------------------------------

@app.get("/api/ml-anomalies")
def get_ml_anomalies():

    results = []

    for vehicle in vehicles:

        ml_result = detect_anomaly(vehicle)

        results.append({
            "vehicle_id": vehicle["id"],
            "model": vehicle["model"],
            "location": vehicle["location"],
            "temp": vehicle["temp"],
            "vibration": vehicle["vibration"],
            "rpm": vehicle["rpm"],
            "voltage": vehicle["voltage"],
            "health": vehicle["health"],
            "status": vehicle["status"],
            "ml_status": ml_result["ml_status"],
            "anomaly_score": ml_result["anomaly_score"],
            "detector": ml_result["model"],
        })

    return {
        "detector": "Isolation Forest",
        "vehicles_analyzed": len(results),
        "results": results,
        "last_updated": last_updated,
    }



@app.get("/api/agent-diagnosis")
def get_agent_diagnosis():

    results = []

    for vehicle in vehicles:

        ml_result = detect_anomaly(vehicle)

        warnings = detect_early_warnings(vehicle)

        diagnosis = diagnose_vehicle(
            vehicle,
            ml_result,
            warnings
        )

        results.append(diagnosis)

    return {
        "agent": "Diagnosis Agent",
        "vehicles_analyzed": len(results),
        "results": results,
        "last_updated": last_updated,
    }



@app.get("/api/orchestrator")
def get_orchestrator_results():

    diagnosis_results = []

    for vehicle in vehicles:

        ml_result = detect_anomaly(vehicle)

        warnings = detect_early_warnings(vehicle)

        diagnosis = diagnose_vehicle(
            vehicle,
            ml_result,
            warnings
        )

        diagnosis_results.append(diagnosis)

    results = orchestrate_fleet(
        vehicles,
        diagnosis_results
    )

    return {
        "agent": "Master Orchestrator",
        "fleet_size": len(vehicles),
        "vehicles_processed": len(results),
        "results": results,
        "last_updated": last_updated,
    }


@app.get("/api/service-schedules")
def get_service_schedules():

    # Step 1: Generate diagnosis results
    diagnosis_results = []

    for vehicle in vehicles:

        ml_result = detect_anomaly(vehicle)

        warnings = detect_early_warnings(vehicle)

        diagnosis = diagnose_vehicle(
            vehicle,
            ml_result,
            warnings
        )

        diagnosis_results.append(diagnosis)

    # Step 2: Generate orchestrator routing
    orchestrator_results = orchestrate_fleet(
        vehicles,
        diagnosis_results
    )

    # Step 3: Process service scheduling
    schedules = process_fleet_scheduling(
        vehicles,
        orchestrator_results,
        diagnosis_results
    )

    # Step 4: Return results
    return {
        "agent": "Service Scheduling Agent",
        "fleet_size": len(vehicles),
        "vehicles_requiring_service": len(schedules),
        "schedules": schedules,
        "last_updated": last_updated,
    }


@app.get("/api/service-centers")
def get_service_center_data():

    return {
        "service_centers": get_service_centers(),
        "last_updated": last_updated,
    }


@app.get("/api/customer-engagement")
def get_customer_engagement():

    diagnosis_results = []

    # Generate diagnostic assessments
    for vehicle in vehicles:

        ml_result = detect_anomaly(vehicle)

        warnings = detect_early_warnings(vehicle)

        diagnosis = diagnose_vehicle(
            vehicle,
            ml_result,
            warnings
        )

        diagnosis_results.append(diagnosis)

    # Generate orchestrator routing
    orchestrator_results = orchestrate_fleet(
        vehicles,
        diagnosis_results
    )

    # Generate service proposals
    schedules = process_fleet_scheduling(
        vehicles,
        orchestrator_results,
        diagnosis_results
    )

    # Generate customer notification drafts
    messages = generate_fleet_messages(
        vehicles,
        diagnosis_results,
        schedules
    )

    return {
        "agent": "Customer Engagement Agent",
        "vehicles_analyzed": len(vehicles),
        "messages_generated": len(messages),
        "messages": messages,
        "last_updated": last_updated,
    }




# --------------------------------------------------
# REPAIR, MANUFACTURING, CAPA AND AUDIT API
# --------------------------------------------------
class RepairSubmission(BaseModel):
    vehicle_id: str
    technician_observation: str = Field(min_length=2)
    replaced_components: str = ''
    repair_action: str = Field(min_length=2)
    repair_status: str = 'Completed'
    repair_outcome: str = 'Resolved'
    service_center: str = ''
    service_type: str = ''

class CapaSubmission(BaseModel):
    component: str = Field(min_length=1)
    issue_pattern: str = Field(min_length=2)
    root_cause: str = ''
    corrective_action: str = Field(min_length=2)
    preventive_action: str = Field(min_length=2)

class CapaVerification(BaseModel):
    status: str
    verification_note: str = ''

class EmailDispatchRequest(BaseModel):
    vehicle_id: str
    owner_email: str = Field(min_length=5, max_length=254)
    service_center_email: str = Field(min_length=5, max_length=254)

@app.get('/api/repairs')
def api_list_repairs():
    return {'records': list_repairs()}

@app.post('/api/repairs')
def api_submit_repair(payload: RepairSubmission):
    vehicle = next((v for v in vehicles if v['id'] == payload.vehicle_id), None)
    if not vehicle: raise HTTPException(status_code=404, detail='Vehicle not found')
    diagnosis = diagnose_vehicle(vehicle, detect_anomaly(vehicle), detect_early_warnings(vehicle))
    schedule = {'service_center_name':payload.service_center, 'service_type':payload.service_type}
    record = create_repair_record(vehicle, diagnosis, schedule, payload.technician_observation,
      payload.replaced_components, payload.repair_action, payload.repair_status, payload.repair_outcome)
    save_repair(record)
    log_event('Repair recorded', record['repair_id'], record['feedback_timestamp'])
    return {'message':'Repair feedback saved', 'record':record}

@app.get('/api/manufacturing-insights')
def api_manufacturing_insights():
    insights=generate_manufacturing_insights(list_repairs())
    insights['capa_records']=list_capa()
    return insights

@app.get('/api/capa')
def api_list_capa():
    return {'records':list_capa()}

@app.post('/api/capa')
def api_create_capa(payload: CapaSubmission):
    record={'capa_id':'CAPA-'+uuid.uuid4().hex[:8].upper(), 'component':payload.component,
      'issue_pattern':payload.issue_pattern,'root_cause':payload.root_cause,
      'corrective_action':payload.corrective_action,'preventive_action':payload.preventive_action,
      'status':'Open','created_at':datetime.now(timezone.utc).isoformat(),'verification_note':''}
    save_capa(record); log_event('CAPA created',record['capa_id'],record['created_at'])
    return {'message':'CAPA record created','record':record}

@app.patch('/api/capa/{capa_id}/verify')
def api_verify_capa(capa_id: str, payload: CapaVerification):
    allowed={'Open','In Progress','Verified','Rejected'}
    if payload.status not in allowed: raise HTTPException(status_code=400,detail='Invalid status')
    changed=update_capa(capa_id,payload.status,payload.verification_note)
    if not changed: raise HTTPException(status_code=404,detail='CAPA record not found')
    log_event('CAPA status updated',f'{capa_id}: {payload.status}',datetime.now(timezone.utc).isoformat())
    return {'message':'CAPA updated','capa_id':capa_id,'status':payload.status}

@app.get('/api/audit-events')
def api_audit_events():
    return {'events':list_events(),'note':'Prototype application audit log; not a production security monitoring system.'}


# --------------------------------------------------
# DUAL EMAIL SERVICE NOTIFICATION WORKFLOW
# --------------------------------------------------
@app.get('/api/email-notifications')
def api_email_notifications():
    return {'records': list_email_notifications(),
            'smtp_configured': bool(__import__('email_notification_agent')._smtp_configured())}

@app.post('/api/email-notifications/dispatch')
def api_dispatch_service_emails(payload: EmailDispatchRequest):
    vehicle = next((v for v in vehicles if v['id'] == payload.vehicle_id), None)
    if not vehicle:
        raise HTTPException(status_code=404, detail='Vehicle not found')

    ml_result = detect_anomaly(vehicle)
    warnings = detect_early_warnings(vehicle)
    diagnosis = diagnose_vehicle(vehicle, ml_result, warnings)
    diagnoses = [diagnose_vehicle(v, detect_anomaly(v), detect_early_warnings(v)) for v in vehicles]
    routing = orchestrate_fleet(vehicles, diagnoses)
    schedules = process_fleet_scheduling(vehicles, routing, diagnoses)
    schedule = next((s for s in schedules if s.get('vehicle_id') == payload.vehicle_id
                     and s.get('booking_status') == 'Proposed'
                     and s.get('proposed_slot')), None)
    if not schedule:
        raise HTTPException(status_code=409, detail='No proposed appointment is available for this vehicle.')

    slot = schedule['proposed_slot']
    center_name = schedule.get('service_center') or 'AutoGuard Service Centre'
    results = []
    recipients = [
        ('service_center', payload.service_center_email,
         f"AutoGuard service request: {vehicle['id']} ({schedule.get('priority','Review')})",
         build_service_center_email(vehicle, diagnosis, schedule)),
        ('vehicle_owner', payload.owner_email,
         f"Vehicle service inspection recommended: {vehicle['id']}",
         build_owner_email(vehicle, diagnosis, schedule)),
    ]

    for recipient_type, recipient, subject, body in recipients:
        existing = next((r for r in list_email_notifications()
                        if r['vehicle_id'] == vehicle['id']
                        and r['appointment_slot'] == slot
                        and r['recipient_type'] == recipient_type), None)
        if existing and existing['status'] == 'Sent':
            results.append({'recipient_type': recipient_type, 'status': 'Already sent',
                            'detail': 'A notification for this appointment was previously sent.'})
            continue
        outcome = send_email(recipient, subject, body)
        record = create_notification_record(vehicle['id'], slot, recipient_type, recipient, subject, outcome)
        saved = save_email_notification(record)
        results.append({'recipient_type': recipient_type, 'status': saved['status'],
                        'detail': saved.get('detail','')})
        log_event('Email notification ' + saved['status'],
                  f"{vehicle['id']} | {recipient_type} | {recipient} | {slot}",
                  datetime.now(timezone.utc).isoformat())

    return {'vehicle_id': vehicle['id'], 'service_center': center_name,
            'proposed_slot': slot, 'results': results,
            'note': 'Appointment is a proposal, not a confirmed booking. Configure SMTP before live delivery.'}


# --------------------------------------------------
# PRODUCTION: SERVE THE BUILT REACT APP (registered last so every API route wins)
# --------------------------------------------------
if (FRONTEND_DIST / "index.html").is_file():

    if (FRONTEND_DIST / "assets").is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=FRONTEND_DIST / "assets"),
            name="assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend_fallback(full_path: str):

        if full_path.startswith(("api/", "docs", "openapi")):
            raise HTTPException(status_code=404, detail="Not found")

        root = FRONTEND_DIST.resolve()
        candidate = (FRONTEND_DIST / full_path).resolve()

        if root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)

        return FileResponse(FRONTEND_DIST / "index.html")
