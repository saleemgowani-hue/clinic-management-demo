"""
app.py
SN Clinic Management System - SaaS Edition
A multi-tenant clinic/hospital management platform built with Streamlit.
Every clinic that signs up becomes its own "Center" (tenant) - all patient,
staff, billing and appointment data stays isolated to that center, so this
one app + database can be sold to many clinics at once.
"""

import hashlib
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import database as db
import invoice as inv
import billing
import licensing as lic

# -----------------------------------------------------------------------------
# 1. PAGE CONFIG & STYLING
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="SN Clinic Management System",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    div[data-testid="stMetricLabel"],
    div[data-testid="stMetricValue"],
    div[data-testid="stMetricDelta"],
    .stMetric label,
    p, span, h1, h2, h3, h4, h5, h6 {
        color: inherit !important;
    }
    h1, h2, h3, h4, h5, h6 { font-weight: 700 !important; }

    div[data-testid="stMetric"] {
        padding: 12px 16px !important;
        border-radius: 10px !important;
        border: 1px solid #d1d5db !important;
        border-left: 6px solid #0284c7 !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.08) !important;
    }

    div[data-testid="stForm"], div.stTextInput { max-width: 640px !important; }

    .plan-badge {
        display: inline-block;
        padding: 3px 12px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 700;
        background: #0284c7;
        color: white !important;
    }
    </style>
""",
    unsafe_allow_html=True,
)

db.init_db()


def colored_metric(container, label, value, color, delta=None, icon=""):
    """Renders a professional colorful metric card (used on the Dashboard)."""
    delta_html = f'<div style="font-size:0.78rem;opacity:0.9;margin-top:2px;">{delta}</div>' if delta else ""
    container.markdown(
        f"""
        <div style="background:linear-gradient(135deg, {color} 0%, {color}cc 100%);
                    border-radius:14px; padding:16px 18px; color:white;
                    box-shadow:0 3px 8px rgba(0,0,0,0.15); min-height:92px;">
            <div style="font-size:0.8rem; opacity:0.92; font-weight:600;">{icon} {label}</div>
            <div style="font-size:1.65rem; font-weight:800; margin-top:4px;">{value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

ROLE_MENU = {
    "superadmin": ["Dashboard", "Patients", "Appointments", "Follow-ups", "Fees & Billing",
                    "Medicines Inventory", "Staff Directory", "Daily Attendance",
                    "Center Management", "Reports & Analytics", "Users Management"],
    "admin": ["Dashboard", "Patients", "Appointments", "Follow-ups", "Fees & Billing",
              "Medicines Inventory", "Staff Directory", "Daily Attendance",
              "Reports & Analytics", "Users Management", "Billing & Upgrade"],
    "doctor": ["Dashboard", "Patients", "Appointments", "Follow-ups", "Reports & Analytics"],
    "receptionist": ["Dashboard", "Patients", "Appointments", "Fees & Billing", "Medicines Inventory"],
    "hr": ["Dashboard", "Staff Directory", "Daily Attendance", "Reports & Analytics"],
}

# Icon + color per menu item, used to render the sidebar as colorful buttons (no dropdown).
MENU_ICONS = {
    "Dashboard": "📊", "Patients": "🧑‍🤝‍🧑", "Appointments": "📅", "Follow-ups": "🔁",
    "Fees & Billing": "💳", "Medicines Inventory": "💊", "Staff Directory": "🧑‍⚕️",
    "Daily Attendance": "🗓️", "Center Management": "🏢", "Reports & Analytics": "📈",
    "Users Management": "👤", "Billing & Upgrade": "💰",
}
MENU_COLORS = {
    "Dashboard": "#0284c7", "Patients": "#059669", "Appointments": "#7c3aed", "Follow-ups": "#db2777",
    "Fees & Billing": "#d97706", "Medicines Inventory": "#0891b2", "Staff Directory": "#65a30d",
    "Daily Attendance": "#4f46e5", "Center Management": "#dc2626", "Reports & Analytics": "#0d9488",
    "Users Management": "#9333ea", "Billing & Upgrade": "#ea580c",
}


# -----------------------------------------------------------------------------
# 2. AUTHENTICATION / SAAS ONBOARDING
# -----------------------------------------------------------------------------
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False
    st.session_state["user_id"] = None
    st.session_state["username"] = ""
    st.session_state["full_name"] = ""
    st.session_state["role"] = ""
    st.session_state["center_id"] = None
    st.session_state["license_expired"] = False

if not st.session_state["logged_in"]:
    st.title("🏥 SN Clinic Management System")
    st.caption("Cloud-based practice management, billing & patient records for clinics — SaaS Edition")
    col1, col2, col3 = st.columns([1, 1.6, 1])

    with col2:
        auth_tab1, auth_tab2, auth_tab3 = st.tabs(
            ["🔐 Login", "🏥 Register New Clinic", "🙋 Join Existing Clinic"]
        )

        # ---- LOGIN ----
        with auth_tab1:
            st.subheader("Login to System")
            user_input = st.text_input("Username", key="login_user")
            pass_input = st.text_input("Password", type="password", key="login_pass")

            if st.button("Login", use_container_width=True, key="login_btn"):
                conn = db.get_db()
                user = conn.execute(
                    "SELECT * FROM user WHERE username=? AND password_hash=?",
                    (user_input.strip(), db.hash_pass(pass_input)),
                ).fetchone()
                conn.close()

                if user and (user["is_active"] if "is_active" in user.keys() else 1):
                    role_lower = user["role"].lower()
                    center_row = None
                    if user["center_id"]:
                        center_row = conn2 = None
                        conn2 = db.get_db()
                        center_row = conn2.execute("SELECT * FROM center WHERE id=?", (user["center_id"],)).fetchone()
                        conn2.close()

                    # Enforce clinic plan/trial expiry & active status (skip for platform superadmin)
                    license_expired = False
                    if role_lower != "superadmin" and center_row is not None:
                        if not center_row["is_active"]:
                            st.error("🚫 This clinic's account has been suspended. Please contact support to reactivate.")
                            st.stop()
                        expiry = center_row["plan_expiry"]
                        if expiry and datetime.strptime(expiry, "%Y-%m-%d").date() < date.today():
                            if role_lower == "admin":
                                # Admins can still log in (read-only, renewal only) so they can
                                # pay/activate a license to restore full access for their staff.
                                license_expired = True
                            else:
                                st.error(
                                    f"⏰ Your clinic's **{center_row['plan']}** plan expired on {expiry}. "
                                    f"Please ask your clinic Admin to renew the plan."
                                )
                                st.stop()

                    st.session_state["logged_in"] = True
                    st.session_state["user_id"] = user["id"]
                    st.session_state["username"] = user["username"]
                    st.session_state["full_name"] = user["full_name"] or user["username"]
                    st.session_state["role"] = role_lower
                    st.session_state["center_id"] = user["center_id"] if "center_id" in user.keys() else None
                    st.session_state["license_expired"] = license_expired
                    st.success("Login Successful!")
                    st.rerun()
                elif user:
                    st.error("This account has been deactivated. Contact your clinic admin.")
                else:
                    st.error("Invalid Username or Password")

        # ---- REGISTER NEW CLINIC (new tenant / SaaS signup) ----
        with auth_tab2:
            st.subheader("Start Your Clinic's Free Trial")
            st.caption("Creates a brand-new, isolated workspace for your clinic. You become the Admin.")
            clinic_name = st.text_input("Clinic / Hospital Name *", key="rc_name")
            clinic_city = st.text_input("City *", key="rc_city")
            clinic_address = st.text_input("Address", key="rc_address")
            clinic_phone = st.text_input("Contact Phone", key="rc_phone")
            st.markdown("**Admin Account**")
            rc_user = st.text_input("Admin Username *", key="rc_user").strip()
            rc_full_name = st.text_input("Your Full Name *", key="rc_full_name")
            rc_pass = st.text_input("Password *", type="password", key="rc_pass")
            rc_conf = st.text_input("Confirm Password *", type="password", key="rc_conf")

            if st.button("Create My Clinic", use_container_width=True, key="rc_btn"):
                if not all([clinic_name, clinic_city, rc_user, rc_full_name, rc_pass]):
                    st.error("Please fill all required (*) fields.")
                elif rc_pass != rc_conf:
                    st.error("Passwords do not match!")
                else:
                    conn = db.get_db()
                    try:
                        code = db.next_center_code()
                        trial_expiry = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
                        conn.execute(
                            """INSERT INTO center (center_code, name, city, address, phone, plan, plan_expiry, is_active, created_at)
                               VALUES (?, ?, ?, ?, ?, 'Trial', ?, 1, ?)""",
                            (code, clinic_name, clinic_city, clinic_address, clinic_phone, trial_expiry, db.now()),
                        )
                        new_center_id = conn.execute(
                            "SELECT id FROM center WHERE center_code=?", (code,)
                        ).fetchone()["id"]

                        conn.execute(
                            """INSERT INTO user (username, password_hash, full_name, role, center_id, is_active, created_at)
                               VALUES (?, ?, ?, 'admin', ?, 1, ?)""",
                            (rc_user, db.hash_pass(rc_pass), rc_full_name, new_center_id, db.now()),
                        )
                        conn.commit()
                        st.success(
                            f"🎉 '{clinic_name}' registered successfully (Code: {code})! "
                            f"Please login with your new admin account."
                        )
                    except Exception as e:
                        conn.rollback()
                        if "UNIQUE" in str(e):
                            st.error("That username is already taken. Please choose another.")
                        else:
                            st.error(f"Could not create clinic: {e}")
                    finally:
                        conn.close()

        # ---- JOIN EXISTING CLINIC (staff signup under a tenant) ----
        with auth_tab3:
            st.subheader("Join Your Clinic's Workspace")
            st.caption("Ask your clinic admin for the Center Code, or pick your clinic below.")
            centers_map = db.get_centers_dropdown(active_only=True)
            if not centers_map:
                st.info("No clinics registered yet. Please register a new clinic first.")
            else:
                signup_center = st.selectbox(
                    "Select Your Clinic *", options=list(centers_map.keys()),
                    format_func=lambda x: centers_map[x], key="su_center"
                )
                signup_full_name = st.text_input("Full Name *", key="su_full_name")
                signup_user = st.text_input("Choose Username *", key="su_user").strip()
                signup_pass = st.text_input("Choose Password *", type="password", key="su_pass")
                signup_conf = st.text_input("Confirm Password *", type="password", key="su_conf")
                signup_role = st.selectbox(
                    "Your Role", ["receptionist", "doctor", "hr", "admin"], key="su_role"
                )

                if st.button("Sign Up", use_container_width=True, key="signup_btn"):
                    if not all([signup_full_name, signup_user, signup_pass]):
                        st.error("Please fill all required (*) fields.")
                    elif signup_pass != signup_conf:
                        st.error("Passwords do not match!")
                    else:
                        conn = db.get_db()
                        try:
                            conn.execute(
                                """INSERT INTO user (username, password_hash, full_name, role, center_id, is_active, created_at)
                                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                                (signup_user, db.hash_pass(signup_pass), signup_full_name,
                                 signup_role, signup_center, db.now()),
                            )
                            conn.commit()
                            st.success(f"Account for '{signup_user}' created! You can now login.")
                        except Exception as e:
                            conn.rollback()
                            st.error("That username is already taken. Please choose another." if "UNIQUE" in str(e) else str(e))
                        finally:
                            conn.close()

    st.stop()


# -----------------------------------------------------------------------------
# 3. SIDEBAR NAVIGATION
# -----------------------------------------------------------------------------
st.sidebar.title("🏥 SN Clinic")
center_label = db.get_center_name(st.session_state["center_id"]) if st.session_state["role"] != "superadmin" else "All Clinics"
st.sidebar.write(f"**{st.session_state['full_name']}**")
st.sidebar.caption(f"`{st.session_state['role']}` · {center_label}")

if st.session_state["role"] != "superadmin" and st.session_state["center_id"]:
    _conn_plan = db.get_db()
    _c = _conn_plan.execute("SELECT plan, plan_expiry FROM center WHERE id=?", (st.session_state["center_id"],)).fetchone()
    _conn_plan.close()
    if _c:
        _days_left = None
        if _c["plan_expiry"]:
            _days_left = (datetime.strptime(_c["plan_expiry"], "%Y-%m-%d").date() - date.today()).days
        badge_text = f"{_c['plan']} Plan"
        if _days_left is not None:
            badge_text += f" · {_days_left} day(s) left" if _days_left >= 0 else " · Expired"
        st.sidebar.markdown(f'<span class="plan-badge">{badge_text}</span>', unsafe_allow_html=True)

selected_city = "All Cities"
if st.session_state["role"] == "superadmin":
    all_cities = db.get_unique_cities()
    selected_city = st.sidebar.selectbox("🌆 Filter by City / Branch", options=all_cities)
    st.sidebar.markdown("---")
else:
    selected_city = db.get_user_city(st.session_state["center_id"])

menu = ROLE_MENU.get(st.session_state["role"], ["Dashboard"])
if st.session_state.get("license_expired"):
    menu = ["Billing & Upgrade"]
    st.sidebar.error("⏰ Your plan has expired. Renew below to restore full access.")

if "nav_choice" not in st.session_state or st.session_state["nav_choice"] not in menu:
    st.session_state["nav_choice"] = menu[0]

st.sidebar.markdown("##### Menu")
for idx, item in enumerate(menu):
    color = MENU_COLORS.get(item, "#0284c7")
    icon = MENU_ICONS.get(item, "•")
    is_active = st.session_state["nav_choice"] == item
    btn_key = f"navbtn_{idx}"
    with st.sidebar.container(key=btn_key):
        if st.button(f"{icon}  {item}", use_container_width=True, key=f"nav_{item}"):
            st.session_state["nav_choice"] = item
            st.rerun()
    ring = "0 0 0 3px rgba(0,0,0,0.35) inset" if is_active else "none"
    st.sidebar.markdown(
        f"""<style>
        .st-key-{btn_key} button {{
            background-color: {color} !important;
            color: white !important;
            border: none !important;
            font-weight: 600 !important;
            box-shadow: {ring} !important;
            text-align: left !important;
        }}
        .st-key-{btn_key} button:hover {{ filter: brightness(1.12); color: white !important; }}
        .st-key-{btn_key} button p {{ color: white !important; font-weight: 600 !important; }}
        </style>""",
        unsafe_allow_html=True,
    )

choice = st.session_state["nav_choice"]

st.sidebar.markdown("---")
with st.sidebar.container(key="navbtn_logout"):
    logout_clicked = st.button("🔴  Logout", use_container_width=True, key="logout_btn")
st.sidebar.markdown(
    """<style>
    .st-key-navbtn_logout button {
        background-color: #ef4444 !important;
        color: white !important;
        border: none !important;
        font-weight: 600 !important;
    }
    .st-key-navbtn_logout button:hover { filter: brightness(1.1); }
    .st-key-navbtn_logout button p { color: white !important; font-weight: 600 !important; }
    </style>""",
    unsafe_allow_html=True,
)
if logout_clicked:
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.rerun()

conn = db.get_db()
today_str = date.today().isoformat()

# scope: which center(s) the current user is allowed to see
my_center_id = st.session_state["center_id"]
is_superadmin = st.session_state["role"] == "superadmin"

# -----------------------------------------------------------------------------
# MODULE: DASHBOARD
# -----------------------------------------------------------------------------
if choice == "Dashboard":
    st.markdown(
        f"<h1>📊 Clinic Overview {f'({selected_city})' if is_superadmin and selected_city != 'All Cities' else ''}</h1>",
        unsafe_allow_html=True,
    )

    try:
        if is_superadmin:
            if selected_city == "All Cities":
                total_patients = conn.execute("SELECT COUNT(*) FROM patient").fetchone()[0]
                new_today = conn.execute("SELECT COUNT(*) FROM patient WHERE DATE(created_at)=?", (today_str,)).fetchone()[0]
                appts_today = conn.execute("SELECT COUNT(*) FROM appointment WHERE appt_date=?", (today_str,)).fetchone()[0]
                fees_today = conn.execute("SELECT SUM(total) FROM fee WHERE DATE(paid_on)=?", (today_str,)).fetchone()[0] or 0
                followups_due = conn.execute("SELECT COUNT(*) FROM consultation WHERE next_visit IS NOT NULL AND next_visit >= ?", (today_str,)).fetchone()[0]
                low_stock = conn.execute("SELECT COUNT(*) FROM medicine WHERE stock <= low_stock_alert").fetchone()[0]
                total_centers = conn.execute("SELECT COUNT(*) FROM center WHERE is_active=1").fetchone()[0]
            else:
                total_patients = conn.execute("SELECT COUNT(*) FROM patient p JOIN center c ON p.center_id=c.id WHERE c.city=?", (selected_city,)).fetchone()[0]
                new_today = conn.execute("SELECT COUNT(*) FROM patient p JOIN center c ON p.center_id=c.id WHERE DATE(p.created_at)=? AND c.city=?", (today_str, selected_city)).fetchone()[0]
                appts_today = conn.execute("SELECT COUNT(*) FROM appointment a JOIN patient p ON a.patient_id=p.id JOIN center c ON p.center_id=c.id WHERE a.appt_date=? AND c.city=?", (today_str, selected_city)).fetchone()[0]
                fees_today = conn.execute("SELECT SUM(f.total) FROM fee f JOIN patient p ON f.patient_id=p.id JOIN center c ON p.center_id=c.id WHERE DATE(f.paid_on)=? AND c.city=?", (today_str, selected_city)).fetchone()[0] or 0
                followups_due = conn.execute("SELECT COUNT(*) FROM consultation con JOIN patient p ON con.patient_id=p.id JOIN center c ON p.center_id=c.id WHERE con.next_visit IS NOT NULL AND con.next_visit >= ? AND c.city=?", (today_str, selected_city)).fetchone()[0]
                low_stock = conn.execute("SELECT COUNT(*) FROM medicine m JOIN center c ON m.center_id=c.id WHERE m.stock <= m.low_stock_alert AND c.city=?", (selected_city,)).fetchone()[0]
                total_centers = conn.execute("SELECT COUNT(*) FROM center WHERE city=? AND is_active=1", (selected_city,)).fetchone()[0]
        else:
            total_patients = conn.execute("SELECT COUNT(*) FROM patient WHERE center_id=?", (my_center_id,)).fetchone()[0]
            new_today = conn.execute("SELECT COUNT(*) FROM patient WHERE DATE(created_at)=? AND center_id=?", (today_str, my_center_id)).fetchone()[0]
            appts_today = conn.execute("SELECT COUNT(*) FROM appointment WHERE appt_date=? AND center_id=?", (today_str, my_center_id)).fetchone()[0]
            fees_today = conn.execute("SELECT SUM(total) FROM fee WHERE DATE(paid_on)=? AND center_id=?", (today_str, my_center_id)).fetchone()[0] or 0
            followups_due = conn.execute("SELECT COUNT(*) FROM consultation WHERE next_visit IS NOT NULL AND next_visit >= ? AND center_id=?", (today_str, my_center_id)).fetchone()[0]
            low_stock = conn.execute("SELECT COUNT(*) FROM medicine WHERE stock <= low_stock_alert AND center_id=?", (my_center_id,)).fetchone()[0]
            total_centers = 1
    except Exception:
        total_patients = new_today = appts_today = followups_due = low_stock = total_centers = 0
        fees_today = 0.0

    cols = st.columns(4) if is_superadmin else st.columns(3)
    colored_metric(cols[0], "Total Patients", total_patients, "#0284c7", f"+{new_today} Today", "🧑‍🤝‍🧑")
    colored_metric(cols[1], "Today's Appointments", appts_today, "#7c3aed", icon="📅")
    colored_metric(cols[2], "Today's Collection", f"₹{fees_today:,.2f}", "#059669", icon="💰")
    if is_superadmin:
        colored_metric(cols[3], "Active Clinics", total_centers, "#dc2626", icon="🏢")

    st.write("")
    c4, c5 = st.columns(2)
    colored_metric(c4, "Low Stock Alert", low_stock, "#d97706", icon="💊")
    colored_metric(c5, "Follow-ups Scheduled", followups_due, "#db2777", icon="🔁")

    st.markdown("---")
    st.markdown("<h3>📋 Today's Appointments</h3>", unsafe_allow_html=True)

    try:
        appt_query = """SELECT a.id, p.patient_code, p.name as patient_name, c.city, c.name as center_name,
                                a.doctor_name, a.appt_time, a.status
                       FROM appointment a
                       LEFT JOIN patient p ON a.patient_id = p.id
                       LEFT JOIN center c ON p.center_id = c.id
                       WHERE a.appt_date = ?"""
        params = [today_str]
        if is_superadmin:
            if selected_city != "All Cities":
                appt_query += " AND c.city = ?"
                params.append(selected_city)
        else:
            appt_query += " AND a.center_id = ?"
            params.append(my_center_id)
        appt_query += " ORDER BY a.id DESC"

        appts_df = pd.read_sql(appt_query, conn, params=params)
        if not appts_df.empty:
            st.dataframe(appts_df, use_container_width=True, hide_index=True)
        else:
            st.info("No appointments scheduled for today.")
    except Exception:
        st.info("No appointments found.")

# -----------------------------------------------------------------------------
# MODULE: PATIENTS
# -----------------------------------------------------------------------------
elif choice == "Patients":
    st.title("👨‍👩‍👧‍👦 Patient Management")

    t1, t2, t3 = st.tabs(["📋 Patients List", "➕ Register New Patient", "📄 Patient Detail & History"])

    with t1:
        q = st.text_input("🔍 Search Patient by Name, Mobile or Code", "")
        try:
            query = """SELECT p.id, p.patient_code, p.name, p.guardian_name, p.age, p.gender, p.mobile,
                              p.address, c.name as center_name, c.city
                       FROM patient p LEFT JOIN center c ON p.center_id=c.id WHERE 1=1"""
            params = []
            if is_superadmin:
                if selected_city != "All Cities":
                    query += " AND c.city = ?"
                    params.append(selected_city)
            else:
                query += " AND p.center_id = ?"
                params.append(my_center_id)

            if q:
                query += " AND (p.name LIKE ? OR p.mobile LIKE ? OR p.patient_code LIKE ?)"
                params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])

            query += " ORDER BY p.id DESC"
            df = pd.read_sql(query, conn, params=params)
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"{len(df)} patient(s) found")
            if not df.empty:
                st.download_button(
                    "⬇️ Download as CSV", df.to_csv(index=False).encode("utf-8"),
                    file_name=f"patients_{today_str}.csv", mime="text/csv",
                )
        except Exception as e:
            st.error(f"Error reading patient records: {e}")

    with t2:
        with st.form("add_patient_form", clear_on_submit=True):
            st.subheader("Register New Patient")
            colA, colB = st.columns(2)
            with colA:
                name = st.text_input("Patient Name *")
                guardian = st.text_input("Guardian / Father's Name")
                age = st.number_input("Age", min_value=0, max_value=130, value=0)
                gender = st.selectbox("Gender", ["Male", "Female", "Other"])
            with colB:
                mobile = st.text_input("Mobile Number")
                address = st.text_area("Address")
                if is_superadmin:
                    centers_map = db.get_centers_dropdown(active_only=True)
                    reg_center_id = st.selectbox(
                        "Register At Clinic *", options=list(centers_map.keys()),
                        format_func=lambda x: centers_map[x]
                    ) if centers_map else None
                else:
                    reg_center_id = my_center_id

            if st.form_submit_button("✅ Register Patient", use_container_width=True):
                if not name:
                    st.error("Patient Name is required.")
                elif not reg_center_id:
                    st.error("No clinic/center available to register this patient under.")
                else:
                    code = db.next_patient_code()
                    conn.execute(
                        """INSERT INTO patient (patient_code, name, guardian_name, age, gender, mobile,
                                                 address, center_id, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (code, name, guardian, int(age), gender, mobile, address, reg_center_id, db.now()),
                    )
                    conn.commit()
                    st.toast(f"✅ Patient '{name}' registered with code {code}!", icon="✅")
                    st.rerun()

    with t3:
        patient_map = db.get_patients_dropdown(center_id=None if is_superadmin else my_center_id)
        if not patient_map:
            st.info("No patients registered yet.")
        else:
            selected_pid = st.selectbox(
                "Select Patient", options=list(patient_map.keys()),
                format_func=lambda x: patient_map[x], key="pt_hist_sel"
            )
            p = conn.execute("SELECT * FROM patient WHERE id=?", (selected_pid,)).fetchone()

            if p:
                st.write(
                    f"**Code:** {p['patient_code']} | **Guardian:** {p['guardian_name'] or '-'} | "
                    f"**Age/Gender:** {p['age'] or '-'} / {p['gender']} | **Mobile:** {p['mobile']} | "
                    f"**Address:** {p['address'] or '-'}"
                )

                pt1, pt2, pt3 = st.tabs(["🩺 Consultation History", "💳 Fee History", "➕ Add Consultation"])
                with pt1:
                    c_df = pd.read_sql(
                        "SELECT visit_date, doctor_name, symptoms, diagnosis, prescription, next_visit "
                        "FROM consultation WHERE patient_id=? ORDER BY id DESC",
                        conn, params=[selected_pid],
                    )
                    st.dataframe(c_df, use_container_width=True, hide_index=True)
                with pt2:
                    f_df = pd.read_sql(
                        "SELECT paid_on, consultation_fee, medicine_fee, other_charges, discount, total, payment_mode "
                        "FROM fee WHERE patient_id=? ORDER BY id DESC",
                        conn, params=[selected_pid],
                    )
                    st.dataframe(f_df, use_container_width=True, hide_index=True)
                with pt3:
                    with st.form("add_c_form", clear_on_submit=True):
                        doc_name = st.text_input("Doctor Name")
                        sym = st.text_area("Symptoms")
                        diag = st.text_area("Diagnosis")
                        pres = st.text_area("Prescription")
                        next_v = st.date_input("Next Visit Date", value=None)
                        if st.form_submit_button("Save Consultation"):
                            v_date = db.now()
                            nv_str = str(next_v) if next_v else None
                            conn.execute(
                                """INSERT INTO consultation (patient_id, visit_date, symptoms, diagnosis,
                                                              prescription, next_visit, doctor_name, center_id)
                                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                (selected_pid, v_date, sym, diag, pres, nv_str, doc_name, p["center_id"]),
                            )
                            conn.commit()
                            st.success("Consultation saved successfully!")
                            st.rerun()

# -----------------------------------------------------------------------------
# MODULE: APPOINTMENTS
# -----------------------------------------------------------------------------
elif choice == "Appointments":
    st.title("📅 Appointments")

    t1, t2 = st.tabs(["📋 All Appointments", "➕ Book Appointment"])

    with t1:
        colf1, colf2 = st.columns(2)
        with colf1:
            filter_date = st.date_input("Filter by Date", value=date.today())
        with colf2:
            status_filter = st.selectbox("Status", ["All", "Booked", "Completed", "Cancelled", "No-Show"])

        query = """SELECT a.id, p.patient_code, p.name as patient_name, a.doctor_name, a.appt_date,
                          a.appt_time, a.reason, a.status
                   FROM appointment a LEFT JOIN patient p ON a.patient_id=p.id WHERE a.appt_date=?"""
        params = [str(filter_date)]
        if not is_superadmin:
            query += " AND a.center_id=?"
            params.append(my_center_id)
        elif selected_city != "All Cities":
            query += " AND a.center_id IN (SELECT id FROM center WHERE city=?)"
            params.append(selected_city)
        if status_filter != "All":
            query += " AND a.status=?"
            params.append(status_filter)
        query += " ORDER BY a.appt_time"

        df = pd.read_sql(query, conn, params=params)
        st.dataframe(df, use_container_width=True, hide_index=True)

        if not df.empty:
            st.markdown("##### Update Appointment Status")
            appt_id = st.selectbox("Select Appointment ID", df["id"].tolist())
            new_status = st.selectbox("New Status", ["Booked", "Completed", "Cancelled", "No-Show"])
            if st.button("Update Status"):
                conn.execute("UPDATE appointment SET status=? WHERE id=?", (new_status, appt_id))
                conn.commit()
                st.success("Appointment status updated.")
                st.rerun()

    with t2:
        patient_map = db.get_patients_dropdown(center_id=None if is_superadmin else my_center_id)
        if not patient_map:
            st.info("Please register a patient first.")
        else:
            with st.form("book_appt_form", clear_on_submit=True):
                pid = st.selectbox("Patient *", options=list(patient_map.keys()), format_func=lambda x: patient_map[x])
                doctor = st.text_input("Doctor Name")
                appt_date_in = st.date_input("Appointment Date", value=date.today())
                appt_time_in = st.time_input("Appointment Time")
                reason = st.text_area("Reason for Visit")
                if st.form_submit_button("📌 Book Appointment", use_container_width=True):
                    center_for_appt = conn.execute("SELECT center_id FROM patient WHERE id=?", (pid,)).fetchone()["center_id"]
                    conn.execute(
                        """INSERT INTO appointment (patient_id, doctor_name, appt_date, appt_time, reason,
                                                     status, center_id, created_at)
                           VALUES (?, ?, ?, ?, ?, 'Booked', ?, ?)""",
                        (pid, doctor, str(appt_date_in), str(appt_time_in), reason, center_for_appt, db.now()),
                    )
                    conn.commit()
                    st.success("Appointment booked successfully!")

# -----------------------------------------------------------------------------
# MODULE: FOLLOW-UPS
# -----------------------------------------------------------------------------
elif choice == "Follow-ups":
    st.title("🔁 Follow-ups Due")

    query = """SELECT p.patient_code, p.name, p.mobile, con.next_visit, con.doctor_name, con.diagnosis
               FROM consultation con JOIN patient p ON con.patient_id=p.id
               WHERE con.next_visit IS NOT NULL AND con.next_visit >= ?"""
    params = [today_str]
    if not is_superadmin:
        query += " AND con.center_id=?"
        params.append(my_center_id)
    elif selected_city != "All Cities":
        query += " AND con.center_id IN (SELECT id FROM center WHERE city=?)"
        params.append(selected_city)
    query += " ORDER BY con.next_visit ASC"

    df = pd.read_sql(query, conn, params=params)
    if df.empty:
        st.info("No upcoming follow-ups scheduled.")
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.caption(f"{len(df)} follow-up(s) due.")

# -----------------------------------------------------------------------------
# MODULE: FEES & BILLING
# -----------------------------------------------------------------------------
elif choice == "Fees & Billing":
    st.title("💳 Fees & Billing")

    t1, t2 = st.tabs(["🧾 Create Bill", "📜 Billing History"])

    with t1:
        patient_map = db.get_patients_dropdown(center_id=None if is_superadmin else my_center_id)
        if not patient_map:
            st.info("Please register a patient first.")
        else:
            if "bill_form_nonce" not in st.session_state:
                st.session_state["bill_form_nonce"] = 0
            nonce = st.session_state["bill_form_nonce"]

            pid = st.selectbox("Patient *", options=list(patient_map.keys()), format_func=lambda x: patient_map[x], key="bill_pid")
            colA, colB = st.columns(2)
            with colA:
                consult_fee = st.number_input("Consultation Fee (₹)", min_value=0.0, value=0.0, step=50.0, key=f"bill_consult_fee_{nonce}")
                medicine_fee = st.number_input("Medicine Fee (₹)", min_value=0.0, value=0.0, step=50.0, key=f"bill_medicine_fee_{nonce}")
            with colB:
                other_charges = st.number_input("Other Charges (₹)", min_value=0.0, value=0.0, step=50.0, key=f"bill_other_charges_{nonce}")
                discount = st.number_input("Discount (₹)", min_value=0.0, value=0.0, step=10.0, key=f"bill_discount_{nonce}")
            payment_mode = st.selectbox("Payment Mode", ["Cash", "UPI", "Card", "Insurance", "Pending"], key="bill_payment_mode")

            total = consult_fee + medicine_fee + other_charges - discount
            st.metric("Total Payable", f"₹{total:,.2f}")

            if st.button("💾 Save Bill", use_container_width=True, key="save_bill_btn"):
                center_for_fee = conn.execute("SELECT center_id FROM patient WHERE id=?", (pid,)).fetchone()["center_id"]
                conn.execute(
                    """INSERT INTO fee (patient_id, consultation_fee, medicine_fee, other_charges, discount,
                                        total, payment_mode, paid_on, center_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (pid, consult_fee, medicine_fee, other_charges, discount, total, payment_mode,
                     db.now(), center_for_fee),
                )
                conn.commit()
                new_bill_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                st.toast(f"✅ Bill saved! Total: ₹{total:,.2f}", icon="✅")
                st.session_state["_last_bill_id"] = new_bill_id
                # Bump the nonce so the fee widgets get fresh keys (and default to 0) on rerun
                st.session_state["bill_form_nonce"] += 1
                st.rerun()

            if st.session_state.get("_last_bill_id"):
                bill_row = conn.execute("SELECT * FROM fee WHERE id=?", (st.session_state["_last_bill_id"],)).fetchone()
                if bill_row:
                    patient_row = conn.execute("SELECT * FROM patient WHERE id=?", (bill_row["patient_id"],)).fetchone()
                    clinic_row = conn.execute("SELECT * FROM center WHERE id=?", (bill_row["center_id"],)).fetchone()
                    pdf_bytes = inv.build_invoice_pdf(dict(clinic_row), dict(patient_row), dict(bill_row))
                    st.download_button(
                        "🧾 Download Invoice PDF", pdf_bytes,
                        file_name=f"invoice_INV-{bill_row['id']:06d}.pdf", mime="application/pdf",
                        key="dl_last_bill",
                    )

    with t2:
        query = """SELECT f.id, p.patient_code, p.name, f.consultation_fee, f.medicine_fee, f.other_charges,
                          f.discount, f.total, f.payment_mode, f.paid_on
                   FROM fee f LEFT JOIN patient p ON f.patient_id=p.id WHERE 1=1"""
        params = []
        if not is_superadmin:
            query += " AND f.center_id=?"
            params.append(my_center_id)
        elif selected_city != "All Cities":
            query += " AND f.center_id IN (SELECT id FROM center WHERE city=?)"
            params.append(selected_city)
        query += " ORDER BY f.id DESC"

        df = pd.read_sql(query, conn, params=params)
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            st.metric("Total Collected (shown rows)", f"₹{df['total'].sum():,.2f}")
            st.download_button(
                "⬇️ Download Billing History as CSV", df.to_csv(index=False).encode("utf-8"),
                file_name=f"billing_{today_str}.csv", mime="text/csv",
            )

            st.markdown("##### 🧾 Reprint an Invoice")
            reprint_id = st.selectbox(
                "Select Bill", df["id"].tolist(),
                format_func=lambda x: f"INV-{x:06d} — {df[df['id']==x]['name'].values[0]}",
                key="reprint_bill_sel",
            )
            if st.button("Generate Invoice PDF", key="reprint_btn"):
                bill_row = conn.execute("SELECT * FROM fee WHERE id=?", (reprint_id,)).fetchone()
                patient_row = conn.execute("SELECT * FROM patient WHERE id=?", (bill_row["patient_id"],)).fetchone()
                clinic_row = conn.execute("SELECT * FROM center WHERE id=?", (bill_row["center_id"],)).fetchone()
                pdf_bytes = inv.build_invoice_pdf(dict(clinic_row), dict(patient_row), dict(bill_row))
                st.download_button(
                    "🧾 Download Invoice PDF", pdf_bytes,
                    file_name=f"invoice_INV-{reprint_id:06d}.pdf", mime="application/pdf",
                    key="dl_reprint_bill",
                )

# -----------------------------------------------------------------------------
# MODULE: MEDICINES INVENTORY
# -----------------------------------------------------------------------------
elif choice == "Medicines Inventory":
    st.title("💊 Medicines Inventory")

    t1, t2 = st.tabs(["📦 Stock List", "➕ Add / Restock Medicine"])

    with t1:
        query = "SELECT id, name, batch_no, expiry_date, stock, low_stock_alert, unit_price FROM medicine WHERE 1=1"
        params = []
        if not is_superadmin:
            query += " AND center_id=?"
            params.append(my_center_id)
        elif selected_city != "All Cities":
            query += " AND center_id IN (SELECT id FROM center WHERE city=?)"
            params.append(selected_city)
        query += " ORDER BY name"

        df = pd.read_sql(query, conn, params=params)
        if not df.empty:
            def flag_low(row):
                return ["background-color: #fee2e2" if row["stock"] <= row["low_stock_alert"] else "" for _ in row]
            st.dataframe(df.style.apply(flag_low, axis=1), use_container_width=True, hide_index=True)
            low = df[df["stock"] <= df["low_stock_alert"]]
            if not low.empty:
                st.warning(f"⚠️ {len(low)} medicine(s) at or below reorder level.")
        else:
            st.info("No medicines in inventory yet.")

    with t2:
        with st.form("med_form", clear_on_submit=True):
            m_name = st.text_input("Medicine Name *")
            colA, colB, colC = st.columns(3)
            with colA:
                batch = st.text_input("Batch No.")
            with colB:
                expiry = st.date_input("Expiry Date", value=None)
            with colC:
                unit_price = st.number_input("Unit Price (₹)", min_value=0.0, value=0.0, step=1.0)
            colD, colE = st.columns(2)
            with colD:
                stock_qty = st.number_input("Stock Quantity", min_value=0, value=0, step=1)
            with colE:
                low_alert = st.number_input("Low Stock Alert Threshold", min_value=0, value=10, step=1)

            if st.form_submit_button("💾 Save Medicine", use_container_width=True):
                if not m_name:
                    st.error("Medicine name is required.")
                else:
                    target_center = my_center_id if not is_superadmin else (
                        list(db.get_centers_dropdown().keys())[0] if db.get_centers_dropdown() else None
                    )
                    conn.execute(
                        """INSERT INTO medicine (name, batch_no, expiry_date, stock, low_stock_alert, unit_price, center_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (m_name, batch, str(expiry) if expiry else None, int(stock_qty), int(low_alert),
                         unit_price, target_center),
                    )
                    conn.commit()
                    st.success(f"'{m_name}' added to inventory.")

# -----------------------------------------------------------------------------
# MODULE: STAFF DIRECTORY
# -----------------------------------------------------------------------------
elif choice == "Staff Directory":
    st.title("🧑‍⚕️ Staff Directory")

    t1, t2, t3 = st.tabs(["📋 Staff List", "➕ Add Staff Member", "✏️ Edit Staff Member"])

    with t1:
        query = """SELECT s.employee_code, s.name, s.designation, s.mobile, s.city, s.joining_date,
                          s.salary, s.status, c.name as center_name
                   FROM staff s LEFT JOIN center c ON s.center_id=c.id WHERE 1=1"""
        params = []
        if not is_superadmin:
            query += " AND s.center_id=?"
            params.append(my_center_id)
        elif selected_city != "All Cities":
            query += " AND c.city=?"
            params.append(selected_city)
        query += " ORDER BY s.name"

        df = pd.read_sql(query, conn, params=params)
        st.dataframe(df, use_container_width=True, hide_index=True)

    with t2:
        with st.form("staff_form", clear_on_submit=True):
            s_name = st.text_input("Full Name *")
            colA, colB = st.columns(2)
            with colA:
                designation = st.text_input("Designation")
                mobile = st.text_input("Mobile Number")
                joining = st.date_input("Joining Date", value=date.today())
            with colB:
                city = st.text_input("City")
                address = st.text_area("Address")
                salary = st.number_input("Monthly Salary (₹)", min_value=0.0, value=0.0, step=500.0)

            if is_superadmin:
                centers_map = db.get_centers_dropdown(active_only=True)
                staff_center = st.selectbox(
                    "Assign to Clinic *", options=list(centers_map.keys()), format_func=lambda x: centers_map[x]
                ) if centers_map else None
            else:
                staff_center = my_center_id

            if st.form_submit_button("✅ Add Staff Member", use_container_width=True):
                if not s_name:
                    st.error("Name is required.")
                elif not staff_center:
                    st.error("No clinic available to assign this staff member to.")
                else:
                    emp_code = db.next_employee_code()
                    conn.execute(
                        """INSERT INTO staff (employee_code, name, designation, mobile, city, address,
                                               joining_date, salary, status, center_id, created_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, ?)""",
                        (emp_code, s_name, designation, mobile, city, address, str(joining), salary,
                         staff_center, db.now()),
                    )
                    conn.commit()
                    st.success(f"Staff member '{s_name}' added with code {emp_code}.")

    with t3:
        staff_query = "SELECT id, employee_code, name FROM staff WHERE 1=1"
        staff_params = []
        if not is_superadmin:
            staff_query += " AND center_id=?"
            staff_params.append(my_center_id)
        staff_query += " ORDER BY name"
        staff_options = conn.execute(staff_query, staff_params).fetchall()

        if not staff_options:
            st.info("No staff members to edit yet.")
        else:
            staff_map = {r["id"]: f"{r['name']} ({r['employee_code']})" for r in staff_options}
            edit_id = st.selectbox(
                "Select Staff Member to Edit", options=list(staff_map.keys()),
                format_func=lambda x: staff_map[x], key="edit_staff_sel"
            )
            s_row = conn.execute("SELECT * FROM staff WHERE id=?", (edit_id,)).fetchone()

            if s_row:
                with st.form("edit_staff_form"):
                    e_name = st.text_input("Full Name *", value=s_row["name"])
                    colA, colB = st.columns(2)
                    with colA:
                        e_designation = st.text_input("Designation", value=s_row["designation"] or "")
                        e_mobile = st.text_input("Mobile Number", value=s_row["mobile"] or "")
                        e_joining = st.date_input(
                            "Joining Date",
                            value=datetime.strptime(s_row["joining_date"], "%Y-%m-%d").date()
                            if s_row["joining_date"] else date.today(),
                        )
                    with colB:
                        e_city = st.text_input("City", value=s_row["city"] or "")
                        e_address = st.text_area("Address", value=s_row["address"] or "")
                        e_salary = st.number_input(
                            "Monthly Salary (₹)", min_value=0.0,
                            value=float(s_row["salary"] or 0), step=500.0
                        )
                    e_status = st.selectbox(
                        "Status", ["Active", "Inactive"],
                        index=0 if s_row["status"] == "Active" else 1,
                    )

                    colbtn1, colbtn2 = st.columns(2)
                    save_clicked = colbtn1.form_submit_button("💾 Save Changes", use_container_width=True)
                    delete_clicked = colbtn2.form_submit_button("🗑️ Delete Staff Member", use_container_width=True)

                    if save_clicked:
                        if not e_name:
                            st.error("Name is required.")
                        else:
                            conn.execute(
                                """UPDATE staff SET name=?, designation=?, mobile=?, city=?, address=?,
                                                     joining_date=?, salary=?, status=? WHERE id=?""",
                                (e_name, e_designation, e_mobile, e_city, e_address,
                                 str(e_joining), e_salary, e_status, edit_id),
                            )
                            conn.commit()
                            st.success(f"'{e_name}' updated successfully.")
                            st.rerun()

                    if delete_clicked:
                        conn.execute("DELETE FROM staff WHERE id=?", (edit_id,))
                        conn.commit()
                        st.success("Staff member deleted.")
                        st.rerun()

# -----------------------------------------------------------------------------
# MODULE: DAILY ATTENDANCE
# -----------------------------------------------------------------------------
elif choice == "Daily Attendance":
    st.title("🗓️ Daily Attendance")

    att_date = st.date_input("Attendance Date", value=date.today())

    staff_query = "SELECT id, employee_code, name FROM staff WHERE status='Active'"
    staff_params = []
    if not is_superadmin:
        staff_query += " AND center_id=?"
        staff_params.append(my_center_id)
    elif selected_city != "All Cities":
        staff_query += " AND center_id IN (SELECT id FROM center WHERE city=?)"
        staff_params.append(selected_city)
    staff_query += " ORDER BY name"

    staff_df = pd.read_sql(staff_query, conn, params=staff_params)

    if staff_df.empty:
        st.info("No active staff found.")
    else:
        existing = pd.read_sql(
            "SELECT staff_id, status FROM attendance WHERE att_date=?", conn, params=[str(att_date)]
        )
        existing_map = dict(zip(existing["staff_id"], existing["status"])) if not existing.empty else {}

        with st.form("attendance_form"):
            st.caption(f"Marking attendance for {att_date}")
            statuses = {}
            for _, row in staff_df.iterrows():
                default = existing_map.get(row["id"], "Present")
                statuses[row["id"]] = st.selectbox(
                    f"{row['name']} ({row['employee_code']})",
                    ["Present", "Absent", "Half Day", "Leave"],
                    index=["Present", "Absent", "Half Day", "Leave"].index(default) if default in ["Present", "Absent", "Half Day", "Leave"] else 0,
                    key=f"att_{row['id']}",
                )
            if st.form_submit_button("💾 Save Attendance", use_container_width=True):
                for staff_id, status_val in statuses.items():
                    already = conn.execute(
                        "SELECT id FROM attendance WHERE staff_id=? AND att_date=?", (staff_id, str(att_date))
                    ).fetchone()
                    if already:
                        conn.execute("UPDATE attendance SET status=? WHERE id=?", (status_val, already["id"]))
                    else:
                        conn.execute(
                            "INSERT INTO attendance (staff_id, att_date, status) VALUES (?, ?, ?)",
                            (staff_id, str(att_date), status_val),
                        )
                conn.commit()
                st.success("Attendance saved successfully!")
                st.rerun()

    st.markdown("---")
    st.markdown("##### 📊 Attendance History")
    hist_query = """SELECT s.employee_code, s.name, a.att_date, a.status
                     FROM attendance a JOIN staff s ON a.staff_id=s.id WHERE 1=1"""
    hist_params = []
    if not is_superadmin:
        hist_query += " AND s.center_id=?"
        hist_params.append(my_center_id)
    hist_query += " ORDER BY a.att_date DESC LIMIT 200"
    hist_df = pd.read_sql(hist_query, conn, params=hist_params)
    st.dataframe(hist_df, use_container_width=True, hide_index=True)

# -----------------------------------------------------------------------------
# MODULE: CENTER MANAGEMENT (SaaS tenant admin - superadmin only)
# -----------------------------------------------------------------------------
elif choice == "Center Management":
    st.title("🏢 Center / Clinic Management")

    if not is_superadmin:
        st.error("You do not have permission to view this page.")
    else:
        t1, t2, t3 = st.tabs(["📋 All Clinics", "➕ Add New Clinic", "🔑 License Keys"])

        with t1:
            df = pd.read_sql(
                "SELECT id, center_code, name, city, phone, plan, plan_expiry, is_active, created_at FROM center ORDER BY id DESC",
                conn,
            )
            st.dataframe(df, use_container_width=True, hide_index=True)

            if not df.empty:
                st.markdown("##### Update Clinic Plan / Status")
                cid = st.selectbox("Select Clinic", df["id"].tolist(),
                                    format_func=lambda x: df[df["id"] == x]["name"].values[0])
                new_plan = st.selectbox("Plan", ["Trial", "Basic", "Pro", "Enterprise"])
                new_expiry = st.date_input("Plan Expiry", value=None)
                active_toggle = st.checkbox("Active", value=True)
                if st.button("Update Clinic"):
                    conn.execute(
                        "UPDATE center SET plan=?, plan_expiry=?, is_active=? WHERE id=?",
                        (new_plan, str(new_expiry) if new_expiry else None, int(active_toggle), cid),
                    )
                    conn.commit()
                    st.success("Clinic updated.")
                    st.rerun()

        with t2:
            with st.form("center_form", clear_on_submit=True):
                c_name = st.text_input("Clinic Name *")
                c_city = st.text_input("City *")
                c_address = st.text_input("Address")
                c_phone = st.text_input("Phone")
                c_plan = st.selectbox("Starting Plan", ["Trial", "Basic", "Pro", "Enterprise"])
                if st.form_submit_button("✅ Add Clinic", use_container_width=True):
                    if not c_name or not c_city:
                        st.error("Name and City are required.")
                    else:
                        code = db.next_center_code()
                        conn.execute(
                            """INSERT INTO center (center_code, name, city, address, phone, plan, is_active, created_at)
                               VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                            (code, c_name, c_city, c_address, c_phone, c_plan, db.now()),
                        )
                        conn.commit()
                        st.success(f"Clinic '{c_name}' added with code {code}.")

        with t3:
            st.caption("These are the 1-year activation codes clinics enter under "
                       "Billing & Upgrade → Activate License Key.")
            key_rows = lic.list_keys()
            key_df = pd.DataFrame(key_rows)
            if not key_df.empty:
                unused_count = (key_df["status"] == "Unused").sum()
                used_count = (key_df["status"] == "Used").sum()
                colk1, colk2 = st.columns(2)
                colored_metric(colk1, "Unused Keys", unused_count, "#059669", icon="🔑")
                colored_metric(colk2, "Activated Keys", used_count, "#7c3aed", icon="✅")
                st.write("")
                st.download_button(
                    "⬇️ Download All Keys as CSV", key_df.to_csv(index=False).encode("utf-8"),
                    file_name="license_keys.csv", mime="text/csv",
                )
            else:
                st.info("No license keys found.")

            st.markdown("---")
            st.subheader("Generate More Keys")
            gen_count = st.number_input("How many new keys?", min_value=1, max_value=100, value=10)
            if st.button("🔑 Generate Keys", use_container_width=True):
                new_keys = lic.create_new_keys(count=int(gen_count))
                st.success(f"Generated {len(new_keys)} new license key(s).")
                st.code("\n".join(new_keys))

# -----------------------------------------------------------------------------
# MODULE: REPORTS & ANALYTICS
# -----------------------------------------------------------------------------
elif choice == "Reports & Analytics":
    st.title("📈 Reports & Analytics")

    colf1, colf2, colf3 = st.columns([2, 2, 1.3])
    with colf1:
        start_d = st.date_input("From Date", value=date.today().replace(day=1))
    with colf2:
        end_d = st.date_input("To Date", value=date.today())
    with colf3:
        group_by = st.selectbox("Group By", ["Day", "Month"])
    date_fmt = "%Y-%m-%d" if group_by == "Day" else "%Y-%m"
    sql_date_fmt = "%Y-%m-%d" if group_by == "Day" else "%Y-%m"

    scope_sql, scope_params = "", []
    if not is_superadmin:
        scope_sql = " AND center_id=?"
        scope_params = [my_center_id]
    elif selected_city != "All Cities":
        scope_sql = " AND center_id IN (SELECT id FROM center WHERE city=?)"
        scope_params = [selected_city]

    rep_tabs = st.tabs([
        "💰 Fees Collection", "🧑‍🤝‍🧑 Patients", "📅 Appointments",
        "🗓️ Attendance", "💵 Salary", "🧾 Expenses",
    ])

    # ---- Fees Collection ----
    with rep_tabs[0]:
        st.markdown(f"##### 💰 Fees Collection ({group_by}-wise)")
        rev_df = pd.read_sql(
            f"SELECT STRFTIME('{sql_date_fmt}', paid_on) as period, SUM(total) as revenue, COUNT(*) as bills "
            f"FROM fee WHERE DATE(paid_on) BETWEEN ? AND ?{scope_sql} GROUP BY period ORDER BY period",
            conn, params=[str(start_d), str(end_d)] + scope_params,
        )
        if not rev_df.empty:
            st.bar_chart(rev_df.set_index("period")["revenue"])
            colr1, colr2 = st.columns(2)
            colored_metric(colr1, "Total Collected", f"₹{rev_df['revenue'].sum():,.2f}", "#059669", icon="💰")
            colored_metric(colr2, "Total Bills", int(rev_df["bills"].sum()), "#0284c7", icon="🧾")
            st.write("")
            st.dataframe(rev_df, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Download as CSV", rev_df.to_csv(index=False).encode("utf-8"),
                file_name=f"fees_collection_{start_d}_to_{end_d}.csv", mime="text/csv",
            )
        else:
            st.info("No billing data for this period.")

    # ---- Patients ----
    with rep_tabs[1]:
        st.markdown(f"##### 🧑‍🤝‍🧑 New Patient Registrations ({group_by}-wise)")
        reg_df = pd.read_sql(
            f"SELECT STRFTIME('{sql_date_fmt}', created_at) as period, COUNT(*) as new_patients "
            f"FROM patient WHERE DATE(created_at) BETWEEN ? AND ?{scope_sql} GROUP BY period ORDER BY period",
            conn, params=[str(start_d), str(end_d)] + scope_params,
        )
        if not reg_df.empty:
            st.line_chart(reg_df.set_index("period")["new_patients"])
            st.metric("Total New Patients (Period)", int(reg_df["new_patients"].sum()))
        else:
            st.info("No new registrations for this period.")

        st.markdown("---")
        st.markdown("##### 📋 Patient Details List")
        pat_query = """SELECT p.patient_code, p.name, p.age, p.gender, p.mobile, DATE(p.created_at) as registered_on,
                              c.name as center_name
                       FROM patient p LEFT JOIN center c ON p.center_id=c.id
                       WHERE DATE(p.created_at) BETWEEN ? AND ?"""
        pat_params = [str(start_d), str(end_d)]
        if not is_superadmin:
            pat_query += " AND p.center_id=?"
            pat_params.append(my_center_id)
        elif selected_city != "All Cities":
            pat_query += " AND c.city=?"
            pat_params.append(selected_city)
        pat_query += " ORDER BY p.created_at DESC"
        pat_df = pd.read_sql(pat_query, conn, params=pat_params)
        st.dataframe(pat_df, use_container_width=True, hide_index=True)
        if not pat_df.empty:
            st.download_button(
                "⬇️ Download Patient List as CSV", pat_df.to_csv(index=False).encode("utf-8"),
                file_name=f"patients_{start_d}_to_{end_d}.csv", mime="text/csv",
            )

    # ---- Appointments ----
    with rep_tabs[2]:
        st.markdown("##### 📅 Appointment Status Breakdown")
        stat_df = pd.read_sql(
            f"SELECT status, COUNT(*) as count FROM appointment WHERE appt_date BETWEEN ? AND ?{scope_sql} GROUP BY status",
            conn, params=[str(start_d), str(end_d)] + scope_params,
        )
        if not stat_df.empty:
            st.bar_chart(stat_df.set_index("status")["count"])
            st.dataframe(stat_df, use_container_width=True, hide_index=True)
        else:
            st.info("No appointment data for this period.")

    # ---- Attendance ----
    with rep_tabs[3]:
        st.markdown(f"##### 🗓️ Attendance Report ({group_by}-wise)")
        att_query = f"""SELECT STRFTIME('{sql_date_fmt}', a.att_date) as period, s.name as staff_name,
                               a.status, COUNT(*) as days
                        FROM attendance a JOIN staff s ON a.staff_id=s.id
                        WHERE a.att_date BETWEEN ? AND ?"""
        att_params = [str(start_d), str(end_d)]
        if not is_superadmin:
            att_query += " AND s.center_id=?"
            att_params.append(my_center_id)
        att_query += " GROUP BY period, s.name, a.status ORDER BY period, s.name"
        att_df = pd.read_sql(att_query, conn, params=att_params)

        if not att_df.empty:
            pivot = att_df.pivot_table(
                index=["period", "staff_name"], columns="status", values="days", fill_value=0
            ).reset_index()
            st.dataframe(pivot, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Download Attendance Report as CSV", pivot.to_csv(index=False).encode("utf-8"),
                file_name=f"attendance_{start_d}_to_{end_d}.csv", mime="text/csv",
            )
        else:
            st.info("No attendance data for this period.")

    # ---- Salary ----
    with rep_tabs[4]:
        st.markdown("##### 💵 Salary Details")
        st.caption("Shows monthly salary per staff member, along with attendance in the selected period "
                   "for reference when calculating payouts.")
        sal_query = "SELECT id, employee_code, name, designation, salary, status FROM staff WHERE 1=1"
        sal_params = []
        if not is_superadmin:
            sal_query += " AND center_id=?"
            sal_params.append(my_center_id)
        sal_query += " ORDER BY name"
        staff_df = pd.read_sql(sal_query, conn, params=sal_params)

        if staff_df.empty:
            st.info("No staff members found.")
        else:
            att_summary = pd.read_sql(
                """SELECT staff_id,
                          SUM(CASE WHEN status='Present' THEN 1 ELSE 0 END) as present_days,
                          SUM(CASE WHEN status='Absent' THEN 1 ELSE 0 END) as absent_days,
                          SUM(CASE WHEN status='Half Day' THEN 1 ELSE 0 END) as half_days,
                          SUM(CASE WHEN status='Leave' THEN 1 ELSE 0 END) as leave_days
                   FROM attendance WHERE att_date BETWEEN ? AND ? GROUP BY staff_id""",
                conn, params=[str(start_d), str(end_d)],
            )
            merged = staff_df.merge(att_summary, left_on="id", right_on="staff_id", how="left").fillna(0)
            merged["payable_estimate"] = merged["salary"]  # full monthly salary shown; adjust manually if needed
            display_cols = ["employee_code", "name", "designation", "salary", "present_days",
                             "absent_days", "half_days", "leave_days", "status"]
            st.dataframe(merged[display_cols], use_container_width=True, hide_index=True)
            st.metric("Total Monthly Salary Payroll", f"₹{staff_df['salary'].sum():,.2f}")
            st.download_button(
                "⬇️ Download Salary Report as CSV", merged[display_cols].to_csv(index=False).encode("utf-8"),
                file_name=f"salary_{start_d}_to_{end_d}.csv", mime="text/csv",
            )

    # ---- Expenses ----
    with rep_tabs[5]:
        st.markdown("##### 🧾 Expenses")
        with st.expander("➕ Add New Expense"):
            with st.form("expense_form", clear_on_submit=True):
                exp_category = st.selectbox(
                    "Category", ["Rent", "Electricity", "Salaries", "Medicine Purchase",
                                 "Equipment", "Maintenance", "Marketing", "Other"]
                )
                exp_desc = st.text_input("Description")
                exp_amount = st.number_input("Amount (₹)", min_value=0.0, value=0.0, step=100.0)
                exp_date = st.date_input("Expense Date", value=date.today())
                if st.form_submit_button("💾 Save Expense", use_container_width=True):
                    exp_center = my_center_id if not is_superadmin else (
                        list(db.get_centers_dropdown().keys())[0] if db.get_centers_dropdown() else None
                    )
                    conn.execute(
                        """INSERT INTO expense (category, description, amount, expense_date, center_id, created_at)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (exp_category, exp_desc, exp_amount, str(exp_date), exp_center, db.now()),
                    )
                    conn.commit()
                    st.success("Expense recorded.")
                    st.rerun()

        exp_query = "SELECT category, description, amount, expense_date FROM expense WHERE expense_date BETWEEN ? AND ?"
        exp_params = [str(start_d), str(end_d)]
        if not is_superadmin:
            exp_query += " AND center_id=?"
            exp_params.append(my_center_id)
        elif selected_city != "All Cities":
            exp_query += " AND center_id IN (SELECT id FROM center WHERE city=?)"
            exp_params.append(selected_city)
        exp_query += " ORDER BY expense_date DESC"
        exp_df = pd.read_sql(exp_query, conn, params=exp_params)

        if not exp_df.empty:
            cat_summary = exp_df.groupby("category")["amount"].sum().reset_index().sort_values("amount", ascending=False)
            st.bar_chart(cat_summary.set_index("category")["amount"])

            total_expenses = exp_df["amount"].sum()
            total_revenue_period = conn.execute(
                f"SELECT SUM(total) FROM fee WHERE DATE(paid_on) BETWEEN ? AND ?{scope_sql}",
                [str(start_d), str(end_d)] + scope_params,
            ).fetchone()[0] or 0
            net = total_revenue_period - total_expenses

            colx1, colx2, colx3 = st.columns(3)
            colored_metric(colx1, "Total Expenses", f"₹{total_expenses:,.2f}", "#dc2626", icon="🧾")
            colored_metric(colx2, "Total Revenue", f"₹{total_revenue_period:,.2f}", "#059669", icon="💰")
            colored_metric(colx3, "Net (Revenue − Expenses)", f"₹{net:,.2f}", "#0284c7" if net >= 0 else "#dc2626", icon="📊")

            st.write("")
            st.dataframe(exp_df, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Download Expenses as CSV", exp_df.to_csv(index=False).encode("utf-8"),
                file_name=f"expenses_{start_d}_to_{end_d}.csv", mime="text/csv",
            )
        else:
            st.info("No expenses recorded for this period yet.")

# -----------------------------------------------------------------------------
# MODULE: USERS MANAGEMENT
# -----------------------------------------------------------------------------
elif choice == "Users Management":
    st.title("👤 Users Management")

    t1, t2 = st.tabs(["📋 All Users", "➕ Add User"])

    with t1:
        query = """SELECT u.id, u.username, u.full_name, u.role, c.name as center_name, u.is_active
                   FROM user u LEFT JOIN center c ON u.center_id=c.id WHERE 1=1"""
        params = []
        if not is_superadmin:
            query += " AND u.center_id=?"
            params.append(my_center_id)
        query += " ORDER BY u.id DESC"

        df = pd.read_sql(query, conn, params=params)
        st.dataframe(df, use_container_width=True, hide_index=True)

        if not df.empty:
            st.markdown("##### Activate / Deactivate User")
            uid = st.selectbox("Select User", df["id"].tolist(),
                                format_func=lambda x: df[df["id"] == x]["username"].values[0])
            toggle = st.checkbox("Active", value=True)
            if st.button("Update User Status"):
                conn.execute("UPDATE user SET is_active=? WHERE id=?", (int(toggle), uid))
                conn.commit()
                st.success("User updated.")
                st.rerun()

    with t2:
        with st.form("add_user_form", clear_on_submit=True):
            u_name = st.text_input("Username *")
            u_full = st.text_input("Full Name *")
            u_pass = st.text_input("Password *", type="password")
            u_role = st.selectbox("Role", ["admin", "doctor", "receptionist", "hr"] + (["superadmin"] if is_superadmin else []))
            if is_superadmin:
                centers_map = db.get_centers_dropdown(active_only=True)
                u_center = st.selectbox("Assign to Clinic", options=list(centers_map.keys()),
                                         format_func=lambda x: centers_map[x]) if centers_map else None
            else:
                u_center = my_center_id

            if st.form_submit_button("✅ Create User", use_container_width=True):
                if not all([u_name, u_full, u_pass]):
                    st.error("Please fill all required fields.")
                else:
                    try:
                        conn.execute(
                            """INSERT INTO user (username, password_hash, full_name, role, center_id, is_active, created_at)
                               VALUES (?, ?, ?, ?, ?, 1, ?)""",
                            (u_name, db.hash_pass(u_pass), u_full, u_role, u_center, db.now()),
                        )
                        conn.commit()
                        st.success(f"User '{u_name}' created.")
                    except Exception as e:
                        st.error("Username already exists." if "UNIQUE" in str(e) else str(e))


# -----------------------------------------------------------------------------
# MODULE: BILLING & UPGRADE (admin pays for their clinic's plan via Razorpay)
# -----------------------------------------------------------------------------
elif choice == "Billing & Upgrade":
    st.title("💰 Billing & Plan Upgrade")

    my_center = conn.execute("SELECT * FROM center WHERE id=?", (my_center_id,)).fetchone()

    colp1, colp2 = st.columns(2)
    with colp1:
        st.metric("Current Plan", my_center["plan"] if my_center else "-")
    with colp2:
        st.metric("Valid Until", my_center["plan_expiry"] if my_center and my_center["plan_expiry"] else "-")

    st.markdown("---")

    tab_license, tab_pay = st.tabs(["🔑 Activate License Key", "💳 Pay Online"])

    with tab_license:
        st.subheader("Activate a 1-Year License")
        st.caption("Enter the license key you received from your software provider. "
                   "Your clinic gets access for 365 days from the moment you activate it.")
        key_input = st.text_input("License Key", placeholder="SNCL-XXXXX-XXXXX-XXXXX", key="license_key_input")
        if st.button("✅ Activate License", use_container_width=True):
            ok, message, new_expiry = lic.activate_key(key_input, my_center_id)
            if ok:
                st.success(message)
                st.session_state["license_expired"] = False
                st.rerun()
            else:
                st.error(message)

    with tab_pay:
        if not billing.is_configured():
            st.warning(
                "Online payments aren't set up on this server yet. Ask your platform "
                "provider to configure Razorpay (see `billing.py` for setup steps), "
                "or use the Activate License Key tab instead."
            )
        else:
            st.subheader("Choose a Plan")
            plan_choice = st.selectbox("Plan", list(billing.PLAN_PRICING.keys()))
            price = billing.PLAN_PRICING[plan_choice]
            st.metric(f"{plan_choice} Plan — Monthly Price", f"₹{price:,}")

            if st.button("💳 Generate Payment Link", use_container_width=True):
                try:
                    link = billing.create_payment_link(
                        amount_rupees=price, plan=plan_choice,
                        clinic_name=my_center["name"], customer_name=st.session_state["full_name"],
                        center_id=my_center_id,
                    )
                    conn.execute(
                        "UPDATE center SET pending_plan=?, razorpay_link_id=?, razorpay_link_url=?, razorpay_link_status=? WHERE id=?",
                        (plan_choice, link["id"], link["short_url"], link["status"], my_center_id),
                    )
                    conn.commit()
                    st.success("Payment link created below. Complete the payment, then click Verify.")
                except RuntimeError as e:
                    st.error(str(e))

        my_center = conn.execute("SELECT * FROM center WHERE id=?", (my_center_id,)).fetchone()
        if my_center and my_center["razorpay_link_url"] and my_center["razorpay_link_status"] != "paid":
            st.markdown("---")
            st.info(f"Pending payment for **{my_center['pending_plan']}** plan.")
            st.link_button("🔗 Open Payment Page", my_center["razorpay_link_url"], use_container_width=True)
            if st.button("✅ I've Completed Payment — Verify Now", use_container_width=True):
                try:
                    status = billing.fetch_payment_link_status(my_center["razorpay_link_id"])
                    if status == "paid":
                        new_expiry = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
                        conn.execute(
                            "UPDATE center SET plan=?, plan_expiry=?, is_active=1, razorpay_link_status=? WHERE id=?",
                            (my_center["pending_plan"], new_expiry, status, my_center_id),
                        )
                        conn.commit()
                        st.success(f"Payment confirmed! Your clinic is now on the {my_center['pending_plan']} plan.")
                        st.session_state["license_expired"] = False
                        st.rerun()
                    else:
                        st.warning(f"Payment status: **{status}**. Complete the payment and try again.")
                except RuntimeError as e:
                    st.error(str(e))

conn.close()
