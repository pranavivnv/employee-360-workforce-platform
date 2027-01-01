from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.schemas.leave_type import LeaveTypeCreate, LeaveTypeListResponse, LeaveTypeResponse, LeaveTypeUpdate
from app.services.leave_type import DuplicateLeaveType, LeaveTypeHistoryConflict, LeaveTypeNotFound, LeaveTypePersistenceError, LeaveTypeService
from app.services.leave_authorization import LeaveAccessDenied

router = APIRouter(prefix="/leave-types", tags=["leave types"])


def _error(exc):
    if isinstance(exc, LeaveAccessDenied):
        return HTTPException(403, "Insufficient permissions")
    if isinstance(exc, LeaveTypeNotFound):
        return HTTPException(404, "Leave type not found")
    if isinstance(exc, DuplicateLeaveType):
        return HTTPException(409, "Leave name already exists")
    if isinstance(exc, LeaveTypeHistoryConflict):
        return HTTPException(409, str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(422, str(exc))
    return HTTPException(500, "Unable to process leave type request")


@router.post("/", response_model=LeaveTypeResponse, status_code=status.HTTP_201_CREATED)
def create_leave_type(payload: LeaveTypeCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveTypeService(db).create(payload, principal)
    except (DuplicateLeaveType, LeaveTypePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.get("/", response_model=LeaveTypeListResponse)
def list_leave_types(
    skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    search: str | None = None, is_active: bool | None = None, is_paid: bool | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        items, total = LeaveTypeService(db).list(skip=skip, limit=limit, search=search, is_active=is_active, is_paid=is_paid, principal=principal)
    except (LeaveTypePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{leave_type_id}", response_model=LeaveTypeResponse)
def get_leave_type(leave_type_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveTypeService(db).get(leave_type_id, principal)
    except (LeaveTypeNotFound, LeaveTypePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.put("/{leave_type_id}", response_model=LeaveTypeResponse)
def update_leave_type(leave_type_id: int, payload: LeaveTypeUpdate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveTypeService(db).update(leave_type_id, payload, principal)
    except (LeaveTypeNotFound, DuplicateLeaveType, LeaveTypeHistoryConflict, LeaveTypePersistenceError, ValueError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.patch("/{leave_type_id}/activate", response_model=LeaveTypeResponse)
def activate_leave_type(leave_type_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveTypeService(db).activate(leave_type_id, principal)
    except (LeaveTypeNotFound, LeaveTypePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc


@router.patch("/{leave_type_id}/deactivate", response_model=LeaveTypeResponse)
def deactivate_leave_type(leave_type_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return LeaveTypeService(db).deactivate(leave_type_id, principal)
    except (LeaveTypeNotFound, LeaveTypePersistenceError, LeaveAccessDenied) as exc:
        raise _error(exc) from exc
