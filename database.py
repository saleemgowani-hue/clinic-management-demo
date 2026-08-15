"""
database.py
Database layer for SN Clinic Management System (SaaS Edition)
Handles schema, migrations, and all data access functions.
Multi-tenant: every clinic/branch is a "center" - all data is scoped by center_id
so this single database can safely serve many paying clinics at once.
"""

import sqlite3
import hashlib
from datetime import datetime

DB_NAME = "clinic.db"

# 25 pre-issued 1-year license keys, ready to hand out to paying clinics.
# Each key can be used once (see licensing.py) and is valid for 365 days
# from the day it's activated inside the app.
PREISSUED_LICENSE_KEYS = [
    "SNCL-2QPAZ-3HHJ4-75RZF", "SNCL-2ZP55-MNYE2-74K98", "SNCL-5T89G-SAA8N-4BSRY",
    "SNCL-6G2RV-3YBXF-DQ2TR", "SNCL-6JERK-VHFNU-T37QC", "SNCL-83DW2-TTMXV-5F99M",
    "SNCL-9XGAB-V22D3-DRTYE", "SNCL-A9QTT-ZKEAK-YTWP7", "SNCL-GSG7S-3XH5B-RD8SY",
    "SNCL-H7RM6-ZBVDR-3JTSM", "SNCL-H9M5S-Q3NX7-FU7WM", "SNCL-J85U4-E5Y3S-6YC4C",
    "SNCL-KBP9A-PC6MD-Y9ZUT", "SNCL-MP8JB-U4VPM-9KGDC", "SNCL-NRJHV-3XU8Z-XG3R4",
    "SNCL-PXFVJ-WFM44-UJCST", "SNCL-Q45DR-E4ZXX-NSUJV", "SNCL-QYSF3-4HFF8-BKYSK",
    "SNCL-R22MS-G8V8N-H92KB", "SNCL-T8M4G-5UBJA-C3YK8", "SNCL-TBT9K-2ZUDN-7VW47",
    "SNCL-VQDNH-FKWMB-WWCZY", "SNCL-WPBJJ-QKSSX-PZY2C", "SNCL-Y2GD3-ZXGF9-YGJPT",
    "SNCL-Z72DN-DP55G-HZH5S",
]


# -----------------------------------------------------------------------------
# CONNECTION
# -----------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_pass(password):
    return hashlib.sha256(password.encode()).hexdigest()


# -----------------------------------------------------------------------------
# SCHEMA + MIGRATIONS
# -----------------------------------------------------------------------------
def init_db():
    conn = get_db()
    c = conn.cursor()

    # ---- Center (tenant / branch) ----
    c.execute("""CREATE TABLE IF NOT EXISTS center (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        center_code TEXT UNIQUE,
        name TEXT NOT NULL,
        city TEXT,
        address TEXT,
        phone TEXT,
        plan TEXT DEFAULT 'Trial',
        plan_expiry TEXT,
        is_active INTEGER DEFAULT 1,
        created_at TEXT
    )""")

    # ---- User (login accounts) ----
    c.execute("""CREATE TABLE IF NOT EXISTS user (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT,
        role TEXT NOT NULL,
        center_id INTEGER,
        is_active INTEGER DEFAULT 1,
        created_at TEXT
    )""")

    # ---- Patient ----
    c.execute("""CREATE TABLE IF NOT EXISTS patient (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_code TEXT UNIQUE,
        name TEXT NOT NULL,
        guardian_name TEXT,
        age INTEGER,
        gender TEXT,
        mobile TEXT,
        address TEXT,
        center_id INTEGER,
        created_at TEXT
    )""")

    # ---- Appointment ----
    c.execute("""CREATE TABLE IF NOT EXISTS appointment (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        doctor_name TEXT,
        appt_date TEXT NOT NULL,
        appt_time TEXT,
        reason TEXT,
        status TEXT DEFAULT 'Booked',
        center_id INTEGER,
        created_at TEXT,
        FOREIGN KEY(patient_id) REFERENCES patient(id)
    )""")

    # ---- Consultation ----
    c.execute("""CREATE TABLE IF NOT EXISTS consultation (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        visit_date TEXT,
        symptoms TEXT,
        diagnosis TEXT,
        prescription TEXT,
        next_visit TEXT,
        doctor_name TEXT,
        center_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patient(id)
    )""")

    # ---- Fee / Billing ----
    c.execute("""CREATE TABLE IF NOT EXISTS fee (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        consultation_fee REAL DEFAULT 0,
        medicine_fee REAL DEFAULT 0,
        other_charges REAL DEFAULT 0,
        discount REAL DEFAULT 0,
        total REAL DEFAULT 0,
        payment_mode TEXT,
        paid_on TEXT,
        center_id INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patient(id)
    )""")

    # ---- Medicine Inventory ----
    c.execute("""CREATE TABLE IF NOT EXISTS medicine (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        batch_no TEXT,
        expiry_date TEXT,
        stock INTEGER DEFAULT 0,
        low_stock_alert INTEGER DEFAULT 10,
        unit_price REAL DEFAULT 0,
        center_id INTEGER
    )""")

    # ---- Staff ----
    c.execute("""CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_code TEXT UNIQUE,
        name TEXT NOT NULL,
        designation TEXT,
        mobile TEXT,
        city TEXT,
        address TEXT,
        joining_date TEXT,
        salary REAL DEFAULT 0,
        status TEXT DEFAULT 'Active',
        center_id INTEGER,
        created_at TEXT
    )""")

    # ---- Attendance ----
    c.execute("""CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_id INTEGER,
        att_date TEXT NOT NULL,
        status TEXT DEFAULT 'Present',
        center_id INTEGER,
        FOREIGN KEY(staff_id) REFERENCES staff(id)
    )""")

    # ---- License Keys (1-year activation codes) ----
    c.execute("""CREATE TABLE IF NOT EXISTS license_key (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        license_key TEXT UNIQUE NOT NULL,
        duration_days INTEGER DEFAULT 365,
        status TEXT DEFAULT 'Unused',
        used_by_center_id INTEGER,
        activated_on TEXT,
        expires_on TEXT,
        created_at TEXT
    )""")

    # ---- Expenses ----
    c.execute("""CREATE TABLE IF NOT EXISTS expense (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT,
        description TEXT,
        amount REAL DEFAULT 0,
        expense_date TEXT,
        center_id INTEGER,
        created_at TEXT
    )""")

    conn.commit()

    # ---- Lightweight auto-migrations (safe to re-run) ----
    _ensure_columns(c, "staff", {
        "status": "TEXT DEFAULT 'Active'",
        "center_id": "INTEGER",
        "created_at": "TEXT",
    })
    _ensure_columns(c, "patient", {
        "center_id": "INTEGER",
        "created_at": "TEXT",
    })
    _ensure_columns(c, "user", {
        "center_id": "INTEGER",
        "full_name": "TEXT",
        "is_active": "INTEGER DEFAULT 1",
        "created_at": "TEXT",
    })
    _ensure_columns(c, "center", {
        "plan": "TEXT DEFAULT 'Trial'",
        "plan_expiry": "TEXT",
        "is_active": "INTEGER DEFAULT 1",
        "phone": "TEXT",
        "pending_plan": "TEXT",
        "razorpay_link_id": "TEXT",
        "razorpay_link_url": "TEXT",
        "razorpay_link_status": "TEXT",
    })
    _ensure_columns(c, "appointment", {
        "reason": "TEXT",
        "center_id": "INTEGER",
        "created_at": "TEXT",
    })
    _ensure_columns(c, "consultation", {
        "doctor_name": "TEXT",
        "center_id": "INTEGER",
    })
    _ensure_columns(c, "fee", {
        "other_charges": "REAL DEFAULT 0",
        "center_id": "INTEGER",
    })
    _ensure_columns(c, "medicine", {
        "batch_no": "TEXT",
        "expiry_date": "TEXT",
        "center_id": "INTEGER",
    })
    _ensure_columns(c, "attendance", {
        "center_id": "INTEGER",
    })

    conn.commit()

    # ---- Seed default center ----
    c.execute("SELECT * FROM center WHERE center_code='CTR001'")
    if not c.fetchone():
        c.execute(
            """INSERT INTO center (center_code, name, city, address, phone, plan, is_active, created_at)
               VALUES ('CTR001', 'Main Branch', 'Raipur', 'Central Office', '', 'Active', 1, ?)""",
            (now(),),
        )
        conn.commit()

    main_center = c.execute("SELECT id FROM center WHERE center_code='CTR001'").fetchone()

    # ---- Seed default super-admin ----
    c.execute("SELECT * FROM user WHERE username='admin'")
    if not c.fetchone():
        c.execute(
            """INSERT INTO user (username, password_hash, full_name, role, center_id, is_active, created_at)
               VALUES ('admin', ?, 'Super Admin', 'superadmin', ?, 1, ?)""",
            (hash_pass("admin123"), main_center["id"] if main_center else None, now()),
        )
        conn.commit()

    # ---- Seed the 25 pre-issued 1-year license keys (only once) ----
    c.execute("SELECT COUNT(*) FROM license_key")
    if c.fetchone()[0] == 0:
        for key_str in PREISSUED_LICENSE_KEYS:
            c.execute(
                """INSERT OR IGNORE INTO license_key (license_key, duration_days, status, created_at)
                   VALUES (?, 365, 'Unused', ?)""",
                (key_str, now()),
            )
        conn.commit()

    conn.close()


def _ensure_columns(cursor, table, columns: dict):
    cursor.execute(f"PRAGMA table_info({table})")
    existing = [col[1] for col in cursor.fetchall()]
    for col_name, col_type in columns.items():
        if col_name not in existing:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")


# -----------------------------------------------------------------------------
# CODE GENERATORS
# -----------------------------------------------------------------------------
def next_patient_code():
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM patient").fetchone()[0] + 1
    conn.close()
    return f"P{count:05d}"


def next_employee_code():
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0] + 1
    conn.close()
    return f"E{count:05d}"


def next_center_code():
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM center").fetchone()[0] + 1
    conn.close()
    return f"CTR{count:03d}"


# -----------------------------------------------------------------------------
# CENTER / TENANT HELPERS
# -----------------------------------------------------------------------------
def get_centers_dropdown(active_only=False):
    conn = get_db()
    q = "SELECT id, center_code, name, city FROM center"
    if active_only:
        q += " WHERE is_active=1"
    q += " ORDER BY city, name"
    try:
        rows = conn.execute(q).fetchall()
        conn.close()
        return {r["id"]: f"{r['name']} - {r['city']} ({r['center_code']})" for r in rows}
    except Exception:
        conn.close()
        return {}


def get_unique_cities():
    conn = get_db()
    try:
        cities = [r[0] for r in conn.execute(
            "SELECT DISTINCT city FROM center WHERE city IS NOT NULL AND city != '' ORDER BY city"
        ).fetchall()]
        conn.close()
        return ["All Cities"] + cities
    except Exception:
        conn.close()
        return ["All Cities"]


def get_user_city(center_id):
    if not center_id:
        return "All Cities"
    conn = get_db()
    res = conn.execute("SELECT city FROM center WHERE id=?", (center_id,)).fetchone()
    conn.close()
    return res["city"] if res else "All Cities"


def get_center_name(center_id):
    if not center_id:
        return "-"
    conn = get_db()
    res = conn.execute("SELECT name FROM center WHERE id=?", (center_id,)).fetchone()
    conn.close()
    return res["name"] if res else "-"


# -----------------------------------------------------------------------------
# PATIENT HELPERS
# -----------------------------------------------------------------------------
def get_patients_dropdown(center_id=None):
    conn = get_db()
    try:
        q = "SELECT id, patient_code, name FROM patient"
        params = []
        if center_id:
            q += " WHERE center_id=?"
            params.append(center_id)
        q += " ORDER BY name"
        rows = conn.execute(q, params).fetchall()
        conn.close()
        return {r["id"]: f"{r['name']} ({r['patient_code']})" for r in rows}
    except Exception:
        conn.close()
        return {}
