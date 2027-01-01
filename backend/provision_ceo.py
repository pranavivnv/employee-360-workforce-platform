import getpass
import re
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.security import hash_password
from app.db.database import SessionLocal, engine
from app.models.employee import Employee
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


def main() -> int:
    if engine is None:
        print("Database is not configured; set DATABASE_URL before provisioning.", file=sys.stderr)
        return 1

    email = input("CEO employee email: ").strip().lower()
    if len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        print("Enter a valid employee email address.", file=sys.stderr)
        return 1
    if len(email) > 100:
        print("This email cannot be used as the required username (maximum 100 characters).", file=sys.stderr)
        return 1

    password = getpass.getpass("CEO password (minimum 12 characters): ")
    confirmation = getpass.getpass("Confirm CEO password: ")
    if len(password) < 12:
        print("Password must contain at least 12 characters.", file=sys.stderr)
        return 1
    if password != confirmation:
        print("Passwords did not match.", file=sys.stderr)
        return 1

    try:
        with SessionLocal() as session, session.begin():
            employee = session.scalar(
                select(Employee).where(func.lower(Employee.email) == email)
            )
            if employee is None:
                print("No employee exists with that email; no account was created.", file=sys.stderr)
                return 1
            if employee.employment_status != "Active":
                print("The employee record is inactive; no account was created.", file=sys.stderr)
                return 1
            role = session.scalar(
                select(Role).where(func.lower(Role.role_name) == "ceo")
            )
            if role is None:
                print("The existing CEO role was not found; no account was created.", file=sys.stderr)
                return 1
            if session.scalar(select(User.user_id).where(User.employee_id == employee.employee_id)):
                print("A user account is already linked to this employee.", file=sys.stderr)
                return 1
            if session.scalar(select(User.user_id).where(func.lower(User.username) == email)):
                print("A user account already uses this username.", file=sys.stderr)
                return 1

            user = User(
                employee_id=employee.employee_id,
                username=email,
                password_hash=hash_password(password),
                is_active=True,
            )
            session.add(user)
            session.flush()
            session.add(UserRole(user_id=user.user_id, role_id=role.role_id))
        print("CEO account provisioned and assigned the existing CEO role.")
        return 0
    except IntegrityError:
        print("Account provisioning conflicted with existing database records; no account was created.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Database operation failed; no account was provisioned.", file=sys.stderr)
        return 1
    finally:
        password = ""
        confirmation = ""


if __name__ == "__main__":
    raise SystemExit(main())
