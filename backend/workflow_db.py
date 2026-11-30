"""Persistence for the registration -> fault alert -> owner response -> service-centre workflow.

Uses the same SQLite file as the rest of AutoGuard (see database.py) and only adds new tables;
existing tables are untouched.
"""
import json
import re
import sqlite3
from contextlib import contextmanager

from database import connect

OPEN_STATUSES = ("Awaiting Owner", "Accepted", "Scheduled")
BOOKED_STATUSES = ("Accepted", "Scheduled")


@contextmanager
def tx():
    """Short-lived connection with an immediate write lock (safe against concurrent requests)."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def read():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def initialize_workflow_tables():
    with tx() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS registered_vehicles (
                vehicle_id TEXT PRIMARY KEY,
                registration_number TEXT NOT NULL UNIQUE,
                vin TEXT DEFAULT '',
                make TEXT NOT NULL,
                model TEXT NOT NULL,
                year INTEGER NOT NULL,
                fuel_type TEXT NOT NULL,
                odometer_km INTEGER NOT NULL DEFAULT 0,
                owner_name TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                owner_phone TEXT DEFAULT '',
                city TEXT NOT NULL,
                preferred_center_id TEXT DEFAULT '',
                registered_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS service_requests (
                request_id TEXT PRIMARY KEY,
                token TEXT NOT NULL UNIQUE,
                vehicle_id TEXT NOT NULL,
                registration_number TEXT NOT NULL,
                status TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                health INTEGER,
                service_type TEXT NOT NULL,
                fault_json TEXT NOT NULL,
                requirements_json TEXT NOT NULL,
                proposed_center_id TEXT NOT NULL,
                proposed_slot TEXT NOT NULL,
                final_center_id TEXT DEFAULT '',
                final_slot TEXT DEFAULT '',
                owner_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                responded_at TEXT DEFAULT '',
                owner_alert_status TEXT DEFAULT 'Pending',
                owner_alert_detail TEXT DEFAULT '',
                owner_alert_attempts INTEGER DEFAULT 0,
                owner_alert_last_attempt TEXT DEFAULT '',
                center_email_status TEXT DEFAULT 'Not requested',
                center_email_detail TEXT DEFAULT '',
                owner_confirm_status TEXT DEFAULT 'Not requested',
                owner_confirm_detail TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_sr_vehicle ON service_requests(vehicle_id);
            CREATE INDEX IF NOT EXISTS idx_sr_slot ON service_requests(final_center_id, final_slot);
            CREATE TABLE IF NOT EXISTS service_center_contacts (
                center_id TEXT PRIMARY KEY,
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            """
        )


# ------------------------------------------------------------------ registered vehicles

def _row(r):
    return dict(r) if r is not None else None


def create_registered_vehicle(rec):
    cols = list(rec.keys())
    try:
        with tx() as conn:
            conn.execute(
                f"INSERT INTO registered_vehicles ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                [rec[c] for c in cols],
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("A vehicle with this registration number is already registered.") from exc
    return rec


def list_registered_vehicles():
    with read() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM registered_vehicles ORDER BY registered_at DESC")]


def get_registered_vehicle(vehicle_id):
    with read() as conn:
        return _row(conn.execute("SELECT * FROM registered_vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone())


def get_registered_by_registration(registration_number):
    with read() as conn:
        return _row(conn.execute(
            "SELECT * FROM registered_vehicles WHERE registration_number=?", (registration_number,)).fetchone())


def next_vehicle_number(existing_ids, minimum=111):
    """Next fleet number after any AG-### already in use (seeded fleet uses AG-101..AG-110)."""
    highest = minimum - 1
    with read() as conn:
        ids = [r[0] for r in conn.execute("SELECT vehicle_id FROM registered_vehicles")]
    for vid in list(existing_ids) + ids:
        m = re.fullmatch(r"AG-(\d+)", str(vid))
        if m:
            highest = max(highest, int(m.group(1)))
    return highest + 1


# ------------------------------------------------------------------ service requests

def _request_from_row(r):
    if r is None:
        return None
    d = dict(r)
    d["fault"] = json.loads(d.pop("fault_json") or "{}")
    d["requirements"] = json.loads(d.pop("requirements_json") or "{}")
    return d


def create_service_request(rec):
    row = dict(rec)
    row["fault_json"] = json.dumps(row.pop("fault"))
    row["requirements_json"] = json.dumps(row.pop("requirements"))
    cols = list(row.keys())
    with tx() as conn:
        conn.execute(
            f"INSERT INTO service_requests ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
            [row[c] for c in cols],
        )
    return get_service_request(rec["request_id"])


def get_service_request(request_id):
    with read() as conn:
        return _request_from_row(conn.execute(
            "SELECT * FROM service_requests WHERE request_id=?", (request_id,)).fetchone())


def get_service_request_by_token(token):
    with read() as conn:
        return _request_from_row(conn.execute(
            "SELECT * FROM service_requests WHERE token=?", (token,)).fetchone())


def list_service_requests(limit=200):
    with read() as conn:
        return [_request_from_row(r) for r in conn.execute(
            "SELECT * FROM service_requests ORDER BY created_at DESC LIMIT ?", (limit,))]


def latest_request_for_vehicle(vehicle_id):
    with read() as conn:
        return _request_from_row(conn.execute(
            "SELECT * FROM service_requests WHERE vehicle_id=? ORDER BY created_at DESC LIMIT 1",
            (vehicle_id,)).fetchone())


def update_service_request(request_id, **fields):
    if not fields:
        return
    cols = list(fields.keys())
    with tx() as conn:
        conn.execute(
            f"UPDATE service_requests SET {','.join(c + '=?' for c in cols)} WHERE request_id=?",
            [fields[c] for c in cols] + [request_id],
        )


def count_booked(center_id, slot, conn=None):
    sql = ("SELECT COUNT(*) FROM service_requests WHERE final_center_id=? AND final_slot=? "
           "AND status IN (?,?)")
    args = (center_id, slot) + BOOKED_STATUSES
    if conn is not None:
        return conn.execute(sql, args).fetchone()[0]
    with read() as c:
        return c.execute(sql, args).fetchone()[0]


def booked_counts():
    """{(center_id, slot): count} for every confirmed booking."""
    with read() as conn:
        rows = conn.execute(
            "SELECT final_center_id, final_slot, COUNT(*) FROM service_requests "
            "WHERE status IN (?,?) AND final_slot != '' GROUP BY final_center_id, final_slot",
            BOOKED_STATUSES)
        return {(r[0], r[1]): r[2] for r in rows}


def decide_request(token, action, now_iso, capacity_lookup, final_center_id=None, final_slot=None, note=""):
    """Atomically record the owner's decision.

    Returns (request, error). `error` is None on success, otherwise a (http_status, message) tuple.
    Capacity and "still awaiting" are checked inside one write transaction so two clicks
    (or two people) cannot double-book the last place in a slot.
    """
    with tx() as conn:
        row = conn.execute("SELECT * FROM service_requests WHERE token=?", (token,)).fetchone()
        if row is None:
            return None, (404, "This service link is not valid.")
        status = row["status"]
        if status != "Awaiting Owner":
            return _request_from_row(row), (409, f"This request has already been answered ({status}).")
        if row["expires_at"] <= now_iso:
            conn.execute("UPDATE service_requests SET status='Expired' WHERE request_id=?", (row["request_id"],))
            return None, (410, "This service link has expired. A new alert will be sent if the issue persists.")

        if action == "decline":
            conn.execute(
                "UPDATE service_requests SET status='Declined', owner_note=?, responded_at=? WHERE request_id=?",
                (note, now_iso, row["request_id"]))
        else:
            capacity = capacity_lookup(final_center_id)
            if capacity is None:
                return None, (400, "Unknown service centre.")
            if count_booked(final_center_id, final_slot, conn) >= capacity:
                return None, (409, "That time slot has just been taken. Please choose another slot.")
            new_status = "Accepted" if action == "accept" else "Scheduled"
            conn.execute(
                "UPDATE service_requests SET status=?, final_center_id=?, final_slot=?, owner_note=?, "
                "responded_at=?, center_email_status='Queued', owner_confirm_status='Queued' WHERE request_id=?",
                (new_status, final_center_id, final_slot, note, now_iso, row["request_id"]))
        updated = conn.execute("SELECT * FROM service_requests WHERE request_id=?", (row["request_id"],)).fetchone()
        return _request_from_row(updated), None


def expire_stale_requests(now_iso):
    with tx() as conn:
        cur = conn.execute(
            "UPDATE service_requests SET status='Expired' WHERE status='Awaiting Owner' AND expires_at<=?",
            (now_iso,))
        return cur.rowcount


# ------------------------------------------------------------------ service centre contacts

def list_center_contacts():
    with read() as conn:
        return {r["center_id"]: dict(r) for r in conn.execute("SELECT * FROM service_center_contacts")}


def upsert_center_contact(center_id, email, phone, now_iso):
    with tx() as conn:
        conn.execute(
            "INSERT INTO service_center_contacts(center_id,email,phone,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(center_id) DO UPDATE SET email=excluded.email, phone=excluded.phone, "
            "updated_at=excluded.updated_at",
            (center_id, email, phone, now_iso))
