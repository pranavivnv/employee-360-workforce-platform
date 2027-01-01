from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.schemas.leave_request import LeaveRequestCreate, LeaveRequestListResponse, LeaveRequestResponse, LeaveRequestStatus
from app.services.leave_request import (
    EmployeeNotFound, InactiveEmployee, InactiveLeaveType, LeaveBalanceMissing,
    LeaveRequestConflict, LeaveRequestNotFound, LeaveRequestPersistenceError,
    LeaveRequestService, LeaveTypeNotFound, ReviewerNotFound,
)
from app.services.leave_authorization import LeaveAccessDenied

router = APIRouter(prefix="/leave-requests", tags=["leave requests"])


def _error(exc):
    if isinstance(exc, LeaveAccessDenied):
        return HTTPException(403, "Insufficient permissions")
    if isinstance(exc, (EmployeeNotFound, LeaveTypeNotFound, LeaveRequestNotFound, ReviewerNotFound)):
        return HTTPException(404, "Requested leave record or related employee not found")
    if isinstance(exc, (InactiveEmployee, InactiveLeaveType, LeaveBalanceMissing)):
        return HTTPException(422, str(exc) or "Leave request cannot be processed")
    if isinstance(exc, (LeaveRequestConflict,)):
        return HTTPException(409, str(exc))
    return HTTPException(500, "Unable to process leave request")


@router.post("/", response_model=LeaveRequestResponse, status_code=status.HTTP_201_CREATED)
def create_leave_request(payload: LeaveRequestCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveRequestService(db).create(payload, principal)
    except (EmployeeNotFound, InactiveEmployee, LeaveTypeNotFound, InactiveLeaveType, LeaveRequestConflict, LeaveRequestPersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.get("/", response_model=LeaveRequestListResponse)
def list_leave_requests(
    skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    employee_id: int | None = Query(None, ge=1), leave_type_id: int | None = Query(None, ge=1),
    status: LeaveRequestStatus | None = Query(None), start_date: date | None = Query(None),
    end_date: date | None = Query(None), calendar_year: int | None = Query(None, ge=2000, le=2100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db),
):
    try:
        items, total = LeaveRequestService(db).list(skip=skip, limit=limit, employee_id=employee_id, leave_type_id=leave_type_id, status=status, start_date=start_date, end_date=end_date, calendar_year=calendar_year, principal=principal)
    except (LeaveRequestConflict, LeaveRequestPersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/employee/{employee_id}", response_model=LeaveRequestListResponse)
def employee_leave_history(
    employee_id: int, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    start_date: date | None = Query(None), end_date: date | None = Query(None),
    status: LeaveRequestStatus | None = Query(None), calendar_year: int | None = Query(None, ge=2000, le=2100),
    principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db),
):
    try:
        items, total = LeaveRequestService(db).employee_history(employee_id, skip=skip, limit=limit, start_date=start_date, end_date=end_date, status=status, calendar_year=calendar_year, principal=principal)
    except (EmployeeNotFound, LeaveRequestConflict, LeaveRequestPersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{leave_request_id}", response_model=LeaveRequestResponse)
def get_leave_request(leave_request_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveRequestService(db).get(leave_request_id, principal)
    except (LeaveRequestNotFound, LeaveRequestPersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.patch("/{leave_request_id}/cancel", response_model=LeaveRequestResponse)
def cancel_leave_request(leave_request_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveRequestService(db).cancel(leave_request_id, principal)
    except (LeaveRequestNotFound, LeaveRequestConflict, LeaveRequestPersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
