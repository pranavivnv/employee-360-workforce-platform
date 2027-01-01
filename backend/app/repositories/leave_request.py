from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.employee import Employee
from app.models.leave_request import LeaveRequest
from app.models.leave_type import LeaveType
from app.models.user import User
from app.repositories.employee import EmployeeRepository
from app.models.audit_log import AuditLog


class LeaveRequestRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, request_id: int, *, lock: bool = False, scope: str = "all", scope_employee_id: int | None = None) -> LeaveRequest | None:
        query = select(LeaveRequest).where(LeaveRequest.leave_request_id == request_id, *self._scope_filters(scope, scope_employee_id))
        if lock:
            query = query.with_for_update()
        else:
            query = query.options(
                joinedload(LeaveRequest.employee), joinedload(LeaveRequest.leave_type)
            )
        return self.session.scalar(query)

    def employee(self, employee_id: int, *, lock: bool = False) -> Employee | None:
        if not lock:
            return self.session.get(Employee, employee_id)
        return self.session.scalar(
            select(Employee).where(Employee.employee_id == employee_id).with_for_update()
        )

    def leave_type(self, leave_type_id: int, *, lock: bool = False) -> LeaveType | None:
        if not lock:
            return self.session.get(LeaveType, leave_type_id)
        return self.session.scalar(
            select(LeaveType).where(LeaveType.leave_type_id == leave_type_id)
            .with_for_update().execution_options(populate_existing=True)
        )

    def reviewer(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def balance(self, employee_id: int, leave_type_id: int, year: int, *, lock: bool = False):
        from app.models.leave_balance import LeaveBalance
        query = select(LeaveBalance).where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_type_id == leave_type_id,
            LeaveBalance.calendar_year == year,
        )
        if lock:
            query = query.with_for_update()
        return self.session.scalar(query)

    def has_overlap(self, employee_id: int, start: date, end: date) -> bool:
        query = select(LeaveRequest.leave_request_id).where(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.status.in_(("Pending", "Approved")),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        ).limit(1)
        return self.session.scalar(query) is not None

    def list(
        self,
        *,
        skip: int,
        limit: int,
        employee_id: int | None = None,
        leave_type_id: int | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        calendar_year: int | None = None,
        scope: str = "all",
        scope_employee_id: int | None = None,
    ):
        filters = []
        filters.extend(self._scope_filters(scope, scope_employee_id))
        if employee_id is not None:
            filters.append(LeaveRequest.employee_id == employee_id)
        if leave_type_id is not None:
            filters.append(LeaveRequest.leave_type_id == leave_type_id)
        if status is not None:
            filters.append(LeaveRequest.status == status)
        if start_date is not None:
            filters.append(LeaveRequest.end_date >= start_date)
        if end_date is not None:
            filters.append(LeaveRequest.start_date <= end_date)
        if calendar_year is not None:
            filters.extend((
                LeaveRequest.start_date >= date(calendar_year, 1, 1),
                LeaveRequest.start_date <= date(calendar_year, 12, 31),
            ))
        query = select(LeaveRequest).options(
            joinedload(LeaveRequest.employee), joinedload(LeaveRequest.leave_type)
        ).where(*filters).order_by(LeaveRequest.created_at.desc(), LeaveRequest.leave_request_id.desc())
        count = select(func.count()).select_from(LeaveRequest).where(*filters)
        total = self.session.scalar(count) or 0
        return list(self.session.scalars(query.offset(skip).limit(limit))), total

    def employee_in_scope(self, employee_id: int, *, scope: str, scope_employee_id: int | None) -> bool:
        employee_filter = EmployeeRepository._scope_filter(scope, scope_employee_id)
        filters = [Employee.employee_id == employee_id]
        if employee_filter is not None:
            filters.append(employee_filter)
        return self.session.scalar(select(Employee.employee_id).where(*filters)) is not None

    def get_for_review(self, request_id: int, *, scope: str, scope_employee_id: int | None) -> LeaveRequest | None:
        filters = [LeaveRequest.leave_request_id == request_id]
        if scope == "reports":
            report_filter = EmployeeRepository._scope_filter(scope, scope_employee_id)
            filters.append(
                LeaveRequest.employee_id.in_(select(Employee.employee_id).where(report_filter))
                | (LeaveRequest.employee_id == scope_employee_id)
            )
        elif scope != "all":
            filters.extend(self._scope_filters(scope, scope_employee_id))
        query = select(LeaveRequest).where(*filters).with_for_update()
        return self.session.scalar(query)

    @staticmethod
    def _scope_filters(scope: str, scope_employee_id: int | None):
        employee_filter = EmployeeRepository._scope_filter(scope, scope_employee_id)
        if employee_filter is None:
            return []
        return [LeaveRequest.employee_id.in_(select(Employee.employee_id).where(employee_filter))]

    def add_audit(self, audit: AuditLog) -> None:
        self.session.add(audit)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
