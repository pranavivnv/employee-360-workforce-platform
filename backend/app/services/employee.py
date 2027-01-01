from datetime import datetime, timezone
from typing import Callable, TypeVar

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal
from app.models.employee import Employee
from app.repositories.employee import EmployeeRepository
from app.schemas.employee import EmployeeCreate, EmployeeUpdate

T = TypeVar("T")


class EmployeeNotFound(Exception):
    pass


class RelatedRecordInvalid(Exception):
    pass


class RelationshipConflict(Exception):
    pass


class DuplicateEmployeeCode(Exception):
    pass


class DuplicateEmployeeEmail(Exception):
    pass


class ActiveReportsConflict(Exception):
    pass


class EmployeePersistenceError(Exception):
    pass


class EmployeeAccessDenied(Exception):
    pass


class EmployeeService:
    def __init__(self, session: Session) -> None:
        self.repository = EmployeeRepository(session)

    def create(self, payload: EmployeeCreate, principal: AuthenticatedPrincipal) -> dict:
        self._require_admin(principal)
        self._validate_unique_values(payload.employee_code, payload.email)
        department, designation, manager = self._validate_relationships(
            department_id=payload.department_id,
            designation_id=payload.designation_id,
            manager_id=payload.manager_id,
        )
        employee = Employee(
            employee_code=payload.employee_code,
            first_name=payload.first_name,
            last_name=payload.last_name,
            email=payload.email,
            phone=payload.phone,
            department_id=department.department_id,
            designation_id=designation.designation_id,
            manager_id=manager.employee_id if manager else None,
            date_of_joining=payload.date_of_joining,
            employment_type=payload.employment_type,
            location=payload.location,
        )
        if manager is not None:
            employee.manager = manager
        self._save(lambda: self.repository.add(employee))
        return self._to_response(self._load_employee(employee.employee_id), principal)

    def list(
        self,
        *,
        skip: int,
        limit: int,
        search: str | None,
        department_id: int | None,
        designation_id: int | None,
        manager_id: int | None,
        employment_type: str | None,
        employment_status: str | None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[list[dict], int]:
        scope, scope_employee_id = self._scope(principal)
        employees, total = self._read(
            lambda: self.repository.list(
                skip=skip,
                limit=limit,
                search=search,
                department_id=department_id,
                designation_id=designation_id,
                manager_id=manager_id,
                employment_type=employment_type,
                employment_status=employment_status,
                scope=scope,
                scope_employee_id=scope_employee_id,
            )
        )
        return [self._to_response(employee, principal) for employee in employees], total

    def get(self, employee_id: int, principal: AuthenticatedPrincipal) -> dict:
        return self._to_response(self._get(employee_id, principal), principal)

    def update(
        self, employee_id: int, payload: EmployeeUpdate, principal: AuthenticatedPrincipal
    ) -> dict:
        scope, _scope_employee_id = self._scope(principal)
        employee = self._get(employee_id, principal)
        allowed_fields = self._update_fields(principal, scope)
        changes = payload.model_dump(exclude_unset=True)
        if not changes or not set(payload.model_fields_set).issubset(allowed_fields):
            raise EmployeeAccessDenied
        for required in (
            "employee_code",
            "first_name",
            "email",
            "department_id",
            "designation_id",
            "date_of_joining",
            "employment_type",
        ):
            if required in changes and changes[required] is None:
                raise RelatedRecordInvalid(f"{required} cannot be null")

        new_code = changes.get("employee_code", employee.employee_code)
        new_email = changes.get("email", employee.email)
        if new_code != employee.employee_code or new_email.lower() != employee.email.lower():
            self._validate_unique_values(new_code, new_email, exclude_id=employee_id)

        department_id = changes.get("department_id", employee.department_id)
        designation_id = changes.get("designation_id", employee.designation_id)
        manager_id = changes.get("manager_id", employee.manager_id)
        department, designation, manager = self._validate_relationships(
            department_id=department_id,
            designation_id=designation_id,
            manager_id=manager_id,
            employee_id=employee_id,
        )
        for field, value in changes.items():
            setattr(employee, field, value)
        employee.department_id = department.department_id
        employee.designation_id = designation.designation_id
        employee.manager_id = manager.employee_id if manager else None
        self.repository.session.expire(employee, ["department", "designation", "manager"])
        employee.updated_at = datetime.now(timezone.utc)
        self._save(lambda: employee)
        return self._to_response(self._get(employee_id, principal), principal)

    def deactivate(self, employee_id: int, principal: AuthenticatedPrincipal) -> dict:
        self._require_admin(principal)
        employee = self._get(employee_id, principal)
        if employee.employment_status != "Active":
            return self._to_response(employee, principal)
        if self._read(lambda: self.repository.has_active_reports(employee_id)):
            raise ActiveReportsConflict
        employee.employment_status = "Inactive"
        employee.updated_at = datetime.now(timezone.utc)
        self._save(lambda: employee)
        return self._to_response(self._get(employee_id, principal), principal)

    def activate(self, employee_id: int, principal: AuthenticatedPrincipal) -> dict:
        self._require_admin(principal)
        employee = self._get(employee_id, principal)
        if employee.employment_status == "Active":
            return self._to_response(employee, principal)
        try:
            self._validate_relationships(
                department_id=employee.department_id,
                designation_id=employee.designation_id,
                manager_id=employee.manager_id,
                employee_id=employee_id,
                conflict=True,
            )
        except RelatedRecordInvalid as exc:
            raise RelationshipConflict(str(exc)) from exc
        employee.employment_status = "Active"
        employee.updated_at = datetime.now(timezone.utc)
        self._save(lambda: employee)
        return self._to_response(self._get(employee_id, principal), principal)

    def _get(self, employee_id: int, principal: AuthenticatedPrincipal) -> Employee:
        scope, scope_employee_id = self._scope(principal)
        employee = self._read(
            lambda: self.repository.get_scoped(
                employee_id,
                scope=scope,
                scope_employee_id=scope_employee_id,
            )
        )
        if employee is None:
            raise EmployeeNotFound
        return employee

    def _load_employee(self, employee_id: int) -> Employee:
        employee = self._read(
            lambda: self.repository.get(employee_id, with_relations=True)
        )
        if employee is None:
            raise EmployeeNotFound
        return employee

    @staticmethod
    def _require_admin(principal: AuthenticatedPrincipal) -> None:
        if not principal.role_names.intersection({"CEO", "HR"}):
            raise EmployeeAccessDenied

    @staticmethod
    def _scope(principal: AuthenticatedPrincipal) -> tuple[str, int | None]:
        roles = principal.role_names
        if roles.intersection({"CEO", "HR"}):
            return "all", None
        if "EMPLOYEE" in roles:
            if principal.employee_id is None:
                raise EmployeeAccessDenied
            return "self", principal.employee_id
        if "MANAGER" in roles:
            if principal.employee_id is None:
                raise EmployeeAccessDenied
            return "reports", principal.employee_id
        raise EmployeeAccessDenied

    @staticmethod
    def _update_fields(principal: AuthenticatedPrincipal, scope: str) -> set[str]:
        if scope == "all":
            return set(EmployeeUpdate.model_fields)
        if scope == "reports":
            return {"phone"}
        if "EMPLOYEE" in principal.role_names:
            return {"first_name", "last_name", "email", "phone"}
        raise EmployeeAccessDenied

    def _validate_unique_values(
        self, employee_code: str, email: str, *, exclude_id: int | None = None
    ) -> None:
        code_match = self._read(
            lambda: self.repository.get_by_code(employee_code, exclude_id=exclude_id)
        )
        if code_match is not None:
            raise DuplicateEmployeeCode
        email_match = self._read(
            lambda: self.repository.get_by_email(email, exclude_id=exclude_id)
        )
        if email_match is not None:
            raise DuplicateEmployeeEmail

    def _validate_relationships(
        self,
        *,
        department_id: int,
        designation_id: int,
        manager_id: int | None,
        employee_id: int | None = None,
        conflict: bool = False,
    ):
        department = self._read(lambda: self.repository.get_department(department_id))
        designation = self._read(lambda: self.repository.get_designation(designation_id))
        if department is None or not department.is_active:
            self._invalid_relationship("Department does not exist or is inactive", conflict)
        if designation is None or not designation.is_active:
            self._invalid_relationship("Designation does not exist or is inactive", conflict)
        if designation.department_id != department_id:
            self._invalid_relationship("Designation does not belong to the selected department", conflict)

        manager = None
        if manager_id is not None:
            if employee_id is not None and manager_id == employee_id:
                self._invalid_relationship("Employee cannot be their own manager", conflict)
            manager = self._read(lambda: self.repository.get(manager_id))
            if manager is None or manager.employment_status != "Active":
                self._invalid_relationship("Manager does not exist or is inactive", conflict)
            if employee_id is not None and self._read(
                lambda: self.repository.manager_chain_contains(manager_id, employee_id)
            ):
                self._invalid_relationship("Manager assignment would create a reporting cycle", conflict)
        return department, designation, manager

    @staticmethod
    def _invalid_relationship(detail: str, conflict: bool) -> None:
        if conflict:
            raise RelationshipConflict(detail)
        raise RelatedRecordInvalid(detail)

    @staticmethod
    def _to_response(employee: Employee, principal: AuthenticatedPrincipal) -> dict:
        can_view_manager_profile = bool(principal.role_names.intersection({"CEO", "HR"}))
        manager = employee.manager if can_view_manager_profile else None
        return {
            "employee_id": employee.employee_id,
            "employee_code": employee.employee_code,
            "first_name": employee.first_name,
            "last_name": employee.last_name,
            "email": employee.email,
            "phone": employee.phone,
            "department_id": employee.department_id,
            "department_name": employee.department.department_name,
            "designation_id": employee.designation_id,
            "designation_name": employee.designation.designation_name,
            "manager_id": employee.manager_id,
            "manager": (
                {
                    "employee_id": manager.employee_id,
                    "employee_code": manager.employee_code,
                    "first_name": manager.first_name,
                    "last_name": manager.last_name,
                    "email": manager.email,
                }
                if manager
                else None
            ),
            "date_of_joining": employee.date_of_joining,
            "employment_type": employee.employment_type,
            "employment_status": employee.employment_status,
            "location": employee.location,
            "created_at": employee.created_at,
            "updated_at": employee.updated_at,
        }

    def _save(self, operation: Callable[[], T]) -> T:
        try:
            result = operation()
            self.repository.commit()
            self.repository.session.refresh(result)
            return result
        except IntegrityError as exc:
            self.repository.rollback()
            detail = str(exc.orig)
            if "employee_code" in detail or "employees_employee_code_key" in detail:
                raise DuplicateEmployeeCode from exc
            if "email" in detail or "idx_employees_email_lower" in detail or "uq_employees_email" in detail:
                raise DuplicateEmployeeEmail from exc
            raise EmployeePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise EmployeePersistenceError from exc

    @staticmethod
    def _read(operation: Callable[[], T]) -> T:
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise EmployeePersistenceError from exc
