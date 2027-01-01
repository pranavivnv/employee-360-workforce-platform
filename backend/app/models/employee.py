from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, PrimaryKeyConstraint, String, UniqueConstraint, text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.attendance import Attendance
    from app.models.department import Department
    from app.models.designation import Designation
    from app.models.leave_balance import LeaveBalance
    from app.models.leave_request import LeaveRequest
    from app.models.user import User


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint("manager_id IS NULL OR manager_id <> employee_id", name="chk_employee_not_own_manager"),
        CheckConstraint("employment_status IN ('Active', 'Inactive', 'Resigned', 'Terminated')", name="chk_employment_status"),
        CheckConstraint("employment_type IN ('Full-time', 'Part-time', 'Contract', 'Intern')", name="chk_employment_type"),
        PrimaryKeyConstraint("employee_id", name="employees_pkey"),
        UniqueConstraint("employee_code", name="employees_employee_code_key"),
        UniqueConstraint("email", name="uq_employees_email"),
        Index("idx_employees_department", "department_id"), Index("idx_employees_designation", "designation_id"),
        Index("idx_employees_email_lower", func.lower(text("email::text")), unique=True),
        Index("idx_employees_joining_date", "date_of_joining"), Index("idx_employees_manager", "manager_id"), Index("idx_employees_status", "employment_status"),
        {"schema": "employee360"},
    )

    employee_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(30), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    department_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.departments.department_id", name="fk_employees_department", ondelete="RESTRICT"), nullable=False)
    designation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.designations.designation_id", name="fk_employees_designation", ondelete="RESTRICT"), nullable=False)
    manager_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employee360.employees.employee_id", name="fk_employees_manager", ondelete="RESTRICT"))
    date_of_joining: Mapped[date] = mapped_column(Date, nullable=False)
    employment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    employment_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'Active'"))
    location: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    department: Mapped[Department] = relationship(back_populates="employees")
    designation: Mapped[Designation] = relationship(back_populates="employees")
    manager: Mapped[Employee | None] = relationship(back_populates="reports_to", remote_side="Employee.employee_id", foreign_keys=[manager_id])
    reports_to: Mapped[list[Employee]] = relationship(back_populates="manager", foreign_keys=[manager_id])
    user: Mapped[User | None] = relationship(back_populates="employee", uselist=False)
    attendance_records: Mapped[list[Attendance]] = relationship(back_populates="employee")
    leave_balances: Mapped[list[LeaveBalance]] = relationship(back_populates="employee")
    leave_requests: Mapped[list[LeaveRequest]] = relationship(back_populates="employee")
