from datetime import date, datetime, timezone
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal
from app.models.audit_log import AuditLog
from app.repositories.leave_request import LeaveRequestRepository
from app.schemas.leave_request import LeaveRequestCreate
from app.services.leave_authorization import LeaveAccessDenied, employee_scope


class LeaveRequestNotFound(Exception): pass
class EmployeeNotFound(Exception): pass
class InactiveEmployee(Exception): pass
class LeaveTypeNotFound(Exception): pass
class InactiveLeaveType(Exception): pass
class LeaveRequestConflict(Exception): pass
class InsufficientLeaveBalance(Exception): pass
class LeaveBalanceMissing(Exception): pass
class ReviewerNotFound(Exception): pass
class LeaveRequestPersistenceError(Exception): pass


class LeaveRequestService:
    def __init__(self, session: Session) -> None:
        self.repository = LeaveRequestRepository(session)

    def create(self, payload: LeaveRequestCreate, principal: AuthenticatedPrincipal) -> dict:
        scope, scope_employee_id = employee_scope(principal)
        if scope != "all" and payload.employee_id != scope_employee_id:
            raise LeaveAccessDenied
        employee = self._read(lambda: self.repository.employee(payload.employee_id, lock=True))
        if employee is None:
            raise EmployeeNotFound
        if employee.employment_status != "Active":
            raise InactiveEmployee
        # Serialize request creation with updates/deactivation of this leave type.
        leave_type = self._read(lambda: self.repository.leave_type(payload.leave_type_id, lock=True))
        if leave_type is None:
            raise LeaveTypeNotFound
        if not leave_type.is_active:
            raise InactiveLeaveType
        if self._read(lambda: self.repository.has_overlap(employee.employee_id, payload.start_date, payload.end_date)):
            raise LeaveRequestConflict("Request overlaps an existing pending or approved leave request")
        from app.models.leave_request import LeaveRequest
        item = LeaveRequest(
            employee_id=employee.employee_id,
            leave_type_id=leave_type.leave_type_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            requested_days=payload.requested_days,
            reason=payload.reason,
            status="Pending",
        )
        self._save(item, principal, "LEAVE_REQUEST_CREATED", {
            "employee_id": item.employee_id, "leave_type_id": item.leave_type_id,
            "start_date": item.start_date.isoformat(), "end_date": item.end_date.isoformat(),
            "requested_days": float(item.requested_days), "status": "Pending",
        })
        return self._response(self._get(item.leave_request_id))

    def list(
        self, *, skip: int, limit: int, employee_id: int | None = None,
        leave_type_id: int | None = None, status: str | None = None,
        start_date: date | None = None, end_date: date | None = None,
        calendar_year: int | None = None,
        principal: AuthenticatedPrincipal,
    ):
        scope, scope_employee_id = employee_scope(principal)
        if start_date and end_date and start_date > end_date:
            raise LeaveRequestConflict("start_date cannot be later than end_date")
        if calendar_year is not None and not 2000 <= calendar_year <= 2100:
            raise LeaveRequestConflict("calendar_year must be between 2000 and 2100")
        items, total = self._read(lambda: self.repository.list(
            skip=skip, limit=limit, employee_id=employee_id,
            leave_type_id=leave_type_id, status=status,
            start_date=start_date, end_date=end_date, calendar_year=calendar_year,
            scope=scope, scope_employee_id=scope_employee_id,
        ))
        return [self._response(item) for item in items], total

    def get(self, request_id: int, principal: AuthenticatedPrincipal) -> dict:
        scope, scope_employee_id = employee_scope(principal)
        return self._response(self._get(request_id, scope=scope, scope_employee_id=scope_employee_id))

    def employee_history(self, employee_id: int, *, skip: int, limit: int, start_date: date | None, end_date: date | None, status: str | None, calendar_year: int | None, principal: AuthenticatedPrincipal):
        scope, scope_employee_id = employee_scope(principal)
        if not self._read(lambda: self.repository.employee_in_scope(employee_id, scope=scope, scope_employee_id=scope_employee_id)):
            raise EmployeeNotFound
        return self.list(skip=skip, limit=limit, employee_id=employee_id,
                         start_date=start_date, end_date=end_date, status=status,
                         calendar_year=calendar_year, principal=principal)

    def cancel(self, request_id: int, principal: AuthenticatedPrincipal) -> dict:
        roles = principal.role_names
        if roles.intersection({"CEO", "HR"}):
            scope, scope_employee_id = "all", None
        elif "EMPLOYEE" in roles:
            scope, scope_employee_id = employee_scope(principal)
        else:
            raise LeaveAccessDenied
        item = self._get(request_id, lock=True, scope=scope, scope_employee_id=scope_employee_id)
        if item.status == "Cancelled":
            raise LeaveRequestConflict("Leave request is already cancelled")
        if item.status == "Rejected":
            raise LeaveRequestConflict("Rejected leave requests cannot be cancelled")
        balance_details = None
        if item.status == "Approved":
            leave_type = self._read(lambda: self.repository.leave_type(item.leave_type_id))
            if leave_type is not None and leave_type.is_paid:
                balance = self._read(lambda: self.repository.balance(
                    item.employee_id, item.leave_type_id, item.start_date.year, lock=True
                ))
                if balance is None or balance.used_days < item.requested_days:
                    raise LeaveRequestConflict("Approved leave deduction cannot be safely restored")
                before_used = balance.used_days
                before_available = balance.allocated_days + balance.carried_forward_days - balance.used_days
                balance.used_days -= item.requested_days
                balance.updated_at = datetime.now(timezone.utc)
                after_available = balance.allocated_days + balance.carried_forward_days - balance.used_days
                balance_details = {
                    "used_days": {"before": float(before_used), "after": float(balance.used_days)},
                    "available_days": {"before": float(before_available), "after": float(after_available)},
                }
        old_status = item.status
        item.status = "Cancelled"
        item.updated_at = datetime.now(timezone.utc)
        details = {"employee_id": item.employee_id, "status": {"before": old_status, "after": "Cancelled"}}
        if balance_details is not None:
            details["balance"] = balance_details
        self._save(item, principal, "LEAVE_REQUEST_CANCELLED", details)
        return self._response(self._get(request_id))

    def approve(self, request_id: int, principal: AuthenticatedPrincipal) -> dict:
        scope, scope_employee_id = self._review_scope(principal)
        item = self._read(lambda: self.repository.get_for_review(request_id, scope=scope, scope_employee_id=scope_employee_id))
        if item is None:
            raise LeaveRequestNotFound
        self._deny_self_review(item, principal)
        self._require_pending(item)
        self._read(lambda: self.repository.employee(item.employee_id, lock=True))
        leave_type = self._read(lambda: self.repository.leave_type(item.leave_type_id))
        if leave_type is None:
            raise LeaveTypeNotFound
        balance = None
        balance_details = None
        if leave_type.is_paid:
            balance = self._read(lambda: self.repository.balance(
                item.employee_id, item.leave_type_id, item.start_date.year, lock=True
            ))
            if balance is None:
                raise LeaveBalanceMissing
            available = balance.allocated_days + balance.carried_forward_days - balance.used_days
            if available < item.requested_days:
                raise InsufficientLeaveBalance
            before_used = balance.used_days
            before_available = available
            balance.used_days += item.requested_days
            balance.updated_at = datetime.now(timezone.utc)
            balance_details = {
                "used_days": {"before": float(before_used), "after": float(balance.used_days)},
                "available_days": {"before": float(before_available), "after": float(available - item.requested_days)},
            }
        old_status = item.status
        item.status = "Approved"
        item.reviewed_by = principal.user_id
        item.reviewed_at = datetime.now(timezone.utc)
        item.updated_at = item.reviewed_at
        details = {"employee_id": item.employee_id, "status": {"before": old_status, "after": "Approved"}}
        if balance_details is not None:
            details["balance"] = balance_details
        self._save(item, principal, "LEAVE_REQUEST_APPROVED", details)
        return self._response(self._get(request_id))

    def reject(self, request_id: int, principal: AuthenticatedPrincipal) -> dict:
        scope, scope_employee_id = self._review_scope(principal)
        item = self._read(lambda: self.repository.get_for_review(request_id, scope=scope, scope_employee_id=scope_employee_id))
        if item is None:
            raise LeaveRequestNotFound
        self._deny_self_review(item, principal)
        self._require_pending(item)
        self._read(lambda: self.repository.employee(item.employee_id, lock=True))
        old_status = item.status
        item.status = "Rejected"
        item.reviewed_by = principal.user_id
        item.reviewed_at = datetime.now(timezone.utc)
        item.updated_at = item.reviewed_at
        self._save(item, principal, "LEAVE_REQUEST_REJECTED", {"employee_id": item.employee_id, "status": {"before": old_status, "after": "Rejected"}})
        return self._response(self._get(request_id))

    @staticmethod
    def _require_pending(item) -> None:
        if item.status != "Pending":
            raise LeaveRequestConflict("Only pending leave requests can be reviewed")

    @staticmethod
    def _review_scope(principal: AuthenticatedPrincipal) -> tuple[str, int | None]:
        if principal.role_names.intersection({"CEO", "HR"}):
            return "all", None
        if "EMPLOYEE" in principal.role_names:
            raise LeaveAccessDenied
        if "MANAGER" in principal.role_names:
            if principal.employee_id is None:
                raise LeaveAccessDenied
            return "reports", principal.employee_id
        raise LeaveAccessDenied

    @staticmethod
    def _deny_self_review(item, principal: AuthenticatedPrincipal) -> None:
        if principal.employee_id is not None and item.employee_id == principal.employee_id:
            raise LeaveAccessDenied

    def _get(self, request_id: int, *, lock: bool = False, scope: str = "all", scope_employee_id: int | None = None):
        item = self._read(lambda: self.repository.get(request_id, lock=lock, scope=scope, scope_employee_id=scope_employee_id))
        if item is None:
            raise LeaveRequestNotFound
        return item

    @staticmethod
    def _response(item) -> dict:
        return {
            "leave_request_id": item.leave_request_id,
            "employee_id": item.employee_id,
            "employee_code": item.employee.employee_code,
            "employee_name": f"{item.employee.first_name} {item.employee.last_name or ''}".strip(),
            "leave_type_id": item.leave_type_id,
            "leave_name": item.leave_type.leave_name,
            "start_date": item.start_date,
            "end_date": item.end_date,
            "requested_days": item.requested_days,
            "reason": item.reason,
            "status": item.status,
            "reviewed_by": item.reviewed_by,
            "reviewed_at": item.reviewed_at,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }

    def _save(self, item, principal: AuthenticatedPrincipal, action: str, details: dict):
        try:
            self.repository.session.add(item)
            self.repository.session.flush()
            self.repository.add_audit(AuditLog(
                user_id=principal.user_id, action=action, entity_type="leave_request",
                entity_id=str(item.leave_request_id), details=details,
            ))
            self.repository.session.flush()
            self.repository.commit()
            self.repository.session.refresh(item)
        except IntegrityError as exc:
            self.repository.rollback()
            raise LeaveRequestPersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise LeaveRequestPersistenceError from exc

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise LeaveRequestPersistenceError from exc
