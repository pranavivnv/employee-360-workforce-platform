from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedPrincipal
from app.models.audit_log import AuditLog
from app.models.leave_type import LeaveType
from app.repositories.leave_type import LeaveTypeRepository
from app.schemas.leave_type import LeaveTypeCreate, LeaveTypeUpdate
from app.services.leave_authorization import require_active_type_reader, require_admin


class LeaveTypeNotFound(Exception): pass
class DuplicateLeaveType(Exception): pass
class LeaveTypeHistoryConflict(Exception): pass
class LeaveTypePersistenceError(Exception): pass


class LeaveTypeService:
    def __init__(self, session: Session) -> None:
        self.repository = LeaveTypeRepository(session)

    def create(self, payload: LeaveTypeCreate, principal: AuthenticatedPrincipal) -> LeaveType:
        require_admin(principal)
        if self._read(lambda: self.repository.get_by_name(payload.leave_name)):
            raise DuplicateLeaveType
        return self._save(lambda: self.repository.add(LeaveType(
            leave_name=payload.leave_name,
            description=payload.description,
            is_paid=payload.is_paid,
            is_active=True,
        )), principal, "LEAVE_TYPE_CREATED", {"leave_name": payload.leave_name, "is_paid": payload.is_paid, "is_active": True})

    def list(self, *, skip: int, limit: int, search: str | None, is_active: bool | None, is_paid: bool | None, principal: AuthenticatedPrincipal):
        scope, _ = require_active_type_reader(principal)
        return self._read(lambda: self.repository.list(
            skip=skip, limit=limit, search=search, is_active=is_active, is_paid=is_paid,
            active_only=scope != "all",
        ))

    def get(self, leave_type_id: int, principal: AuthenticatedPrincipal) -> LeaveType:
        scope, _ = require_active_type_reader(principal)
        item = self._read(lambda: self.repository.get(leave_type_id, active_only=scope != "all"))
        if item is None:
            raise LeaveTypeNotFound
        return item

    def update(self, leave_type_id: int, payload: LeaveTypeUpdate, principal: AuthenticatedPrincipal) -> LeaveType:
        require_admin(principal)
        item = self._locked_type(leave_type_id)
        changes = payload.model_dump(exclude_unset=True)
        if any(value is None for key, value in changes.items() if key != "description"):
            raise ValueError("leave_name and is_paid cannot be null")
        name = changes.get("leave_name", item.leave_name)
        duplicate = self._read(lambda: self.repository.get_by_name(name, exclude_id=leave_type_id))
        if duplicate:
            raise DuplicateLeaveType
        if "is_paid" in changes and changes["is_paid"] != item.is_paid and self._read(
            lambda: self.repository.has_history(leave_type_id)
        ):
            raise LeaveTypeHistoryConflict("is_paid cannot change after balances or requests exist")
        before = {key: getattr(item, key) for key in changes}
        for key, value in changes.items():
            setattr(item, key, value)
        item.updated_at = datetime.now(timezone.utc)
        details = {"changed_fields": sorted(changes)}
        details.update({
            key: {"before": before[key], "after": changes[key]}
            for key in before
        })
        return self._save(lambda: item, principal, "LEAVE_TYPE_UPDATED", details)

    def deactivate(self, leave_type_id: int, principal: AuthenticatedPrincipal) -> LeaveType:
        require_admin(principal)
        item = self._locked_type(leave_type_id)
        if item.is_active:
            before = item.is_active
            item.is_active = False
            item.updated_at = datetime.now(timezone.utc)
            return self._save(lambda: item, principal, "LEAVE_TYPE_DEACTIVATED", {"is_active": {"before": before, "after": False}})
        return item

    def activate(self, leave_type_id: int, principal: AuthenticatedPrincipal) -> LeaveType:
        require_admin(principal)
        item = self.get(leave_type_id, principal)
        if not item.is_active:
            item.is_active = True
            item.updated_at = datetime.now(timezone.utc)
            return self._save(lambda: item, principal, "LEAVE_TYPE_ACTIVATED", {"is_active": {"before": False, "after": True}})
        return item

    def _locked_type(self, leave_type_id: int) -> LeaveType:
        item = self._read(lambda: self.repository.get(leave_type_id, lock=True))
        if item is None:
            raise LeaveTypeNotFound
        return item

    def _save(self, operation, principal: AuthenticatedPrincipal, action: str, details: dict):
        try:
            result = operation()
            self.repository.add_audit(AuditLog(
                user_id=principal.user_id, action=action, entity_type="leave_type",
                entity_id=str(result.leave_type_id), details=details,
            ))
            self.repository.commit()
            self.repository.session.refresh(result)
            return result
        except IntegrityError as exc:
            self.repository.rollback()
            constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint_name == "leave_types_leave_name_key":
                raise DuplicateLeaveType from exc
            raise LeaveTypePersistenceError from exc
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise LeaveTypePersistenceError from exc

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise LeaveTypePersistenceError from exc
