# Kognos Rice Mill CRM — Complete Developer Testing Scripts

Clean, standalone API testing scripts covering **every backend module** (with zero personal credentials).

## Prerequisites
1. Ensure database migrations are up to date:
   ```bash
   alembic upgrade head
   ```
2. Seed the demo role users:
   ```bash
   python scripts/seed_all_roles.py
   ```
3. Start the FastAPI server (default `http://127.0.0.1:8000`), or set `BASE_URL` in your environment:
   ```bash
   set BASE_URL=https://189.72.178.35
   ```

## Run All Suites in One Command
```bash
python developer_test_scripts/run_all_tests.py
```

## Individual Module Suites
1. `python developer_test_scripts/01_test_auth_roles_and_dashboards.py` — Multi-role login, `/dashboard/overview` role-based masking, and all role dashboards.
2. `python developer_test_scripts/02_test_procurement_inward_qc_settlement.py` — Party Master, Vehicle Master, Private vs Govt Tender Gate Inward, Gross/Tare Weighment, Target Godown Unloading, QC/Bata, Rate Entry, Settlement & Farmer History.
3. `python developer_test_scripts/03_test_godown_milling_packaging_dispatch.py` — Godown Master & Bag+Kg Lots, FIFO Milling Batch + 5 Outputs, Godown Analytics, Milling Summary, Packaging (`packed_kg` deduction), Sales Order & Dispatch Finalization.
4. `python developer_test_scripts/04_test_accounts_and_notifications.py` — Accounts Reports (Payables, Receivables, Stock Summary, Day Book, Trial Balance, P&L) & Firebase FCM Token / Notifications APIs.
5. `python developer_test_scripts/05_test_hr_attendance_and_payroll.py` — HR Departments, Designations, Dynamic Roles, Staff Listing, Attendance Dashboards, Shifts, Locations & Monthly Statements.
6. `python developer_test_scripts/06_test_appointments_and_topics.py` — `/health`, `/appointments`, and `/topics`.
