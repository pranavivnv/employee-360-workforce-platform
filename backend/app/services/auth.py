from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import _DUMMY_PASSWORD_HASH, create_access_token, verify_password
from app.repositories.auth import AuthRepository
from app.schemas.auth import LoginRequest


class InvalidCredentials(Exception):
    pass


class AuthPersistenceError(Exception):
    pass


class AuthService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = AuthRepository(session)

    def login(self, payload: LoginRequest) -> str:
        user = self._read(lambda: self.repository.by_employee_email(payload.email))
        # Email resolves through users.employee. Unlinked accounts intentionally fail
        # identically to unknown emails; the users table has no email column.
        password_ok = verify_password(
            payload.password,
            user.password_hash if user is not None else _DUMMY_PASSWORD_HASH,
        )
        if (
            user is None
            or not user.is_active
            or user.employee is None
            or user.employee.employment_status != "Active"
            or not password_ok
        ):
            raise InvalidCredentials
        try:
            token = create_access_token(user.user_id)
            user.last_login_at = datetime.now(timezone.utc)
            self.repository.commit()
            return token
        except SQLAlchemyError as exc:
            self.repository.rollback()
            raise AuthPersistenceError from exc

    def current_user(self, user_id: int):
        user = self._read(lambda: self.repository.by_id(user_id))
        if user is None or not user.is_active:
            raise InvalidCredentials
        if user.employee is not None and user.employee.employment_status != "Active":
            raise InvalidCredentials
        return user

    @staticmethod
    def _read(operation):
        try:
            return operation()
        except SQLAlchemyError as exc:
            raise AuthPersistenceError from exc
