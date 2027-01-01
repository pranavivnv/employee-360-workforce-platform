from datetime import datetime, timezone
from typing import Callable, TypeVar

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.designation import Designation
from app.repositories.designation import DesignationRepository
from app.schemas.designation import DesignationCreate, DesignationUpdate

T = TypeVar("T")


class DesignationNotFound(Exception):
    pass


class DepartmentNotFound(Exception):
    pass


class DepartmentInactive(Exception):
    pass


class DuplicateDesignationName(Exception):
    pass


class DesignationPersistenceError(Exception):
    pass


class DesignationService:
    def __init__(self, session: Session) -> None:
        self.repository = DesignationRepository(session)

    def create(self, payload: DesignationCreate) -> Designation:
        self._validate_department(payload.department_id)
        self._validate_unique_name(payload.designation_name, payload.department_id)
        designation = Designation(
            designation_name=payload.designation_name,
            department_id=payload.department_id,
            description=payload.description,
            is_active=True,
        )
        return self._save(lambda: self.repository.add(designation))

    def list(
        self,
        *,
        skip: int,
        limit: int,
        search: str | None,
        department_id: int | None,
        is_active: bool | None,
    ) -> tuple[list[Designation], int]:
        return self._read(
            lambda: self.repository.list(
                skip=skip,
                limit=limit,
                search=search,
                department_id=department_id,
                is_active=is_active,
            )
        )

    def get(self, designation_id: int) -> Designation:
        designation = self._read(lambda: self.repository.get(designation_id))
        if designation is None:
            raise DesignationNotFound
        return designation

    def update(self, designation_id: int, payload: DesignationUpdate) -> Designation:
        designation = self.get(designation_id)
        self._validate_department(payload.department_id)
        duplicate = self._get_duplicate(payload.designation_name, payload.department_id)
        if duplicate and duplicate.designation_id != designation_id:
            raise DuplicateDesignationName
        designation.designation_name = payload.designation_name
        designation.department_id = payload.department_id
        designation.description = payload.description
        designation.updated_at = datetime.now(timezone.utc)
        return self._save(lambda: designation)

    def deactivate(self, designation_id: int) -> Designation:
        designation = self.get(designation_id)
        if designation.is_active:
            designation.is_active = False
            return self._save(lambda: designation)
        return designation

    def activate(self, designation_id: int) -> Designation:
        designation = self.get(designation_id)
        if designation.is_active:
            return designation
        if designation.department_id is not None:
            department_is_active = self._read(
                lambda: self.repository.department_is_active(designation.department_id)
            )
            if not department_is_active:
                raise DepartmentInactive
        designation.is_active = True
        designation.updated_at = datetime.now(timezone.utc)
        return self._save(lambda: designation)

    def _validate_department(self, department_id: int | None) -> None:
        if department_id is not None and not self._read(
            lambda: self.repository.department_exists(department_id)
        ):
            raise DepartmentNotFound

    def _validate_unique_name(self, designation_name: str, department_id: int | None) -> None:
        if department_id is not None and self._get_duplicate(designation_name, department_id):
            raise DuplicateDesignationName

    def _get_duplicate(self, designation_name: str, department_id: int | None):
        if department_id is None:
            return None
        return self._read(
            lambda: self.repository.get_by_name_and_department(
                designation_name, department_id
            )
        )

    def _save(self, operation: Callable[[], T]) -> T:
        try:
            result = operation()
            self.repository.commit()
            self.repository.session.refresh(result)
            return result
        except IntegrityError as exc:
            self.repository.rollback()
            if "uq_designation_department" in str(exc.orig):
                raise DuplicateDesignationName from exc
            raise DesignationPersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise DesignationPersistenceError from exc

    @staticmethod
    def _read(operation: Callable[[], T]) -> T:
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise DesignationPersistenceError from exc
