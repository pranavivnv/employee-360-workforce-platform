from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Identity, PrimaryKeyConstraint, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.audit_log import AuditLog
    from app.models.employee import Employee
    from app.models.leave_request import LeaveRequest
    from app.models.role import Role
    from app.models.user_role import UserRole


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", name="users_pkey"),
        UniqueConstraint("employee_id", name="users_employee_id_key"),
        UniqueConstraint("username", name="users_username_key"),
        {"schema": "employee360"},
    )

    user_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employee360.employees.employee_id", name="fk_users_employee", ondelete="RESTRICT"))
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    employee: Mapped[Employee | None] = relationship(back_populates="user")
    user_roles: Mapped[list[UserRole]] = relationship(back_populates="user")
    roles: Mapped[list[Role]] = relationship(secondary="employee360.user_roles", back_populates="users", viewonly=True)
    reviewed_leave_requests: Mapped[list[LeaveRequest]] = relationship(back_populates="reviewer", foreign_keys="LeaveRequest.reviewed_by")
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="user")
