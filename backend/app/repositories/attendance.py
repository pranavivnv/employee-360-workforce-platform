from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.attendance import Attendance
from app.models.department import Department
from app.models.employee import Employee
from app.models.audit_log import AuditLog
from app.repositories.employee import EmployeeRepository


class AttendanceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, attendance_id: int, *, scope: str = "all", scope_employee_id: int | None = None) -> Attendance | None:
        statement = (
            select(Attendance)
            .options(
                joinedload(Attendance.employee).joinedload(Employee.department),
                joinedload(Attendance.employee).joinedload(Employee.designation),
            )
            .where(Attendance.attendance_id == attendance_id, *self._scope_filters(scope, scope_employee_id))
        )
        return self.session.scalar(statement)

    def employee(self, employee_id: int) -> Employee | None:
        return self.session.get(Employee, employee_id)

    def duplicate(
        self, employee_id: int, attendance_date: date, *, exclude_id: int | None = None
    ) -> bool:
        statement = select(Attendance.attendance_id).where(
            Attendance.employee_id == employee_id,
            Attendance.attendance_date == attendance_date,
        )
        if exclude_id is not None:
            statement = statement.where(Attendance.attendance_id != exclude_id)
        return self.session.scalar(statement) is not None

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
        scope: str = "all",
        scope_employee_id: int | None = None,
    ) -> tuple[list[Attendance], int]:
        filters = self._filters(
            employee_id=employee_id,
            department_id=department_id,
            attendance_date=attendance_date,
            start_date=start_date,
            end_date=end_date,
            status=status,
        )
        scope_filters = self._scope_filters(scope, scope_employee_id)
        filters.extend(scope_filters)
        statement = select(Attendance).options(
            joinedload(Attendance.employee).joinedload(Employee.department),
            joinedload(Attendance.employee).joinedload(Employee.designation),
        )
        count_statement = select(func.count()).select_from(Attendance)
        if department_id is not None or scope_filters:
            statement = statement.join(Attendance.employee)
            count_statement = count_statement.join(Employee, Attendance.employee_id == Employee.employee_id)
        statement = statement.where(*filters).order_by(
            Attendance.attendance_date.desc(), Attendance.attendance_id.desc()
        )
        count_statement = count_statement.where(*filters)
        total = self.session.scalar(count_statement) or 0
        items = list(self.session.scalars(statement.offset(skip).limit(limit)).unique())
        return items, total

    def summary(
        self,
        *,
        attendance_date: date,
        department_id: int | None,
        status: str | None,
        scope: str = "all",
        scope_employee_id: int | None = None,
    ) -> dict[str, int]:
        statement = select(Attendance.status, func.count()).where(
            Attendance.attendance_date == attendance_date
        )
        scope_filters = self._scope_filters(scope, scope_employee_id)
        if department_id is not None or scope_filters:
            statement = statement.join(Employee, Attendance.employee_id == Employee.employee_id)
        statement = statement.where(*scope_filters)
        if department_id is not None:
            statement = statement.where(Employee.department_id == department_id)
        if status is not None:
            statement = statement.where(Attendance.status == status)
        statement = statement.group_by(Attendance.status)
        return {name: count for name, count in self.session.execute(statement)}

    def employee_in_scope(self, employee_id: int, *, scope: str, scope_employee_id: int | None) -> bool:
        filters = [Employee.employee_id == employee_id]
        filters.extend(self._employee_scope_filters(scope, scope_employee_id))
        return self.session.scalar(select(Employee.employee_id).where(*filters)) is not None

    @staticmethod
    def _employee_scope_filters(scope: str, scope_employee_id: int | None):
        if scope == "all":
            return []
        if scope_employee_id is None:
            return [Employee.employee_id == -1]
        if scope == "self":
            return [Employee.employee_id == scope_employee_id]
        if scope == "reports":
            return [Employee.employee_id.in_(EmployeeRepository.report_ids_statement(scope_employee_id))]
        raise ValueError("Unsupported employee access scope")

    @classmethod
    def _scope_filters(cls, scope: str, scope_employee_id: int | None):
        if scope == "all":
            return []
        return [Attendance.employee_id.in_(select(Employee.employee_id).where(*cls._employee_scope_filters(scope, scope_employee_id)))]

    def add_audit(self, audit: AuditLog) -> None:
        self.session.add(audit)

    @staticmethod
    def _filters(
        *,
        employee_id: int | None,
        department_id: int | None,
        attendance_date: date | None,
        start_date: date | None,
        end_date: date | None,
        status: str | None,
    ):
        filters = []
        if employee_id is not None:
            filters.append(Attendance.employee_id == employee_id)
        if department_id is not None:
            filters.append(Employee.department_id == department_id)
        if attendance_date is not None:
            filters.append(Attendance.attendance_date == attendance_date)
        if start_date is not None:
            filters.append(Attendance.attendance_date >= start_date)
        if end_date is not None:
            filters.append(Attendance.attendance_date <= end_date)
        if status is not None:
            filters.append(Attendance.status == status)
        return filters

    def add(self, attendance: Attendance) -> Attendance:
        self.session.add(attendance)
        self.session.flush()
        return attendance

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
