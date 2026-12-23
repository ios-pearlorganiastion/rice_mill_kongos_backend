from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.models import User
from app.core.database import get_db
from app.dashboard.schemas import ManagementDashboardOverviewOut
from app.dashboard.service import management_dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Management & Role Overview Dashboard"])


@router.get("/overview", response_model=ManagementDashboardOverviewOut)
def get_management_overview_dashboard(
    target_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Unified Management Dashboard covering all 12 Scope KPIs with automatic
    role-based visibility (Owner/Admin/Accounts see financial totals; operational
    roles see only non-sensitive operational & stock metrics).
    """
    return management_dashboard_service.get_overview(db, current_user=current_user, target_date=target_date)
