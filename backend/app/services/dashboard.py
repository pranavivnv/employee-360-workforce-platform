from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal
from app.repositories.dashboard import DashboardRepository


BUSINESS_TIMEZONE = "Asia/Kolkata"
_BUSINESS_ZONE = ZoneInfo(BUSINESS_TIMEZONE)
EMPLOYMENT_STATUSES = ("active", "inactive", "resigned", "terminated")
ATTENDANCE_STATUSES = (
    ("Present", "present"),
    ("Absent", "absent"),
    ("Half-day", "half_day"),
    ("Work-from-home", "work_from_home"),
)
LEAVE_EVENT_ACTIONS = (
    ("LEAVE_REQUEST_CREATED", "submitted"),
    ("LEAVE_REQUEST_APPROVED", "approved"),
    ("LEAVE_REQUEST_REJECTED", "rejected"),
    ("LEAVE_REQUEST_CANCELLED", "cancelled"),
)
MAX_TREND_DAYS = 365


class DashboardAccessDenied(Exception):
    pass


class DashboardInvalid(Exception):
    pass


class DashboardPersistenceError(Exception):
    pass


def business_date(now: datetime | None = None) -> date:
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("Dashboard clock must return a timezone-aware datetime")
    return current.astimezone(_BUSINESS_ZONE).date()


class DashboardService:
    def __init__(self, session: Session) -> None:
        self.repository = DashboardRepository(session)

    def summary(self, principal: AuthenticatedPrincipal) -> dict:
        self._authorize(principal)
        attendance_date = business_date()
        row = self._read(lambda: self.repository.summary(attendance_date))
        employee_metrics = {
            "total": row["employee_total"],
            **{status: row[f"employee_{status}"] for status in EMPLOYMENT_STATUSES},
        }
        return {
            "attendance_date": attendance_date,
            "employees": employee_metrics,
            "organization": {
                "departments_total": row["departments_total"],
                "designations_total": row["designations_total"],
            },
            "attendance": {
                "present": row["attendance_Present"],
                "absent": row["attendance_Absent"],
                "half_day": row["attendance_Half-day"],
                "work_from_home": row["attendance_Work-from-home"],
                "recorded_total": sum(row[f"attendance_{status}"] for status, _ in ATTENDANCE_STATUSES),
            },
            "leave_requests": {
                "pending": row["leave_pending"],
                "approved": row["leave_approved"],
                "rejected": row["leave_rejected"],
            },
        }

    def distributions(self, principal: AuthenticatedPrincipal) -> dict:
        self._authorize(principal)
        departments, designations = self._read(
            lambda: (self.repository.by_department(), self.repository.by_designation())
        )
        return {
            "by_department": [self._distribution_item(row, "department") for row in departments],
            "by_designation": [self._distribution_item(row, "designation") for row in designations],
        }

    def trends(
        self,
        *,
        start_date: date,
        end_date: date,
        principal: AuthenticatedPrincipal,
    ) -> dict:
        self._authorize(principal)
        self._validate_range(start_date, end_date)
        attendance_rows, event_rows = self._read(
            lambda: (
                self.repository.attendance_trend(start_date, end_date),
                self.repository.leave_event_trend(start_date, end_date),
            )
        )
        attendance_by_day: dict[date, dict[str, int]] = {}
        attendance_names = dict(ATTENDANCE_STATUSES)
        for row in attendance_rows:
            attendance_by_day.setdefault(row["trend_date"], {})[
                attendance_names[row["status"]]
            ] = row["record_count"]

        event_names = dict(LEAVE_EVENT_ACTIONS)
        events_by_day: dict[date, dict[str, int]] = {}
        for row in event_rows:
            events_by_day.setdefault(row["trend_date"], {})[
                event_names[row["action"]]
            ] = row["event_count"]

        attendance = []
        leave_events = []
        for offset in range((end_date - start_date).days + 1):
            current_date = start_date + timedelta(days=offset)
            day_attendance = attendance_by_day.get(current_date, {})
            attendance_point = {
                "date": current_date,
                **{
                    response_name: day_attendance.get(response_name, 0)
                    for _db_name, response_name in ATTENDANCE_STATUSES
                },
            }
            attendance_point["recorded_total"] = sum(
                attendance_point[name]
                for _db_name, name in ATTENDANCE_STATUSES
            )
            attendance.append(attendance_point)
            day_events = events_by_day.get(current_date, {})
            leave_events.append(
                {
                    "date": current_date,
                    **{response_name: day_events.get(response_name, 0) for _, response_name in LEAVE_EVENT_ACTIONS},
                }
            )
        return {
            "start_date": start_date,
            "end_date": end_date,
            "attendance": attendance,
            "leave_request_events": leave_events,
        }

    @staticmethod
    def _distribution_item(row: dict, kind: str) -> dict:
        item = {
            "employee_count": row["employee_count"],
            "status_breakdown": {
                status: row[f"{status}_count"] for status in EMPLOYMENT_STATUSES
            },
        }
        if kind == "department":
            item.update(
                department_id=row["department_id"],
                department_name=row["department_name"],
            )
        else:
            item.update(
                designation_id=row["designation_id"],
                designation_name=row["designation_name"],
                department_id=row["department_id"],
            )
        return item

    @staticmethod
    def _validate_range(start_date: date, end_date: date) -> None:
        if start_date > end_date:
            raise DashboardInvalid("start_date cannot be later than end_date")
        if (end_date - start_date).days + 1 > MAX_TREND_DAYS:
            raise DashboardInvalid("date range cannot exceed 365 calendar days")

    @staticmethod
    def _authorize(principal: AuthenticatedPrincipal) -> None:
        if not principal.role_names.intersection({"CEO", "HR"}):
            raise DashboardAccessDenied

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise DashboardPersistenceError from exc
