from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.schemas.leave_balance import LeaveBalanceCreate, LeaveBalanceListResponse, LeaveBalanceResponse, LeaveBalanceUpdate
from app.services.leave_balance import (
    DuplicateLeaveBalance, EmployeeNotFound, InactiveEmployee, InactiveLeaveType,
    LeaveBalanceInvalid, LeaveBalanceNotFound, LeaveBalancePersistenceError,
    LeaveBalanceService, LeaveTypeNotFound,
)
from app.services.leave_authorization import LeaveAccessDenied

router = APIRouter(prefix="/leave-balances", tags=["leave balances"])


def _error(exc):
    if isinstance(exc, LeaveAccessDenied):
        return HTTPException(403, "Insufficient permissions")
    if isinstance(exc, (EmployeeNotFound, LeaveTypeNotFound, LeaveBalanceNotFound)):
        return HTTPException(404, str(exc) or "Related leave record not found")
    if isinstance(exc, DuplicateLeaveBalance):
        return HTTPException(409, "Leave balance already exists for employee, type and year")
    if isinstance(exc, (InactiveEmployee, InactiveLeaveType, LeaveBalanceInvalid)):
        return HTTPException(422, str(exc) or "Leave balance values are invalid")
    return HTTPException(500, "Unable to process leave balance request")


@router.post("/", response_model=LeaveBalanceResponse, status_code=status.HTTP_201_CREATED)
def create_leave_balance(payload: LeaveBalanceCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveBalanceService(db).create(payload, principal)
    except (EmployeeNotFound, InactiveEmployee, LeaveTypeNotFound, InactiveLeaveType, DuplicateLeaveBalance, LeaveBalanceInvalid, LeaveBalancePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.get("/", response_model=LeaveBalanceListResponse)
def list_leave_balances(
    skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    employee_id: int | None = Query(None, ge=1), leave_type_id: int | None = Query(None, ge=1),
    calendar_year: int | None = Query(None, ge=2000, le=2100), principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db),
):
    try:
        items, total = LeaveBalanceService(db).list(skip=skip, limit=limit, employee_id=employee_id, leave_type_id=leave_type_id, calendar_year=calendar_year, principal=principal)
    except (LeaveBalancePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/employee/{employee_id}", response_model=LeaveBalanceListResponse)
def employee_leave_balances(
    employee_id: int, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    calendar_year: int | None = Query(None, ge=2000, le=2100), principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db),
):
    try:
        items, total = LeaveBalanceService(db).employee_balances(employee_id, skip=skip, limit=limit, calendar_year=calendar_year, principal=principal)
    except (EmployeeNotFound, LeaveBalancePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{balance_id}", response_model=LeaveBalanceResponse)
def get_leave_balance(balance_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveBalanceService(db).get(balance_id, principal)
    except (LeaveBalanceNotFound, LeaveBalancePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.put("/{balance_id}", response_model=LeaveBalanceResponse)
def update_leave_balance(balance_id: int, payload: LeaveBalanceUpdate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveBalanceService(db).update(balance_id, payload, principal)
    except (LeaveBalanceNotFound, LeaveBalanceInvalid, LeaveBalancePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
