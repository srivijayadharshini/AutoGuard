import os
import sqlite3
from pathlib import Path

# AUTOGUARD_DB_PATH lets a deployment keep the database on a persistent volume (e.g. /data/autoguard.db).
DB_PATH = Path(os.getenv('AUTOGUARD_DB_PATH') or Path(__file__).resolve().parent / 'autoguard.db')
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def initialize_database():
    with connect() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS repairs (
            repair_id TEXT PRIMARY KEY, vehicle_id TEXT NOT NULL, vehicle_model TEXT,
            service_center TEXT, service_type TEXT, risk_level TEXT,
            technician_observation TEXT, replaced_components TEXT, repair_action TEXT,
            repair_status TEXT, repair_outcome TEXT, feedback_timestamp TEXT
        );
        CREATE TABLE IF NOT EXISTS capa_records (
            capa_id TEXT PRIMARY KEY, component TEXT NOT NULL, issue_pattern TEXT NOT NULL,
            root_cause TEXT, corrective_action TEXT, preventive_action TEXT,
            status TEXT NOT NULL DEFAULT 'Open', created_at TEXT NOT NULL,
            verification_note TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
            detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS email_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id TEXT NOT NULL,
            appointment_slot TEXT NOT NULL,
            recipient_type TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            status TEXT NOT NULL,
            detail TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(vehicle_id, appointment_slot, recipient_type)
        );
        ''')

def save_repair(record):
    fields = list(record.keys())
    with connect() as conn:
        conn.execute(f"INSERT INTO repairs ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})", [record[k] for k in fields])

def list_repairs():
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM repairs ORDER BY feedback_timestamp DESC')]

def log_event(event, detail, timestamp):
    with connect() as conn:
        conn.execute('INSERT INTO audit_events(event,detail,created_at) VALUES(?,?,?)',(event,detail,timestamp))

def list_events():
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM audit_events ORDER BY id DESC LIMIT 100')]

def list_capa():
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM capa_records ORDER BY created_at DESC')]

def save_capa(record):
    fields=list(record.keys())
    with connect() as conn:
        conn.execute(f"INSERT INTO capa_records ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",[record[k] for k in fields])

def update_capa(capa_id, status, verification_note):
    with connect() as conn:
        cur=conn.execute('UPDATE capa_records SET status=?,verification_note=? WHERE capa_id=?',(status,verification_note,capa_id))
        return cur.rowcount


def save_email_notification(record):
    with connect() as conn:
        conn.execute(
            '''INSERT INTO email_notifications
            (vehicle_id, appointment_slot, recipient_type, recipient_email,
             subject, status, detail, created_at)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?)
             ON CONFLICT(vehicle_id, appointment_slot, recipient_type)
             DO UPDATE SET recipient_email=excluded.recipient_email,
             subject=excluded.subject, status=excluded.status,
             detail=excluded.detail, created_at=excluded.created_at
             WHERE email_notifications.status != 'Sent' ''',
            (record['vehicle_id'], record['appointment_slot'], record['recipient_type'],
             record['recipient_email'], record['subject'], record['status'],
             record.get('detail',''), record['created_at'])
        )
        row = conn.execute(
            '''SELECT * FROM email_notifications WHERE vehicle_id=? AND appointment_slot=?
            AND recipient_type=?''',
            (record['vehicle_id'], record['appointment_slot'], record['recipient_type'])
        ).fetchone()
        return dict(row)

def list_email_notifications():
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            'SELECT * FROM email_notifications ORDER BY id DESC LIMIT 200'
        )]
