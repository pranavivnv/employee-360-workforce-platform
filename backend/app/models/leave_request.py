from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, Numeric, PrimaryKeyConstraint, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.employee import Employee
    from app.models.leave_type import LeaveType
    from app.models.user import User


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("status NOT IN ('Approved', 'Rejected') OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)", name="chk_leave_approval_review"),
        CheckConstraint("start_date <= end_date", name="chk_leave_request_dates"),
        CheckConstraint("status IN ('Pending', 'Approved', 'Rejected', 'Cancelled')", name="chk_leave_request_status"),
        CheckConstraint("(reviewed_by IS NULL AND reviewed_at IS NULL) OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)", name="chk_leave_review_details"),
        CheckConstraint("requested_days > 0", name="chk_requested_days"),
        PrimaryKeyConstraint("leave_request_id", name="leave_requests_pkey"),
        Index("idx_leave_requests_dates", "start_date", "end_date"), Index("idx_leave_requests_employee_status", "employee_id", "status"),
        Index("idx_leave_requests_reviewer", "reviewed_by"), Index("idx_leave_requests_status", "status"),
        {"schema": "employee360"},
    )

    leave_request_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.employees.employee_id", name="fk_leave_requests_employee", ondelete="RESTRICT"), nullable=False)
    leave_type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.leave_types.leave_type_id", name="fk_leave_requests_type", ondelete="RESTRICT"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'Pending'"))
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employee360.users.user_id", name="fk_leave_requests_reviewer", ondelete="RESTRICT"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    employee: Mapped[Employee] = relationship(back_populates="leave_requests")
    leave_type: Mapped[LeaveType] = relationship(back_populates="requests")
    reviewer: Mapped[User | None] = relationship(back_populates="reviewed_leave_requests", foreign_keys=[reviewed_by])
