import getpass
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.database import SessionLocal, engine
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


CEO_USER_ID = 1
CEO_EMPLOYEE_ID = 1
MIN_PASSWORD_LENGTH = 12


class ResetPreconditionError(Exception):
    """Raised when the existing CEO account fails a required safety check."""


def main() -> int:
    settings = get_settings()
    if not settings.database_url or engine is None:
        print("Database is not configured; set DATABASE_URL before resetting the CEO password.", file=sys.stderr)
        return 1

    password = getpass.getpass("New CEO password (minimum 12 characters): ")
    confirmation = getpass.getpass("Confirm new CEO password: ")
    try:
        if not password:
            print("Password must not be empty.", file=sys.stderr)
            return 1
        if len(password) < MIN_PASSWORD_LENGTH:
            print("Password must be at least 12 characters.", file=sys.stderr)
            return 1
        if password != confirmation:
            print("Passwords did not match.", file=sys.stderr)
            return 1

        try:
            with SessionLocal() as session, session.begin():
                user = session.scalar(
                    select(User)
                    .options(joinedload(User.employee))
                    .where(User.user_id == CEO_USER_ID)
                    .with_for_update(of=User)
                )
                if user is None:
                    raise ResetPreconditionError("CEO user account was not found.")
                if not user.is_active:
                    raise ResetPreconditionError("CEO user account is not active.")
                if user.employee_id != CEO_EMPLOYEE_ID:
                    raise ResetPreconditionError("CEO user is not linked to the expected employee.")
                if user.employee is None or user.employee.employee_id != CEO_EMPLOYEE_ID:
                    raise ResetPreconditionError("Linked CEO employee was not found.")
                if user.employee.employment_status != "Active":
                    raise ResetPreconditionError("CEO employee is not active.")

                has_ceo_role = session.scalar(
                    select(UserRole.user_id)
                    .join(Role, Role.role_id == UserRole.role_id)
                    .where(
                        UserRole.user_id == CEO_USER_ID,
                        func.lower(Role.role_name) == "ceo",
                    )
                    .limit(1)
                )
                if has_ceo_role is None:
                    raise ResetPreconditionError("CEO role assignment was not found.")

                user.password_hash = hash_password(password)
                session.flush()
        except ResetPreconditionError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        except SQLAlchemyError as exc:
            original = exc.orig
            sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
            diagnostic = f"Database operation failed ({type(exc).__name__})"
            if sqlstate:
                diagnostic += f"; SQLSTATE {sqlstate}"
            print(f"{diagnostic}; the password reset was rolled back.", file=sys.stderr)
            return 1
        except Exception:
            print("Password reset failed; the transaction was rolled back.", file=sys.stderr)
            return 1

        print("CEO password reset successfully.")
        return 0
    finally:
        password = ""
        confirmation = ""


if __name__ == "__main__":
    raise SystemExit(main())
