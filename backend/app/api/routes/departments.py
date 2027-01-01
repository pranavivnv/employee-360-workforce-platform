from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.database import get_db
from app.schemas.department import (
    DepartmentCreate,
    DepartmentListResponse,
    DepartmentResponse,
    DepartmentUpdate,
)
from app.services.department import (
    DepartmentNotFound,
    DepartmentPersistenceError,
    DepartmentService,
    DuplicateDepartmentName,
)

router = APIRouter(
    prefix="/departments",
    tags=["departments"],
    dependencies=[Depends(require_roles("CEO", "HR"))],
)


def _service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DepartmentNotFound):
        return HTTPException(status_code=404, detail="Department not found")
    if isinstance(exc, DuplicateDepartmentName):
        return HTTPException(status_code=409, detail="Department name already exists")
    return HTTPException(status_code=500, detail="Unable to save department")


@router.post("/", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db)):
    try:
        return DepartmentService(db).create(payload)
    except (DuplicateDepartmentName, DepartmentPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.get("/", response_model=DepartmentListResponse)
def list_departments(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    db: Session = Depends(get_db),
):
    try:
        items, total = DepartmentService(db).list(
            skip=skip, limit=limit, search=search, is_active=is_active
        )
    except DepartmentPersistenceError as exc:
        raise _service_error(exc) from exc
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.get("/{department_id}", response_model=DepartmentResponse)
def get_department(department_id: int, db: Session = Depends(get_db)):
    try:
        return DepartmentService(db).get(department_id)
    except (DepartmentNotFound, DepartmentPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.put("/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: int, payload: DepartmentUpdate, db: Session = Depends(get_db)
):
    try:
        return DepartmentService(db).update(department_id, payload)
    except (DepartmentNotFound, DuplicateDepartmentName, DepartmentPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.patch("/{department_id}/deactivate", response_model=DepartmentResponse)
def deactivate_department(department_id: int, db: Session = Depends(get_db)):
    try:
        return DepartmentService(db).deactivate(department_id)
    except (DepartmentNotFound, DepartmentPersistenceError) as exc:
        raise _service_error(exc) from exc


@router.patch("/{department_id}/activate", response_model=DepartmentResponse)
def activate_department(department_id: int, db: Session = Depends(get_db)):
    try:
        return DepartmentService(db).activate(department_id)
    except (DepartmentNotFound, DepartmentPersistenceError) as exc:
        raise _service_error(exc) from exc
