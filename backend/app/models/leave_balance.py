from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, Integer, Numeric, PrimaryKeyConstraint, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.employee import Employee
    from app.models.leave_type import LeaveType


class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        CheckConstraint("allocated_days >= 0", name="chk_leave_allocated_days"),
        CheckConstraint("calendar_year >= 2000 AND calendar_year <= 2100", name="chk_leave_calendar_year"),
        CheckConstraint("carried_forward_days >= 0", name="chk_leave_carried_days"),
        CheckConstraint("used_days >= 0 AND used_days <= allocated_days + carried_forward_days", name="chk_leave_used_days"),
        PrimaryKeyConstraint("balance_id", name="leave_balances_pkey"),
        UniqueConstraint("employee_id", "leave_type_id", "calendar_year", name="uq_employee_leave_year"),
        Index("idx_leave_balances_employee", "employee_id"), Index("idx_leave_balances_year", "calendar_year"),
        {"schema": "employee360"},
    )

    balance_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.employees.employee_id", name="fk_leave_balances_employee", ondelete="RESTRICT"), nullable=False)
    leave_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.leave_types.leave_type_id", name="fk_leave_balances_type", ondelete="RESTRICT"), nullable=False)
    calendar_year: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, server_default=text("0"))
    carried_forward_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, server_default=text("0"))
    used_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    employee: Mapped[Employee] = relationship(back_populates="leave_balances")
    leave_type: Mapped[LeaveType] = relationship(back_populates="balances")
