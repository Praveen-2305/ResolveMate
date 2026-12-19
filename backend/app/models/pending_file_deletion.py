from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class PendingFileDeletion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Transactional deletion outbox for safely retrying physical file removals."""

    __tablename__ = "pending_file_deletions"
    __table_args__ = (
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        Index("ix_pending_file_deletions_next_retry_at", "next_retry_at"),
    )

    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
