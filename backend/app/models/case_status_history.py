from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import CaseStatus, sql_enum_values

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user import User


class CaseStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit record for every status transition on a case.

    Rows are immutable once written (enforced at the PostgreSQL trigger level).
    Because user accounts are deactivated (`users.is_active = False`) rather than
    hard-deleted, `changed_by_user_id` references remain preserved across the
    lifetime of the case.
    """

    __tablename__ = "case_status_history"
    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({sql_enum_values(CaseStatus)})",
            name="from_status_valid",
        ),
        CheckConstraint(
            f"to_status IN ({sql_enum_values(CaseStatus)})",
            name="to_status_valid",
        ),
        Index("ix_case_status_history_case_id_created_at_asc", "case_id", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped["Case"] = relationship(back_populates="status_history")
    changed_by_user: Mapped["User | None"] = relationship()
