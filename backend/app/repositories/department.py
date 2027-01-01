from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.department import Department


class DepartmentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, department_id: int) -> Department | None:
        return self.session.get(Department, department_id)

    def get_by_name(self, department_name: str) -> Department | None:
        statement = select(Department).where(Department.department_name == department_name)
        return self.session.scalar(statement)

    def list(
        self, *, skip: int, limit: int, search: str | None, is_active: bool | None
    ) -> tuple[list[Department], int]:
        filters = []
        if search:
            filters.append(Department.department_name.ilike(f"%{search}%"))
        if is_active is not None:
            filters.append(Department.is_active.is_(is_active))
        statement = select(Department).where(*filters).order_by(Department.department_id)
        count_statement = select(func.count()).select_from(Department).where(*filters)
        total = self.session.scalar(count_statement) or 0
        departments = list(self.session.scalars(statement.offset(skip).limit(limit)))
        return departments, total

    def add(self, department: Department) -> Department:
        self.session.add(department)
        self.session.flush()
        return department

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
