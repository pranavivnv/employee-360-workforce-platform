from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased, joinedload

from app.models.department import Department
from app.models.designation import Designation
from app.models.employee import Employee


class EmployeeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, employee_id: int, *, with_relations: bool = False) -> Employee | None:
        statement = select(Employee).where(Employee.employee_id == employee_id)
        if with_relations:
            statement = statement.options(
                joinedload(Employee.department),
                joinedload(Employee.designation),
                joinedload(Employee.manager),
            )
        return self.session.scalar(statement)

    def get_scoped(
        self,
        employee_id: int,
        *,
        scope: str,
        scope_employee_id: int | None,
        with_relations: bool = True,
    ) -> Employee | None:
        statement = select(Employee).where(Employee.employee_id == employee_id)
        scope_filter = self._scope_filter(scope, scope_employee_id)
        if scope_filter is not None:
            statement = statement.where(scope_filter)
        if with_relations:
            statement = statement.options(
                joinedload(Employee.department),
                joinedload(Employee.designation),
                joinedload(Employee.manager),
            )
        return self.session.scalar(statement)

    @staticmethod
    def _scope_filter(scope: str, scope_employee_id: int | None):
        if scope == "all":
            return None
        if scope_employee_id is None:
            return Employee.employee_id == -1
        if scope == "self":
            return Employee.employee_id == scope_employee_id
        if scope == "reports":
            return Employee.employee_id.in_(
                EmployeeRepository.report_ids_statement(scope_employee_id)
            )
        raise ValueError("Unsupported employee access scope")

    @staticmethod
    def report_ids_statement(manager_employee_id: int):
        reports = (
            select(Employee.employee_id.label("employee_id"))
            .where(Employee.manager_id == manager_employee_id)
            .cte(name="employee_report_scope", recursive=True)
        )
        report = aliased(Employee)
        reports = reports.union(
            select(report.employee_id.label("employee_id")).join(
                reports, report.manager_id == reports.c.employee_id
            )
        )
        return select(reports.c.employee_id).where(
            reports.c.employee_id != manager_employee_id
        )

    def get_by_code(self, employee_code: str, *, exclude_id: int | None = None) -> Employee | None:
        statement = select(Employee).where(Employee.employee_code == employee_code)
        if exclude_id is not None:
            statement = statement.where(Employee.employee_id != exclude_id)
        return self.session.scalar(statement)

    def get_by_email(self, email: str, *, exclude_id: int | None = None) -> Employee | None:
        statement = select(Employee).where(func.lower(Employee.email) == email.lower())
        if exclude_id is not None:
            statement = statement.where(Employee.employee_id != exclude_id)
        return self.session.scalar(statement)

    def get_department(self, department_id: int) -> Department | None:
        return self.session.get(Department, department_id)

    def get_designation(self, designation_id: int) -> Designation | None:
        return self.session.get(Designation, designation_id)

    def manager_chain_contains(self, manager_id: int, employee_id: int) -> bool:
        chain = (
            select(Employee.employee_id.label("employee_id"))
            .where(Employee.employee_id == manager_id)
            .cte(name="manager_chain", recursive=True)
        )
        manager_row = aliased(Employee)
        chain = chain.union(
            select(manager_row.manager_id.label("employee_id"))
            .join(chain, manager_row.employee_id == chain.c.employee_id)
            .where(manager_row.manager_id.is_not(None))
        )
        statement = select(
            exists(select(chain.c.employee_id).where(chain.c.employee_id == employee_id))
        )
        return bool(self.session.scalar(statement))

    def has_active_reports(self, employee_id: int) -> bool:
        statement = select(
            exists(
                select(Employee.employee_id).where(
                    Employee.manager_id == employee_id,
                    Employee.employment_status == "Active",
                )
            )
        )
        return bool(self.session.scalar(statement))

    def list(
        self,
        *,
        skip: int,
        limit: int,
        search: str | None,
        department_id: int | None,
        designation_id: int | None,
        manager_id: int | None,
        employment_type: str | None,
        employment_status: str | None,
        scope: str = "all",
        scope_employee_id: int | None = None,
    ) -> tuple[list[Employee], int]:
        filters = []
        scope_filter = self._scope_filter(scope, scope_employee_id)
        if scope_filter is not None:
            filters.append(scope_filter)
        if search:
            pattern = f"%{search}%"
            filters.append(
                or_(
                    Employee.employee_code.ilike(pattern),
                    Employee.first_name.ilike(pattern),
                    Employee.last_name.ilike(pattern),
                    Employee.email.ilike(pattern),
                )
            )
        if department_id is not None:
            filters.append(Employee.department_id == department_id)
        if designation_id is not None:
            filters.append(Employee.designation_id == designation_id)
        if manager_id is not None:
            filters.append(Employee.manager_id == manager_id)
        if employment_type is not None:
            filters.append(Employee.employment_type == employment_type)
        if employment_status is not None:
            filters.append(Employee.employment_status == employment_status)

        statement = (
            select(Employee)
            .options(
                joinedload(Employee.department),
                joinedload(Employee.designation),
                joinedload(Employee.manager),
            )
            .where(*filters)
            .order_by(Employee.employee_id)
        )
        count_statement = select(func.count()).select_from(Employee).where(*filters)
        total = self.session.scalar(count_statement) or 0
        employees = list(self.session.scalars(statement.offset(skip).limit(limit)))
        return employees, total

    def add(self, employee: Employee) -> Employee:
        self.session.add(employee)
        self.session.flush()
        return employee

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
