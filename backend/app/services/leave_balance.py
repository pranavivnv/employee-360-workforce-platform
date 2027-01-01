from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal
from app.models.audit_log import AuditLog
from app.models.leave_balance import LeaveBalance
from app.repositories.leave_balance import LeaveBalanceRepository
from app.schemas.leave_balance import LeaveBalanceCreate, LeaveBalanceUpdate
from app.services.leave_authorization import employee_scope, require_admin


class LeaveBalanceNotFound(Exception): pass
class EmployeeNotFound(Exception): pass
class InactiveEmployee(Exception): pass
class LeaveTypeNotFound(Exception): pass
class InactiveLeaveType(Exception): pass
class DuplicateLeaveBalance(Exception): pass
class LeaveBalanceInvalid(Exception): pass
class LeaveBalancePersistenceError(Exception): pass


class LeaveBalanceService:
    def __init__(self, session: Session) -> None:
        self.repository = LeaveBalanceRepository(session)

    def create(self, payload: LeaveBalanceCreate, principal: AuthenticatedPrincipal) -> dict:
        require_admin(principal)
        employee, leave_type = self._validate_refs(payload.employee_id, payload.leave_type_id)
        if self._read(lambda: self.repository.get_for_year(payload.employee_id, payload.leave_type_id, payload.calendar_year)):
            raise DuplicateLeaveBalance
        item = LeaveBalance(
            employee_id=employee.employee_id,
            leave_type_id=leave_type.leave_type_id,
            calendar_year=payload.calendar_year,
            allocated_days=payload.allocated_days,
            carried_forward_days=payload.carried_forward_days,
            used_days=Decimal("0"),
        )
        available = item.allocated_days + item.carried_forward_days - item.used_days
        self._save(item, principal, "LEAVE_BALANCE_CREATED", {
            "employee_id": item.employee_id, "leave_type_id": item.leave_type_id,
            "calendar_year": item.calendar_year,
            "allocated_days": float(item.allocated_days),
            "carried_forward_days": float(item.carried_forward_days),
            "used_days": float(item.used_days), "available_days": float(available),
        })
        return self._response(self._get(item.balance_id))

    def list(self, *, skip: int, limit: int, employee_id: int | None, leave_type_id: int | None, calendar_year: int | None, principal: AuthenticatedPrincipal):
        scope, scope_employee_id = employee_scope(principal)
        items, total = self._read(lambda: self.repository.list(
            skip=skip, limit=limit, employee_id=employee_id,
            leave_type_id=leave_type_id, calendar_year=calendar_year,
            scope=scope, scope_employee_id=scope_employee_id,
        ))
        return [self._response(item) for item in items], total

    def get(self, balance_id: int, principal: AuthenticatedPrincipal) -> dict:
        return self._response(self._get_scoped(balance_id, principal))

    def employee_balances(self, employee_id: int, *, skip: int, limit: int, calendar_year: int | None, principal: AuthenticatedPrincipal):
        scope, scope_employee_id = employee_scope(principal)
        if not self._read(lambda: self.repository.employee_in_scope(employee_id, scope=scope, scope_employee_id=scope_employee_id)):
            raise EmployeeNotFound
        return self.list(skip=skip, limit=limit, employee_id=employee_id, leave_type_id=None, calendar_year=calendar_year, principal=principal)

    def update(self, balance_id: int, payload: LeaveBalanceUpdate, principal: AuthenticatedPrincipal) -> dict:
        require_admin(principal)
        item = self._get(balance_id, lock=True)
        changes = payload.model_dump(exclude_unset=True)
        before_allocated = item.allocated_days
        before_carried = item.carried_forward_days
        before_used = item.used_days
        before_available = before_allocated + before_carried - before_used
        allocated = changes.get("allocated_days", item.allocated_days)
        carried = changes.get("carried_forward_days", item.carried_forward_days)
        if item.used_days > allocated + carried:
            raise LeaveBalanceInvalid("used_days cannot exceed allocated_days plus carried_forward_days")
        for key, value in changes.items():
            setattr(item, key, value)
        item.updated_at = datetime.now(timezone.utc)
        after_available = item.allocated_days + item.carried_forward_days - item.used_days
        self._save(item, principal, "LEAVE_BALANCE_UPDATED", {
            "employee_id": item.employee_id, "leave_type_id": item.leave_type_id,
            "calendar_year": item.calendar_year,
            "allocated_days": {"before": float(before_allocated), "after": float(item.allocated_days)},
            "carried_forward_days": {"before": float(before_carried), "after": float(item.carried_forward_days)},
            "used_days": {"before": float(before_used), "after": float(item.used_days)},
            "available_days": {"before": float(before_available), "after": float(after_available)},
        })
        return self._response(self._get(balance_id))

    def _validate_refs(self, employee_id: int, leave_type_id: int):
        employee = self._read(lambda: self.repository.employee(employee_id))
        if employee is None:
            raise EmployeeNotFound
        if employee.employment_status != "Active":
            raise InactiveEmployee
        leave_type = self._read(lambda: self.repository.leave_type(leave_type_id))
        if leave_type is None:
            raise LeaveTypeNotFound
        if not leave_type.is_active:
            raise InactiveLeaveType
        return employee, leave_type

    def _get(self, balance_id: int, *, lock: bool = False) -> LeaveBalance:
        item = self._read(lambda: self.repository.get(balance_id, lock=lock))
        if item is None:
            raise LeaveBalanceNotFound
        return item

    def _get_scoped(self, balance_id: int, principal: AuthenticatedPrincipal) -> LeaveBalance:
        scope, scope_employee_id = employee_scope(principal)
        item = self._read(lambda: self.repository.get(balance_id, scope=scope, scope_employee_id=scope_employee_id))
        if item is None:
            raise LeaveBalanceNotFound
        return item

    @staticmethod
    def _response(item: LeaveBalance) -> dict:
        return {
            "balance_id": item.balance_id,
            "employee_id": item.employee_id,
            "employee_code": item.employee.employee_code,
            "employee_name": f"{item.employee.first_name} {item.employee.last_name or ''}".strip(),
            "leave_type_id": item.leave_type_id,
            "leave_name": item.leave_type.leave_name,
            "calendar_year": item.calendar_year,
            "allocated_days": item.allocated_days,
            "carried_forward_days": item.carried_forward_days,
            "used_days": item.used_days,
            "available_days": item.allocated_days + item.carried_forward_days - item.used_days,
            "updated_at": item.updated_at,
        }

    def _save(self, item: LeaveBalance, principal: AuthenticatedPrincipal, action: str, details: dict):
        try:
            self.repository.session.add(item)
            self.repository.session.flush()
            self.repository.add_audit(AuditLog(
                user_id=principal.user_id, action=action, entity_type="leave_balance",
                entity_id=str(item.balance_id), details=details,
            ))
            self.repository.session.flush()
            self.repository.commit()
            self.repository.session.refresh(item)
        except IntegrityError as exc:
            self.repository.rollback()
            detail = str(exc.orig).lower()
            if "uq_employee_leave_year" in detail or "employee_id, leave_type_id, calendar_year" in detail:
                raise DuplicateLeaveBalance from exc
            if "chk_leave_used_days" in detail:
                raise LeaveBalanceInvalid from exc
            raise LeaveBalancePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise LeaveBalancePersistenceError from exc

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise LeaveBalancePersistenceError from exc
