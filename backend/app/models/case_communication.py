from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    Uuid,
    desc,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CommunicationChannel, CommunicationDirection, sql_enum_values

if TYPE_CHECKING:
    from app.models.case import Case


class CaseCommunication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured log of an inbound or outbound interaction related to a case."""

    __tablename__ = "case_communications"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "user_id"],
            ["cases.id", "cases.user_id"],
            ondelete="CASCADE",
            name="fk_case_communications_case_id_user_id_cases",
        ),
        CheckConstraint(
            f"channel IN ({sql_enum_values(CommunicationChannel)})",
            name="channel_valid",
        ),
        CheckConstraint(
            f"direction IN ({sql_enum_values(CommunicationDirection)})",
            name="direction_valid",
        ),
        Index(
            "ix_case_communications_case_id_communicated_at_desc",
            "case_id",
            desc("communicated_at"),
        ),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    communicated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    case: Mapped["Case"] = relationship(back_populates="communications")
