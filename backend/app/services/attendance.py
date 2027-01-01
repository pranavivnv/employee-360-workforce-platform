from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable, TypeVar

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.api.dependencies import AuthenticatedPrincipal
from app.repositories.attendance import AttendanceRepository
from app.schemas.attendance import (
    AttendanceCreate,
    AttendanceUpdate,
    validate_attendance_times,
)

T = TypeVar("T")
ATTENDANCE_STATUSES = ("Present", "Absent", "Half-day", "Work-from-home")


class AttendanceNotFound(Exception):
    pass


class EmployeeNotFound(Exception):
    pass


class InactiveEmployee(Exception):
    pass


class DuplicateAttendance(Exception):
    pass


class AttendanceInvalid(Exception):
    pass


class AttendancePersistenceError(Exception):
    pass


class AttendanceAccessDenied(Exception):
    pass


class AttendanceService:
    def __init__(self, session: Session) -> None:
        self.repository = AttendanceRepository(session)

    def create(self, payload: AttendanceCreate, principal: AuthenticatedPrincipal) -> dict:
        self._require_admin(principal)
        employee = self._read(lambda: self.repository.employee(payload.employee_id))
        if employee is None:
            raise EmployeeNotFound
        if employee.employment_status != "Active":
            raise InactiveEmployee
        if self._read(
            lambda: self.repository.duplicate(payload.employee_id, payload.attendance_date)
        ):
            raise DuplicateAttendance
        record = Attendance(
            employee_id=payload.employee_id,
            attendance_date=payload.attendance_date,
            check_in=payload.check_in,
            check_out=payload.check_out,
            status=payload.status,
            remarks=payload.remarks,
        )
        try:
            self.repository.add(record)
            self.repository.add_audit(AuditLog(user_id=principal.user_id, action="ATTENDANCE_CREATED", entity_type="attendance", entity_id=str(record.attendance_id), details={"employee_id": record.employee_id, "attendance_date": record.attendance_date.isoformat(), "status": record.status}))
            self.repository.commit()
            self.repository.session.refresh(record)
        except IntegrityError as exc:
            self.repository.rollback()
            detail = str(exc.orig).lower()
            if "uq_employee_attendance_date" in detail or "attendance.employee_id, attendance.attendance_date" in detail:
                raise DuplicateAttendance from exc
            raise AttendancePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise AttendancePersistenceError from exc
        return self._response(self._get(record.attendance_id, principal))

    def list(
        self,
        *,
        skip: int,
        limit: int,
        employee_id: int | None = None,
        department_id: int | None = None,
        attendance_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        status: str | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[list[dict], int]:
        self._validate_date_range(start_date, end_date)
        records, total = self._read(
            lambda: self.repository.list(
                skip=skip,
                limit=limit,
                employee_id=employee_id,
                department_id=department_id,
                attendance_date=attendance_date,
                start_date=start_date,
                end_date=end_date,
                status=status,
                scope=self._scope(principal)[0], scope_employee_id=self._scope(principal)[1],
            )
        )
        return [self._response(record) for record in records], total

    def get(self, attendance_id: int, principal: AuthenticatedPrincipal) -> dict:
        return self._response(self._get(attendance_id, principal))

    def update(self, attendance_id: int, payload: AttendanceUpdate, principal: AuthenticatedPrincipal) -> dict:
        self._require_admin(principal)
        record = self._get(attendance_id, principal)
        changes = payload.model_dump(exclude_unset=True)
        before = {key: (getattr(record, key).isoformat() if isinstance(getattr(record, key), (date, datetime)) else getattr(record, key)) for key in changes}
        for field in ("attendance_date", "status"):
            if field in changes and changes[field] is None:
                raise AttendanceInvalid(f"{field} cannot be null")
        new_date = changes.get("attendance_date", record.attendance_date)
        new_status = changes.get("status", record.status)
        new_check_in = changes.get("check_in", record.check_in)
        new_check_out = changes.get("check_out", record.check_out)
        try:
            validate_attendance_times(new_status, new_check_in, new_check_out)
        except ValueError as exc:
            raise AttendanceInvalid(str(exc)) from exc
        if new_date != record.attendance_date and self._read(
            lambda: self.repository.duplicate(
                record.employee_id, new_date, exclude_id=attendance_id
            )
        ):
            raise DuplicateAttendance
        for field, value in changes.items():
            setattr(record, field, value)
        record.updated_at = datetime.now(timezone.utc)
        try:
            audited_changes = {
                key: {"before": before[key], "after": (value.isoformat() if isinstance(value, (date, datetime)) else value)}
                for key, value in changes.items()
                if key != "remarks"
            }
            self.repository.add_audit(AuditLog(user_id=principal.user_id, action="ATTENDANCE_UPDATED", entity_type="attendance", entity_id=str(record.attendance_id), details={"changes": audited_changes}))
            self.repository.session.flush()
            self.repository.commit()
            self.repository.session.refresh(record)
        except IntegrityError as exc:
            self.repository.rollback()
            if self._is_attendance_date_conflict(exc):
                raise DuplicateAttendance from exc
            raise AttendancePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise AttendancePersistenceError from exc
        return self._response(self._get(attendance_id, principal))

    def employee_history(
        self,
        employee_id: int,
        *,
        skip: int,
        limit: int,
        start_date: date | None,
        end_date: date | None,
        status: str | None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[list[dict], int]:
        scope, scope_employee_id = self._scope(principal)
        if not self._read(lambda: self.repository.employee_in_scope(employee_id, scope=scope, scope_employee_id=scope_employee_id)):
            raise EmployeeNotFound
        return self.list(
            skip=skip,
            limit=limit,
            employee_id=employee_id,
            start_date=start_date,
            end_date=end_date,
            status=status,
            principal=principal,
        )

    def date_records(
        self,
        attendance_date: date,
        *,
        skip: int,
        limit: int,
        department_id: int | None,
        status: str | None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[list[dict], int]:
        return self.list(
            skip=skip,
            limit=limit,
            attendance_date=attendance_date,
            department_id=department_id,
            status=status,
            principal=principal,
        )

    def summary(
        self,
        *,
        attendance_date: date,
        department_id: int | None,
        status: str | None,
        principal: AuthenticatedPrincipal,
    ) -> dict:
        scope, scope_employee_id = self._scope(principal)
        counts = self._read(
            lambda: self.repository.summary(
                attendance_date=attendance_date,
                department_id=department_id,
                status=status,
                scope=scope, scope_employee_id=scope_employee_id,
            )
        )
        complete_counts = {
            name: counts.get(name, 0) if status is None or status == name else 0
            for name in ATTENDANCE_STATUSES
        }
        return {
            "attendance_date": attendance_date,
            "department_id": department_id,
            "status_filter": status,
            "counts": complete_counts,
            "total": sum(complete_counts.values()),
        }

    def _get(self, attendance_id: int, principal: AuthenticatedPrincipal) -> Attendance:
        scope, scope_employee_id = self._scope(principal)
        record = self._read(lambda: self.repository.get(attendance_id, scope=scope, scope_employee_id=scope_employee_id))
        if record is None:
            raise AttendanceNotFound
        return record

    @staticmethod
    def _scope(principal: AuthenticatedPrincipal) -> tuple[str, int | None]:
        roles = principal.role_names
        if roles.intersection({"CEO", "HR"}):
            return "all", None
        if "EMPLOYEE" in roles:
            if principal.employee_id is None:
                raise AttendanceAccessDenied
            return "self", principal.employee_id
        if "MANAGER" in roles:
            if principal.employee_id is None:
                raise AttendanceAccessDenied
            return "reports", principal.employee_id
        raise AttendanceAccessDenied

    @staticmethod
    def _require_admin(principal: AuthenticatedPrincipal) -> None:
        if not principal.role_names.intersection({"CEO", "HR"}):
            raise AttendanceAccessDenied

    @staticmethod
    def _is_attendance_date_conflict(exc: IntegrityError) -> bool:
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name == "uq_employee_attendance_date":
            return True
        detail = str(exc.orig).lower()
        return (
            'unique constraint "uq_employee_attendance_date"' in detail
            or "unique constraint failed: attendance.employee_id, attendance.attendance_date" in detail
        )

    @staticmethod
    def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise AttendanceInvalid("start_date cannot be later than end_date")

    @staticmethod
    def _response(record: Attendance) -> dict:
        employee = record.employee
        return {
            "attendance_id": record.attendance_id,
            "employee_id": record.employee_id,
            "attendance_date": record.attendance_date,
            "check_in": record.check_in,
            "check_out": record.check_out,
            "status": record.status,
            "remarks": record.remarks,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "employee": {
                "employee_id": employee.employee_id,
                "employee_code": employee.employee_code,
                "first_name": employee.first_name,
                "last_name": employee.last_name,
                "department_id": employee.department_id,
                "department_name": employee.department.department_name,
                "designation_id": employee.designation_id,
                "designation_name": employee.designation.designation_name,
                "employment_status": employee.employment_status,
            },
        }

    def _save(self, operation: Callable[[], T]) -> T:
        try:
            result = operation()
            self.repository.commit()
            self.repository.session.refresh(result)
            return result
        except IntegrityError as exc:
            self.repository.rollback()
            detail = str(exc.orig).lower()
            if (
                "uq_employee_attendance_date" in detail
                or "attendance.employee_id, attendance.attendance_date" in detail
            ):
                raise DuplicateAttendance from exc
            raise AttendancePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise AttendancePersistenceError from exc

    @staticmethod
    def _read(operation: Callable[[], T]) -> T:
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise AttendancePersistenceError from exc
