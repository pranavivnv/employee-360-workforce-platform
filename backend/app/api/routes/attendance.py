from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.schemas.attendance import (
    AttendanceCreate,
    AttendanceListResponse,
    AttendanceResponse,
    AttendanceStatus,
    AttendanceSummaryResponse,
    AttendanceUpdate,
)
from app.services.attendance import (
    AttendanceInvalid,
    AttendanceAccessDenied,
    AttendanceNotFound,
    AttendancePersistenceError,
    AttendanceService,
    DuplicateAttendance,
    EmployeeNotFound,
    InactiveEmployee,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AttendanceAccessDenied):
        return HTTPException(status_code=403, detail="Insufficient permissions")
    if isinstance(exc, (AttendanceNotFound, EmployeeNotFound)):
        detail = "Attendance record not found" if isinstance(exc, AttendanceNotFound) else "Employee not found"
        return HTTPException(status_code=404, detail=detail)
    if isinstance(exc, DuplicateAttendance):
        return HTTPException(status_code=409, detail="Attendance already exists for this employee and date")
    if isinstance(exc, InactiveEmployee):
        return HTTPException(status_code=422, detail="New attendance can only be recorded for an active employee")
    if isinstance(exc, AttendanceInvalid):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="Unable to process attendance request")


@router.post("/", response_model=AttendanceResponse, status_code=status.HTTP_201_CREATED)
def create_attendance(payload: AttendanceCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return AttendanceService(db).create(payload, principal)
    except (
        EmployeeNotFound,
        InactiveEmployee,
        DuplicateAttendance,
        AttendancePersistenceError,
        AttendanceAccessDenied,
    ) as exc:
        raise _service_error(exc) from exc


@router.get("/", response_model=AttendanceListResponse)
def list_attendance(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    employee_id: int | None = Query(None, ge=1),
    department_id: int | None = Query(None, ge=1),
    attendance_date: date | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    status: AttendanceStatus | None = Query(None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        items, total = AttendanceService(db).list(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            department_id=department_id,
            attendance_date=attendance_date,
            start_date=start_date,
            end_date=end_date,
            status=status,
            principal=principal,
        )
    except (AttendanceInvalid, AttendancePersistenceError, AttendanceAccessDenied) as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/employee/{employee_id}", response_model=AttendanceListResponse)
def employee_attendance_history(
    employee_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    status: AttendanceStatus | None = Query(None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        items, total = AttendanceService(db).employee_history(
            employee_id,
            skip=skip,
            limit=limit,
            start_date=start_date,
            end_date=end_date,
            status=status,
            principal=principal,
        )
    except (EmployeeNotFound, AttendanceInvalid, AttendancePersistenceError, AttendanceAccessDenied) as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/date/{attendance_date}", response_model=AttendanceListResponse)
def attendance_for_date(
    attendance_date: date,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    department_id: int | None = Query(None, ge=1),
    status: AttendanceStatus | None = Query(None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        items, total = AttendanceService(db).date_records(
            attendance_date,
            skip=skip,
            limit=limit,
            department_id=department_id,
            status=status,
            principal=principal,
        )
    except (AttendancePersistenceError, AttendanceAccessDenied) as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/summary", response_model=AttendanceSummaryResponse)
def attendance_summary(
    attendance_date: date = Query(...),
    department_id: int | None = Query(None, ge=1),
    status: AttendanceStatus | None = Query(None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return AttendanceService(db).summary(
            attendance_date=attendance_date,
            department_id=department_id,
            status=status,
            principal=principal,
        )
    except (AttendancePersistenceError, AttendanceAccessDenied) as exc:
        raise _service_error(exc) from exc


@router.put("/{attendance_id}", response_model=AttendanceResponse)
def update_attendance(
    attendance_id: int,
    payload: AttendanceUpdate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return AttendanceService(db).update(attendance_id, payload, principal)
    except (
        AttendanceNotFound,
        DuplicateAttendance,
        AttendanceInvalid,
        AttendancePersistenceError,
        AttendanceAccessDenied,
    ) as exc:
        raise _service_error(exc) from exc


@router.get("/{attendance_id}", response_model=AttendanceResponse)
def get_attendance(attendance_id: int, principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return AttendanceService(db).get(attendance_id, principal)
    except (AttendanceNotFound, AttendancePersistenceError, AttendanceAccessDenied) as exc:
        raise _service_error(exc) from exc
