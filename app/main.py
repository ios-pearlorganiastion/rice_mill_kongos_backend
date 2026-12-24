from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.appointments.router import router as appointments_router
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.database import get_db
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
from app.accounts.router import router as accounts_finance_router
from app.godown.router import router as godown_router
from app.milling.router import router as milling_router
from app.packaging.router import router as packaging_domain_router
from app.dispatch.router import router as dispatch_router
from app.dashboard.router import router as management_dashboard_router
from app.notifications.router import router as notifications_router

app = FastAPI(title="Kognos Rice Mill API")

_allow_all_origins = "*" in settings.CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[] if _allow_all_origins else settings.CORS_ORIGINS,
    allow_origin_regex=".*" if _allow_all_origins else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_access_header(request: Request, call_next):
    response = await call_next(request)
    if request.headers.get("access-control-request-private-network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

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
app.include_router(accounts_finance_router)
app.include_router(godown_router)
app.include_router(milling_router)
app.include_router(packaging_domain_router)
app.include_router(dispatch_router)
app.include_router(management_dashboard_router)
app.include_router(notifications_router)
app.mount("/media", StaticFiles(directory=UPLOAD_ROOT), name="media")


@app.get("/")
def home():
    return {"message": "CRM System API is running successfully"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}