# SN Clinic Management System — SaaS Edition

Multi-tenant clinic/hospital management platform built with Streamlit + SQLite.
Sell it as a subscription: every clinic that signs up gets its own isolated
workspace ("Center"), and you (the `superadmin`) control plans and access
from one dashboard.

## Files
- `app.py` — the Streamlit application (UI + logic)
- `database.py` — schema, auto-migrations, and shared DB helpers
- `invoice.py` — generates PDF invoices/receipts (reportlab)
- `billing.py` — Razorpay Payment Links integration for plan upgrades
- `licensing.py` — 1-year license key generation & activation
- `License_Keys.txt` — the 25 pre-issued license keys, ready to hand out
- `requirements.txt` — Python dependencies

## Run Locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
Open the URL Streamlit prints (usually `http://localhost:8501`).

Default platform owner login (change the password immediately):
- Username: `admin`
- Password: `admin123`

## How the SaaS Model Works
1. A clinic owner visits the app and uses **"Register New Clinic"** — this
   creates a new `center` (tenant) with a 14-day Trial plan, plus their own
   `admin` account for that clinic.
2. Their staff (doctors, receptionists, HR) use **"Join Existing Clinic"**
   to create accounts under that same center.
3. All patients, appointments, bills, staff, and inventory are scoped to
   `center_id` — one clinic never sees another's data.
4. You, logged in as `superadmin`, use **Center Management** to:
   - See every clinic that has signed up
   - Change their plan (`Trial`, `Basic`, `Pro`, `Enterprise`)
   - Set/extend `plan_expiry`
   - Suspend (`is_active = 0`) a clinic that hasn't paid
5. When a clinic's plan expires, their staff are blocked at login with an
   upgrade message — `superadmin` access is never blocked.

## PDF Invoices
Every bill created in **Fees & Billing** can be downloaded as a branded PDF
receipt (clinic name/address, patient details, itemized charges, total).
Past bills can also be reprinted from the **Billing History** tab by
selecting the invoice number. Amounts are shown as "Rs." in the PDF (not ₹)
because the default PDF fonts don't reliably render the Rupee glyph.

## Getting Paid — Razorpay Integration
Clinic `admin` accounts get a **"Billing & Upgrade"** page where they can
pick a plan (Basic/Pro/Enterprise) and pay online. It works via Razorpay's
Payment Links API — no separate SDK needed, just `requests`.

**Setup:**
1. Create a Razorpay account and grab your Key ID + Key Secret (test-mode
   keys work fine for trying it out).
2. Set them before starting the app:
   ```bash
   export RAZORPAY_KEY_ID="rzp_test_xxxxxxxx"
   export RAZORPAY_KEY_SECRET="your_key_secret"
   ```
   or in `.streamlit/secrets.toml`:
   ```toml
   RAZORPAY_KEY_ID = "rzp_test_xxxxxxxx"
   RAZORPAY_KEY_SECRET = "your_key_secret"
   ```
3. Edit `PLAN_PRICING` in `billing.py` to your own prices.

**Flow:** admin picks a plan → app creates a Razorpay Payment Link → admin
pays on Razorpay's hosted page → comes back and clicks "Verify" → app
checks the link status via the API and, if paid, updates `center.plan` /
`plan_expiry` (+30 days) automatically.

Without keys configured, this page just shows setup instructions instead of
breaking — the rest of the app works normally either way.

**Going further (optional, for production):** set up a Razorpay webhook
pointed at a small server endpoint to auto-confirm payments instead of
relying on the manual "Verify" click — useful once you have real customers
and don't want to depend on them remembering to click Verify.

## License Keys (1-Year Activation)
Instead of (or alongside) online payments, you can sell clinics a simple
one-time **license key** that activates their account for 365 days.

- 25 ready-to-sell keys are pre-loaded into the database automatically
  (see `License_Keys.txt` and `PREISSUED_LICENSE_KEYS` in `database.py`).
- A clinic Admin activates one under **Billing & Upgrade → Activate
  License Key**. On success, the clinic's plan becomes "Licensed" with a
  `plan_expiry` set to exactly 365 days from that moment.
- Each key works only once. Give one key per paying clinic.
- As Super Admin, open **Center Management → License Keys** for a summary
  (Unused/Activated counts), a CSV export, and a "Generate More Keys"
  button — the full raw key list is intentionally not shown on screen.

### What happens after the 14-day trial (or any plan) expires?
- **Doctor / Receptionist / HR** accounts are blocked at login with a
  message to contact their clinic Admin.
- **Admin** accounts can still log in — but see only the **Billing &
  Upgrade** page (menu is restricted) until they activate a license key or
  complete a payment. The moment that succeeds, full access returns
  immediately for the whole clinic, no re-login required.
- **Super Admin** is never blocked, regardless of any clinic's plan status.

## Colorful Dashboard & Navigation
The sidebar menu is a set of full-width, distinctly colored buttons (no
dropdown) — each module has its own color and icon, with the active page
highlighted. The Dashboard's key numbers are shown as colorful gradient
cards instead of plain metrics, for a more polished, professional look.
This relies on `st.container(key=...)`, so **Streamlit 1.37+** is required
(already pinned in `requirements.txt`).

## Reports & Analytics
The Reports page covers, with Day-wise/Month-wise grouping and CSV export
on each: Fees Collection, Patients (list + registrations chart),
Appointments (status breakdown), Attendance (per staff, per period),
Salary (with attendance shown alongside), and Expenses (log new expenses +
category chart + Revenue vs Expenses vs Net summary).

## Staff Directory
Staff Directory now has three tabs: **Staff List**, **Add Staff Member**,
and **Edit Staff Member** — the latter lets you update any staff member's
details, toggle Active/Inactive status, or delete their record.

## Deploying for Real Customers
- **Streamlit Community Cloud** — easiest, free tier, good for early customers.
- **A VPS (DigitalOcean/AWS/Railway)** — run behind `nginx` + `systemd`,
  point your own domain at it, add HTTPS via Certbot.
- **Database**: SQLite (`clinic.db`) is fine for early customers on a single
  server. For real scale (many clinics, concurrent writes), migrate to
  PostgreSQL — the SQL is simple enough that this is a straightforward swap.
- **Backups**: schedule a daily copy of `clinic.db` (or your Postgres dump)
  to cloud storage — this is patient medical data, treat backups seriously.
- **Payments**: connect Razorpay/Stripe on a separate billing page, and have
  successful payment update the `center.plan` / `plan_expiry` columns.

## Security Notes Before Selling
- Passwords are hashed with SHA-256; consider bcrypt/argon2 for production.
- Add HTTPS in front of the app — never serve patient data over plain HTTP.
- Since this stores real health data, check your local regulations
  (e.g. data protection / health-record laws) before onboarding paying
  clinics.
