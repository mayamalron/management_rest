from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import Role


class Restaurant(IdMixin, TimestampMixin, Base):
    __tablename__ = "restaurants"

    name: Mapped[str] = mapped_column(String(200))

    users: Mapped[list["User"]] = relationship(back_populates="restaurant", passive_deletes=True)


class User(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "users"

    # Email is globally unique: it is the login identifier and determines the restaurant.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(str_enum(Role, "role"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    restaurant: Mapped[Restaurant] = relationship(back_populates="users")

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"
