from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.department import Department
from app.repositories.department import DepartmentRepository
from app.schemas.department import DepartmentCreate, DepartmentUpdate


class DepartmentNotFound(Exception):
    pass


class DuplicateDepartmentName(Exception):
    pass


class DepartmentPersistenceError(Exception):
    pass


class DepartmentService:
    def __init__(self, session: Session) -> None:
        self.repository = DepartmentRepository(session)

    def create(self, payload: DepartmentCreate) -> Department:
        if self._read(lambda: self.repository.get_by_name(payload.department_name)):
            raise DuplicateDepartmentName
        department = Department(
            department_name=payload.department_name,
            description=payload.description,
            is_active=True,
        )
        return self._save(lambda: self.repository.add(department))

    def list(
        self, *, skip: int, limit: int, search: str | None, is_active: bool | None
    ) -> tuple[list[Department], int]:
        return self._read(
            lambda: self.repository.list(
                skip=skip, limit=limit, search=search, is_active=is_active
            )
        )

    def get(self, department_id: int) -> Department:
        department = self._read(lambda: self.repository.get(department_id))
        if department is None:
            raise DepartmentNotFound
        return department

    def update(self, department_id: int, payload: DepartmentUpdate) -> Department:
        department = self.get(department_id)
        duplicate = self._read(lambda: self.repository.get_by_name(payload.department_name))
        if duplicate and duplicate.department_id != department_id:
            raise DuplicateDepartmentName
        department.department_name = payload.department_name
        department.description = payload.description
        department.updated_at = datetime.now(timezone.utc)
        return self._save(lambda: department)

    def deactivate(self, department_id: int) -> Department:
        department = self.get(department_id)
        if department.is_active:
            department.is_active = False
            return self._save(lambda: department)
        return department

    def activate(self, department_id: int) -> Department:
        department = self.get(department_id)
        if not department.is_active:
            department.is_active = True
            department.updated_at = datetime.now(timezone.utc)
            return self._save(lambda: department)
        return department

    def _save(self, operation):
        try:
            result = operation()
            self.repository.commit()
            self.repository.session.refresh(result)
            return result
        except IntegrityError as exc:
            self.repository.rollback()
            if "department_name" in str(exc.orig):
                raise DuplicateDepartmentName from exc
            raise DepartmentPersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise DepartmentPersistenceError from exc

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise DepartmentPersistenceError from exc
