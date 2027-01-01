from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal, get_current_principal, require_roles
from app.db.database import get_db
from app.schemas.employee import (
    EmployeeCreate,
    EmployeeListResponse,
    EmployeeResponse,
    EmploymentStatus,
    EmployeeUpdate,
    EmploymentType,
)
from app.services.employee import (
    ActiveReportsConflict,
    EmployeeAccessDenied,
    DuplicateEmployeeCode,
    DuplicateEmployeeEmail,
    EmployeeNotFound,
    EmployeePersistenceError,
    EmployeeService,
    RelatedRecordInvalid,
    RelationshipConflict,
)

router = APIRouter(
    prefix="/employees",
    tags=["employees"],
    dependencies=[Depends(require_roles("CEO", "HR", "MANAGER", "EMPLOYEE"))],
)


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, EmployeeAccessDenied):
        return HTTPException(status_code=403, detail="Insufficient permissions")
    if isinstance(exc, EmployeeNotFound):
        return HTTPException(status_code=404, detail="Employee not found")
    if isinstance(exc, (DuplicateEmployeeCode, DuplicateEmployeeEmail)):
        detail = (
            "Employee code already exists"
            if isinstance(exc, DuplicateEmployeeCode)
            else "Email address already exists"
        )
        return HTTPException(status_code=409, detail=detail)
    if isinstance(exc, ActiveReportsConflict):
        return HTTPException(
            status_code=409,
            detail="Employee has active direct reports; reassign or deactivate them first",
        )
    if isinstance(exc, RelationshipConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, RelatedRecordInvalid):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Unable to process employee request")


@router.post("/", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return EmployeeService(db).create(payload, principal)
    except (
        EmployeeAccessDenied,
        DuplicateEmployeeCode,
        DuplicateEmployeeEmail,
        RelatedRecordInvalid,
        EmployeePersistenceError,
    ) as exc:
        raise _service_error(exc) from exc


@router.get("/", response_model=EmployeeListResponse)
def list_employees(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    department_id: int | None = Query(None, ge=1),
    designation_id: int | None = Query(None, ge=1),
    manager_id: int | None = Query(None, ge=1),
    employment_type: EmploymentType | None = Query(None),
    employment_status: EmploymentStatus | None = Query(None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        items, total = EmployeeService(db).list(
            skip=skip,
            limit=limit,
            search=search,
            department_id=department_id,
            designation_id=designation_id,
            manager_id=manager_id,
            employment_type=employment_type,
            employment_status=employment_status,
            principal=principal,
        )
    except (EmployeeAccessDenied, EmployeePersistenceError) as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{employee_id}", response_model=EmployeeResponse)
def get_employee(
    employee_id: int,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return EmployeeService(db).get(employee_id, principal)
    except (EmployeeAccessDenied, EmployeeNotFound, EmployeePersistenceError) as exc:
        raise _service_error(exc) from exc


@router.put("/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return EmployeeService(db).update(employee_id, payload, principal)
    except (
        EmployeeAccessDenied,
        EmployeeNotFound,
        DuplicateEmployeeCode,
        DuplicateEmployeeEmail,
        RelatedRecordInvalid,
        EmployeePersistenceError,
    ) as exc:
        raise _service_error(exc) from exc


@router.patch("/{employee_id}/deactivate", response_model=EmployeeResponse)
def deactivate_employee(
    employee_id: int,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return EmployeeService(db).deactivate(employee_id, principal)
    except (
        EmployeeAccessDenied,
        EmployeeNotFound,
        ActiveReportsConflict,
        EmployeePersistenceError,
    ) as exc:
        raise _service_error(exc) from exc


@router.patch("/{employee_id}/activate", response_model=EmployeeResponse)
def activate_employee(
    employee_id: int,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        return EmployeeService(db).activate(employee_id, principal)
    except (
        EmployeeAccessDenied,
        EmployeeNotFound,
        RelationshipConflict,
        EmployeePersistenceError,
    ) as exc:
        raise _service_error(exc) from exc
