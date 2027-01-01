from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.department import Department
from app.models.designation import Designation


class DesignationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, designation_id: int) -> Designation | None:
        return self.session.get(Designation, designation_id)

    def department_exists(self, department_id: int) -> bool:
        statement = select(Department.department_id).where(
            Department.department_id == department_id
        )
        return self.session.scalar(statement) is not None

    def department_is_active(self, department_id: int) -> bool | None:
        statement = select(Department.is_active).where(
            Department.department_id == department_id
        )
        return self.session.scalar(statement)

    def get_by_name_and_department(
        self, designation_name: str, department_id: int
    ) -> Designation | None:
        statement = select(Designation).where(
            Designation.designation_name == designation_name,
            Designation.department_id == department_id,
        )
        return self.session.scalar(statement)

    def list(
        self,
        *,
        skip: int,
        limit: int,
        search: str | None,
        department_id: int | None,
        is_active: bool | None,
    ) -> tuple[list[Designation], int]:
        filters = []
        if search:
            filters.append(Designation.designation_name.ilike(f"%{search}%"))
        if department_id is not None:
            filters.append(Designation.department_id == department_id)
        if is_active is not None:
            filters.append(Designation.is_active.is_(is_active))
        statement = select(Designation).where(*filters).order_by(Designation.designation_id)
        count_statement = select(func.count()).select_from(Designation).where(*filters)
        total = self.session.scalar(count_statement) or 0
        designations = list(self.session.scalars(statement.offset(skip).limit(limit)))
        return designations, total

    def add(self, designation: Designation) -> Designation:
        self.session.add(designation)
        self.session.flush()
        return designation

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
