from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.employee import Employee
from app.models.user import User


class AuthRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_employee_email(self, email: str) -> User | None:
        statement = (
            select(User)
            .join(User.employee)
            .options(joinedload(User.employee), selectinload(User.roles))
            .where(func.lower(Employee.email) == email.lower())
        )
        return self.session.scalar(statement)

    def by_id(self, user_id: int) -> User | None:
        statement = (
            select(User)
            .options(joinedload(User.employee), selectinload(User.roles))
            .where(User.user_id == user_id)
        )
        return self.session.scalar(statement)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
