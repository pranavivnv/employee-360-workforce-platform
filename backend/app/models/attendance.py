from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, PrimaryKeyConstraint, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.employee import Employee


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        CheckConstraint("check_in IS NULL OR check_out IS NULL OR check_out >= check_in", name="chk_attendance_check_times"),
        CheckConstraint("status IN ('Present', 'Absent', 'Half-day', 'Work-from-home')", name="chk_attendance_status"),
        PrimaryKeyConstraint("attendance_id", name="attendance_pkey"),
        UniqueConstraint("employee_id", "attendance_date", name="uq_employee_attendance_date"),
        Index("idx_attendance_date", "attendance_date"), Index("idx_attendance_employee_date", "employee_id", "attendance_date"), Index("idx_attendance_status_date", "status", "attendance_date"),
        {"schema": "employee360"},
    )

    attendance_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employee360.employees.employee_id", name="fk_attendance_employee", ondelete="RESTRICT"), nullable=False)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    employee: Mapped[Employee] = relationship(back_populates="attendance_records")
