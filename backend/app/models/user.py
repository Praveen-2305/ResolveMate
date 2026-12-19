from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user_session import UserSession


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Consumer account and root ownership boundary for platform resources.

    Deletion policy: Users are soft-deactivated (`is_active = False`) rather than
    hard-deleted so `cases` and `case_status_history.changed_by_user_id` audit
    references remain intact. `ON DELETE CASCADE` / `SET NULL` FKs remain only as
    database-level safety fallbacks.
    """

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = LOWER(email)", name="email_lowercase"),
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    cases: Mapped[list["Case"]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
