from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.appointments.router import router as appointments_router
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.database import Base, engine, get_db
import app.core.all_models  # noqa: F401
from app.core.uploads import UPLOAD_ROOT
from app.staff.accounts.router import router as accounts_router
from app.staff.checker.router import router as checker_router
from app.staff.gate_guard.router import router as gate_guard_router
from app.staff.godown_incharge.router import router as godown_incharge_router
from app.staff.hr.router import router as hr_router
from app.staff.packaging.router import router as packaging_router
from app.staff.sales_dispatch_incharge.router import router as sales_dispatch_incharge_router
from app.staff.supervisor.router import router as supervisor_router
from app.staff.weighbridge.router import router as weighbridge_router
from app.staff.inward_workflow_router import router as inward_workflow_router
from app.staff.inward.router import router as inward_settlement_router
from app.topics.router import router as topics_router
from app.attendance.router import router as attendance_router

# Ensure tables are created and updated
def init_db():
    try:
        Base.metadata.create_all(bind=engine)
        from sqlalchemy import inspect, text
        inspector = inspect(engine)
        if "gate_inward_entries" in inspector.get_table_names():
            cols = {c["name"] for c in inspector.get_columns("gate_inward_entries")}
            with engine.begin() as conn:
                if "procurement_channel" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN procurement_channel VARCHAR(50) DEFAULT 'Government Tender'"))
                if "mandi_name" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN mandi_name VARCHAR(150)"))
                if "tender_number" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN tender_number VARCHAR(100)"))
                if "unit_price" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN unit_price NUMERIC(10, 2)"))
                if "private_procurement_details" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN private_procurement_details TEXT"))
                if "gate_entry_date_time" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN gate_entry_date_time TIMESTAMP WITH TIME ZONE"))
                if "gate_verified_by" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN gate_verified_by INTEGER REFERENCES users(id)"))
                if "mandi_updated_by" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN mandi_updated_by INTEGER REFERENCES users(id)"))
                if "mandi_updated_at" not in cols:
                    conn.execute(text("ALTER TABLE gate_inward_entries ADD COLUMN mandi_updated_at TIMESTAMP WITH TIME ZONE"))

        if "appointments" in inspector.get_table_names():
            appt_cols = {c["name"] for c in inspector.get_columns("appointments")}
            with engine.begin() as conn:
                if "reschedule_requested_date" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_requested_date DATE"))
                if "reschedule_requested_start_time" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_requested_start_time TIME"))
                if "reschedule_requested_end_time" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_requested_end_time TIME"))
                if "reschedule_reason" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_reason TEXT"))
                if "reschedule_reviewed_by_id" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_reviewed_by_id INTEGER REFERENCES users(id)"))
                if "reschedule_review_notes" not in appt_cols:
                    conn.execute(text("ALTER TABLE appointments ADD COLUMN reschedule_review_notes TEXT"))

        if "attendance_records" in inspector.get_table_names():
            att_col_info = {c["name"]: c for c in inspector.get_columns("attendance_records")}
            with engine.begin() as conn:
                for col_name, col_type in (
                    ("punch_in_selfie", "TEXT"),
                    ("punch_in_latitude", "DOUBLE PRECISION"),
                    ("punch_in_longitude", "DOUBLE PRECISION"),
                    ("punch_in_accuracy_m", "DOUBLE PRECISION"),
                    ("punch_in_address", "TEXT"),
                    ("punch_out_selfie", "TEXT"),
                    ("punch_out_latitude", "DOUBLE PRECISION"),
                    ("punch_out_longitude", "DOUBLE PRECISION"),
                    ("punch_out_accuracy_m", "DOUBLE PRECISION"),
                    ("punch_out_address", "TEXT"),
                ):
                    if col_name not in att_col_info:
                        conn.execute(text(f"ALTER TABLE attendance_records ADD COLUMN {col_name} {col_type}"))
                    elif col_name in ("punch_in_selfie", "punch_out_selfie") and "VARCHAR" in str(att_col_info[col_name]["type"]).upper():
                        conn.execute(text(f"ALTER TABLE attendance_records ALTER COLUMN {col_name} TYPE TEXT"))

        if "inward_quality_checks" in inspector.get_table_names():
            qc_cols = {c["name"] for c in inspector.get_columns("inward_quality_checks")}
            with engine.begin() as conn:
                for col_name, col_type in (
                    ("sample_photo_url", "TEXT"),
                    ("decision", "VARCHAR(30) DEFAULT 'APPROVED' NOT NULL"),
                    ("is_flagged", "BOOLEAN DEFAULT FALSE NOT NULL"),
                    ("flag_reason", "TEXT"),
                    ("admin_review_status", "VARCHAR(30)"),
                    ("admin_reviewed_by_id", "INTEGER REFERENCES users(id)"),
                    ("admin_reviewed_at", "TIMESTAMP WITH TIME ZONE"),
                    ("admin_review_notes", "TEXT"),
                ):
                    if col_name not in qc_cols:
                        conn.execute(text(f"ALTER TABLE inward_quality_checks ADD COLUMN {col_name} {col_type}"))

        existing_tables = set(inspector.get_table_names())
        for profile_table in (
            "accounts_profiles",
            "checker_profiles",
            "gate_guard_profiles",
            "godown_incharge_profiles",
            "hr_profiles",
            "packaging_profiles",
            "sales_dispatch_incharge_profiles",
            "supervisor_profiles",
            "weighbridge_profiles",
        ):
            if profile_table in existing_tables:
                prof_cols = {c["name"]: c for c in inspector.get_columns(profile_table)}
                with engine.begin() as conn:
                    for col_name, col_type in (
                        ("aadhar_image", "TEXT"),
                        ("pan_card_image", "TEXT"),
                        ("bank_name", "VARCHAR(150)"),
                        ("account_number", "VARCHAR(50)"),
                        ("ifsc_code", "VARCHAR(20)"),
                        ("department_id", "INTEGER REFERENCES departments(id)"),
                        ("designation_id", "INTEGER REFERENCES designations(id)"),
                    ):
                        if col_name not in prof_cols:
                            conn.execute(text(f"ALTER TABLE {profile_table} ADD COLUMN {col_name} {col_type}"))
                    if "profile_pic" in prof_cols and "VARCHAR" in str(prof_cols["profile_pic"]["type"]).upper():
                        conn.execute(text(f"ALTER TABLE {profile_table} ALTER COLUMN profile_pic TYPE TEXT"))
    except Exception as e:
        print(f"[WARNING] Database connection / migration notice: {e}")

init_db()

app = FastAPI(title="Kognos Rice Mill API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(appointments_router)
app.include_router(accounts_router)
app.include_router(checker_router)
app.include_router(hr_router)
app.include_router(gate_guard_router)
app.include_router(godown_incharge_router)
app.include_router(packaging_router)
app.include_router(sales_dispatch_incharge_router)
app.include_router(supervisor_router)
app.include_router(weighbridge_router)
app.include_router(inward_workflow_router)
app.include_router(topics_router)
app.include_router(attendance_router)
app.include_router(inward_settlement_router)
app.mount("/media", StaticFiles(directory=UPLOAD_ROOT), name="media")


@app.get("/")
def home():
    return {"message": "CRM System API is running successfully"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}