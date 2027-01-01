from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.leave_balance import LeaveBalance
from app.models.leave_request import LeaveRequest
from app.models.leave_type import LeaveType
from app.models.audit_log import AuditLog


class LeaveTypeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, leave_type_id: int, *, active_only: bool = False, lock: bool = False) -> LeaveType | None:
        query = select(LeaveType).where(LeaveType.leave_type_id == leave_type_id)
        if active_only:
            query = query.where(LeaveType.is_active.is_(True))
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return self.session.scalar(query)

    def get_by_name(self, name: str, *, exclude_id: int | None = None) -> LeaveType | None:
        statement = select(LeaveType).where(func.lower(LeaveType.leave_name) == name.lower())
        if exclude_id is not None:
            statement = statement.where(LeaveType.leave_type_id != exclude_id)
        return self.session.scalar(statement)

    def has_history(self, leave_type_id: int) -> bool:
        balance = select(LeaveBalance.balance_id).where(LeaveBalance.leave_type_id == leave_type_id).limit(1)
        request = select(LeaveRequest.leave_request_id).where(LeaveRequest.leave_type_id == leave_type_id).limit(1)
        return self.session.scalar(balance) is not None or self.session.scalar(request) is not None

    def list(self, *, skip: int, limit: int, search: str | None, is_active: bool | None, is_paid: bool | None, active_only: bool = False):
        filters = []
        if active_only:
            filters.append(LeaveType.is_active.is_(True))
        if search:
            filters.append(LeaveType.leave_name.ilike(f"%{search}%"))
        if is_active is not None:
            filters.append(LeaveType.is_active.is_(is_active))
        if is_paid is not None:
            filters.append(LeaveType.is_paid.is_(is_paid))
        query = select(LeaveType).where(*filters).order_by(LeaveType.leave_type_id)
        count = select(func.count()).select_from(LeaveType).where(*filters)
        total = self.session.scalar(count) or 0
        return list(self.session.scalars(query.offset(skip).limit(limit))), total

    def add(self, item: LeaveType) -> LeaveType:
        self.session.add(item)
        self.session.flush()
        return item

    def add_audit(self, audit: AuditLog) -> None:
        self.session.add(audit)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
