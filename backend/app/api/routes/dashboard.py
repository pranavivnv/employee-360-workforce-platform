from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal, get_current_principal, require_roles
from app.db.database import get_db
from app.schemas.dashboard import (
    DashboardDistributionsResponse,
    DashboardSummaryResponse,
    DashboardTrendsResponse,
)
from app.services.dashboard import (
    DashboardAccessDenied,
    DashboardInvalid,
    DashboardPersistenceError,
    DashboardService,
)


router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(require_roles("CEO", "HR"))],
)


def _dashboard_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DashboardAccessDenied):
        return HTTPException(status_code=403, detail="Insufficient permissions")
    if isinstance(exc, DashboardInvalid):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="Unable to load dashboard metrics")


@router.get("/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return DashboardService(db).summary(principal)
    except (DashboardAccessDenied, DashboardPersistenceError) as exc:
        raise _dashboard_error(exc) from exc


@router.get("/distributions", response_model=DashboardDistributionsResponse)
def dashboard_distributions(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return DashboardService(db).distributions(principal)
    except (DashboardAccessDenied, DashboardPersistenceError) as exc:
        raise _dashboard_error(exc) from exc


@router.get("/trends", response_model=DashboardTrendsResponse)
def dashboard_trends(
    start_date: date = Query(...),
    end_date: date = Query(...),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return DashboardService(db).trends(
            start_date=start_date,
            end_date=end_date,
            principal=principal,
        )
    except (DashboardAccessDenied, DashboardInvalid, DashboardPersistenceError) as exc:
        raise _dashboard_error(exc) from exc
