from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, Identity, PrimaryKeyConstraint, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.user_role import UserRole


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        PrimaryKeyConstraint("role_id", name="roles_pkey"),
        UniqueConstraint("role_name", name="roles_role_name_key"),
        {"schema": "employee360"},
    )

    role_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    role_name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    user_roles: Mapped[list[UserRole]] = relationship(back_populates="role")
    users: Mapped[list[User]] = relationship(secondary="employee360.user_roles", back_populates="roles", viewonly=True)
