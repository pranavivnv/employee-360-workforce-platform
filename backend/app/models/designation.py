from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Identity, Index, PrimaryKeyConstraint, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.department import Department
    from app.models.employee import Employee


class Designation(Base):
    __tablename__ = "designations"
    __table_args__ = (
        UniqueConstraint("designation_name", "department_id", name="uq_designation_department"),
        PrimaryKeyConstraint("designation_id", name="designations_pkey"),
        Index("idx_designations_department", "department_id"),
        {"schema": "employee360"},
    )

    designation_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    designation_name: Mapped[str] = mapped_column(String(100), nullable=False)
    department_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employee360.departments.department_id", name="fk_designations_department", ondelete="RESTRICT"))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    department: Mapped[Department | None] = relationship(back_populates="designations")
    employees: Mapped[list[Employee]] = relationship(back_populates="designation")
