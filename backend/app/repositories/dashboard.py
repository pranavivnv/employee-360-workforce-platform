from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session

from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.designation import Designation
from app.models.employee import Employee
from app.models.leave_request import LeaveRequest


BUSINESS_TIMEZONE = "Asia/Kolkata"
_BUSINESS_ZONE = ZoneInfo(BUSINESS_TIMEZONE)
_EMPLOYMENT_STATUSES = ("Active", "Inactive", "Resigned", "Terminated")
_ATTENDANCE_STATUSES = ("Present", "Absent", "Half-day", "Work-from-home")
_LEAVE_ACTIONS = (
    "LEAVE_REQUEST_CREATED",
    "LEAVE_REQUEST_APPROVED",
    "LEAVE_REQUEST_REJECTED",
    "LEAVE_REQUEST_CANCELLED",
)


class DashboardRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def summary(self, attendance_date: date) -> dict[str, int]:
        # Scalar subqueries keep unrelated aggregates independent and provide one
        # PostgreSQL statement snapshot for the whole summary response.
        employee_total = select(func.count()).select_from(Employee).scalar_subquery()
        employee_counts = {
            status.lower(): (
                select(func.count())
                .select_from(Employee)
                .where(Employee.employment_status == status)
                .scalar_subquery()
            )
            for status in _EMPLOYMENT_STATUSES
        }
        attendance_counts = {
            status: (
                select(func.count())
                .select_from(Attendance)
                .where(
                    Attendance.attendance_date == attendance_date,
                    Attendance.status == status,
                )
                .scalar_subquery()
            )
            for status in _ATTENDANCE_STATUSES
        }
        leave_counts = {
            status.lower(): (
                select(func.count())
                .select_from(LeaveRequest)
                .where(LeaveRequest.status == status)
                .scalar_subquery()
            )
            for status in ("Pending", "Approved", "Rejected")
        }
        statement = select(
            employee_total.label("employee_total"),
            *(query.label(f"employee_{name}") for name, query in employee_counts.items()),
            select(func.count()).select_from(Department).scalar_subquery().label("departments_total"),
            select(func.count()).select_from(Designation).scalar_subquery().label("designations_total"),
            *(query.label(f"attendance_{status}") for status, query in attendance_counts.items()),
            *(query.label(f"leave_{name}") for name, query in leave_counts.items()),
        )
        row = self.session.execute(statement).mappings().one()
        return dict(row)

    def by_department(self) -> list[dict]:
        statement = (
            select(
                Department.department_id,
                Department.department_name,
                func.count(Employee.employee_id).label("employee_count"),
                *(
                    func.count(
                        case(
                            (Employee.employment_status == status, Employee.employee_id),
                            else_=None,
                        )
                    ).label(f"{status.lower()}_count")
                    for status in _EMPLOYMENT_STATUSES
                ),
            )
            .select_from(Department)
            .outerjoin(Employee, Employee.department_id == Department.department_id)
            .group_by(Department.department_id, Department.department_name)
            .order_by(Department.department_id)
        )
        return [dict(row) for row in self.session.execute(statement).mappings()]

    def by_designation(self) -> list[dict]:
        statement = (
            select(
                Designation.designation_id,
                Designation.designation_name,
                Designation.department_id,
                func.count(Employee.employee_id).label("employee_count"),
                *(
                    func.count(
                        case(
                            (Employee.employment_status == status, Employee.employee_id),
                            else_=None,
                        )
                    ).label(f"{status.lower()}_count")
                    for status in _EMPLOYMENT_STATUSES
                ),
            )
            .select_from(Designation)
            .outerjoin(Employee, Employee.designation_id == Designation.designation_id)
            .group_by(
                Designation.designation_id,
                Designation.designation_name,
                Designation.department_id,
            )
            .order_by(Designation.designation_id)
        )
        return [dict(row) for row in self.session.execute(statement).mappings()]

    def attendance_trend(self, start_date: date, end_date: date) -> list[dict]:
        statement = (
            select(
                Attendance.attendance_date.label("trend_date"),
                Attendance.status,
                func.count().label("record_count"),
            )
            .where(
                Attendance.attendance_date >= start_date,
                Attendance.attendance_date <= end_date,
            )
            .group_by(Attendance.attendance_date, Attendance.status)
            .order_by(Attendance.attendance_date, Attendance.status)
        )
        return [dict(row) for row in self.session.execute(statement).mappings()]

    def leave_event_trend(self, start_date: date, end_date: date) -> list[dict]:
        dialect = self.session.get_bind().dialect.name
        local_start = datetime.combine(start_date, time.min, tzinfo=_BUSINESS_ZONE)
        local_end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=_BUSINESS_ZONE)
        if dialect == "sqlite":
            # SQLite has no TIMESTAMPTZ type. SQLite test fixtures store these
            # event instants as UTC-naive values, so convert bounds to UTC-naive
            # and apply the fixed Asia/Kolkata offset in SQLite's date function.
            start_bound = local_start.astimezone(timezone.utc).replace(tzinfo=None)
            end_bound = local_end.astimezone(timezone.utc).replace(tzinfo=None)
            event_date = func.date(AuditLog.created_at, "+05:30")
            event_instant = func.julianday(AuditLog.created_at)
            start_instant = func.julianday(start_bound)
            end_instant = func.julianday(end_bound)
        else:
            start_bound = local_start
            end_bound = local_end
            event_date = cast(func.timezone(BUSINESS_TIMEZONE, AuditLog.created_at), Date)
            event_instant = AuditLog.created_at
            start_instant = start_bound
            end_instant = end_bound

        statement = (
            select(
                event_date.label("trend_date"),
                AuditLog.action,
                func.count().label("event_count"),
            )
            .where(
                AuditLog.entity_type == "leave_request",
                AuditLog.action.in_(_LEAVE_ACTIONS),
                event_instant >= start_instant,
                event_instant < end_instant,
            )
            .group_by(event_date, AuditLog.action)
            .order_by(event_date, AuditLog.action)
        )
        result = []
        for row in self.session.execute(statement).mappings():
            values = dict(row)
            if isinstance(values["trend_date"], str):
                values["trend_date"] = date.fromisoformat(values["trend_date"])
            result.append(values)
        return result
