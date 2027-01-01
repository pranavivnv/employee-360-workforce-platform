from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.employee import Employee
from app.models.leave_balance import LeaveBalance
from app.models.leave_type import LeaveType
from app.repositories.employee import EmployeeRepository
from app.models.audit_log import AuditLog


class LeaveBalanceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, balance_id: int, *, lock: bool = False, scope: str = "all", scope_employee_id: int | None = None) -> LeaveBalance | None:
        query = select(LeaveBalance).options(
            joinedload(LeaveBalance.employee), joinedload(LeaveBalance.leave_type)
        ).where(LeaveBalance.balance_id == balance_id, *self._scope_filters(scope, scope_employee_id))
        if lock:
            query = query.with_for_update(of=LeaveBalance)
        return self.session.scalar(query)

    def get_for_year(self, employee_id: int, leave_type_id: int, year: int, *, lock: bool = False):
        query = select(LeaveBalance).where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_type_id == leave_type_id,
            LeaveBalance.calendar_year == year,
        )
        if lock:
            query = query.with_for_update()
        return self.session.scalar(query)

    def employee(self, employee_id: int) -> Employee | None:
        return self.session.get(Employee, employee_id)

    def leave_type(self, leave_type_id: int) -> LeaveType | None:
        return self.session.get(LeaveType, leave_type_id)

    def list(self, *, skip: int, limit: int, employee_id: int | None, leave_type_id: int | None, calendar_year: int | None, scope: str = "all", scope_employee_id: int | None = None):
        filters = list(self._scope_filters(scope, scope_employee_id))
        if employee_id is not None:
            filters.append(LeaveBalance.employee_id == employee_id)
        if leave_type_id is not None:
            filters.append(LeaveBalance.leave_type_id == leave_type_id)
        if calendar_year is not None:
            filters.append(LeaveBalance.calendar_year == calendar_year)
        query = select(LeaveBalance).options(
            joinedload(LeaveBalance.employee), joinedload(LeaveBalance.leave_type)
        ).where(*filters).order_by(LeaveBalance.calendar_year.desc(), LeaveBalance.balance_id)
        count = select(func.count()).select_from(LeaveBalance).where(*filters)
        total = self.session.scalar(count) or 0
        return list(self.session.scalars(query.offset(skip).limit(limit))), total

    def employee_in_scope(self, employee_id: int, *, scope: str, scope_employee_id: int | None) -> bool:
        employee_filter = EmployeeRepository._scope_filter(scope, scope_employee_id)
        filters = [Employee.employee_id == employee_id]
        if employee_filter is not None:
            filters.append(employee_filter)
        return self.session.scalar(select(Employee.employee_id).where(*filters)) is not None

    @staticmethod
    def _scope_filters(scope: str, scope_employee_id: int | None):
        employee_filter = EmployeeRepository._scope_filter(scope, scope_employee_id)
        if employee_filter is None:
            return []
        return [LeaveBalance.employee_id.in_(select(Employee.employee_id).where(employee_filter))]

    def add_audit(self, audit: AuditLog) -> None:
        self.session.add(audit)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
