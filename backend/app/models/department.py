from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, Identity, PrimaryKeyConstraint, Text, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.designation import Designation
    from app.models.employee import Employee


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        PrimaryKeyConstraint("department_id", name="departments_pkey"),
        UniqueConstraint("department_name", name="departments_department_name_key"),
        {"schema": "employee360"},
    )

    department_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    employees: Mapped[list[Employee]] = relationship(back_populates="department")
    designations: Mapped[list[Designation]] = relationship(back_populates="department")
