"""
licensing.py
Handles 1-year license key activation for clinics. A license key is a
single-use code that, once entered by a clinic Admin, extends that clinic's
plan validity by `duration_days` (365 by default) from the day it's activated.

Keys are stored in the `license_key` table (see database.py) and are seeded
with 25 ready-to-sell keys on first run (PREISSUED_LICENSE_KEYS).
"""

import secrets
from datetime import datetime, timedelta

import database as db

# Characters chosen to avoid visual ambiguity (no 0/O, 1/I/L).
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_license_key() -> str:
    """Generates one new, nicely formatted license key (not yet saved to DB)."""
    groups = ["".join(secrets.choice(ALPHABET) for _ in range(5)) for _ in range(3)]
    return "SNCL-" + "-".join(groups)


def create_new_keys(count: int = 10, duration_days: int = 365) -> list:
    """Generates `count` brand-new unique keys and inserts them as 'Unused'."""
    conn = db.get_db()
    created = []
    try:
        while len(created) < count:
            key_str = generate_license_key()
            existing = conn.execute("SELECT id FROM license_key WHERE license_key=?", (key_str,)).fetchone()
            if existing:
                continue
            conn.execute(
                """INSERT INTO license_key (license_key, duration_days, status, created_at)
                   VALUES (?, ?, 'Unused', ?)""",
                (key_str, duration_days, db.now()),
            )
            created.append(key_str)
        conn.commit()
    finally:
        conn.close()
    return created


def activate_key(key_str: str, center_id: int):
    """
    Attempts to activate a license key for the given center.
    Returns (success: bool, message: str, new_expiry: str|None).
    On success, extends/sets the center's plan to 'Licensed' with a
    plan_expiry of today + the key's duration_days, and marks the key 'Used'.
    """
    key_str = (key_str or "").strip().upper()
    if not key_str:
        return False, "Please enter a license key.", None

    conn = db.get_db()
    try:
        row = conn.execute("SELECT * FROM license_key WHERE license_key=?", (key_str,)).fetchone()
        if not row:
            return False, "That license key was not recognized. Please check and try again.", None
        if row["status"] == "Used":
            return False, "This license key has already been used.", None
        if row["status"] == "Revoked":
            return False, "This license key has been revoked. Please contact support.", None

        expires_on = (datetime.now() + timedelta(days=row["duration_days"] or 365)).strftime("%Y-%m-%d")

        conn.execute(
            """UPDATE license_key SET status='Used', used_by_center_id=?, activated_on=?, expires_on=?
               WHERE id=?""",
            (center_id, db.now(), expires_on, row["id"]),
        )
        conn.execute(
            "UPDATE center SET plan='Licensed', plan_expiry=?, is_active=1 WHERE id=?",
            (expires_on, center_id),
        )
        conn.commit()
        return True, f"License activated! Valid until {expires_on}.", expires_on
    finally:
        conn.close()


def list_keys():
    """Returns all license keys with their status, for the Super Admin view."""
    conn = db.get_db()
    try:
        rows = conn.execute(
            """SELECT lk.license_key, lk.status, lk.duration_days, lk.activated_on, lk.expires_on,
                      c.name as used_by_clinic
               FROM license_key lk LEFT JOIN center c ON lk.used_by_center_id = c.id
               ORDER BY lk.id"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
