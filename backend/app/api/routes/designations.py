from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.database import get_db
from app.schemas.designation import (
    DesignationCreate,
    DesignationListResponse,
    DesignationResponse,
    DesignationUpdate,
)
from app.services.designation import (
    DepartmentInactive,
    DepartmentNotFound,
    DesignationNotFound,
    DesignationPersistenceError,
    DesignationService,
    DuplicateDesignationName,
)

router = APIRouter(
    prefix="/designations",
    tags=["designations"],
    dependencies=[Depends(require_roles("CEO", "HR"))],
)


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (DesignationNotFound, DepartmentNotFound)):
        detail = "Designation not found" if isinstance(exc, DesignationNotFound) else "Department not found"
        return HTTPException(status_code=404, detail=detail)
    if isinstance(exc, DuplicateDesignationName):
        return HTTPException(status_code=409, detail="Designation name already exists in department")
    if isinstance(exc, DepartmentInactive):
        return HTTPException(
            status_code=409,
            detail="Department is missing or inactive; reactivate the department first",
        )
    return HTTPException(status_code=500, detail="Unable to save designation")


@router.post("/", response_model=DesignationResponse, status_code=status.HTTP_201_CREATED)
def create_designation(payload: DesignationCreate, db: Session = Depends(get_db)):
    try:
        return DesignationService(db).create(payload)
    except (
        DepartmentNotFound,
        DuplicateDesignationName,
        DesignationPersistenceError,
    ) as exc:
        raise _service_error(exc) from exc


@router.get("/", response_model=DesignationListResponse)
def list_designations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    department_id: int | None = Query(None, ge=1),
    is_active: bool | None = Query(None),
    db: Session = Depends(get_db),
):
    try:
        items, total = DesignationService(db).list(
            skip=skip,
            limit=limit,
            search=search,
            department_id=department_id,
            is_active=is_active,
        )
    except DesignationPersistenceError as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{designation_id}", response_model=DesignationResponse)
def get_designation(designation_id: int, db: Session = Depends(get_db)):
    try:
        return DesignationService(db).get(designation_id)
    except (DesignationNotFound, DesignationPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.put("/{designation_id}", response_model=DesignationResponse)
def update_designation(
    designation_id: int,
    payload: DesignationUpdate,
    db: Session = Depends(get_db),
):
    try:
        return DesignationService(db).update(designation_id, payload)
    except (
        DesignationNotFound,
        DepartmentNotFound,
        DuplicateDesignationName,
        DesignationPersistenceError,
    ) as exc:
        raise _service_error(exc) from exc


@router.patch("/{designation_id}/deactivate", response_model=DesignationResponse)
def deactivate_designation(designation_id: int, db: Session = Depends(get_db)):
    try:
        return DesignationService(db).deactivate(designation_id)
    except (DesignationNotFound, DesignationPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.patch("/{designation_id}/activate", response_model=DesignationResponse)
def activate_designation(designation_id: int, db: Session = Depends(get_db)):
    try:
        return DesignationService(db).activate(designation_id)
    except (
        DesignationNotFound,
        DepartmentInactive,
        DesignationPersistenceError,
    ) as exc:
        raise _service_error(exc) from exc
