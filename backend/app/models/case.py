from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    desc,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CaseCategory, CasePriority, CaseStatus, sql_enum_values

if TYPE_CHECKING:
    from app.models.case_communication import CaseCommunication
    from app.models.case_status_history import CaseStatusHistory
    from app.models.document import Document
    from app.models.user import User


class Case(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Central aggregate root representing a single consumer dispute."""

    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_cases_id_user_id"),
        CheckConstraint(
            f"category IN ({sql_enum_values(CaseCategory)})",
            name="category_valid",
        ),
        CheckConstraint(
            f"status IN ({sql_enum_values(CaseStatus)})",
            name="status_valid",
        ),
        CheckConstraint(
            f"priority IN ({sql_enum_values(CasePriority)})",
            name="priority_valid",
        ),
        CheckConstraint(
            "disputed_amount IS NULL OR disputed_amount >= 0",
            name="disputed_amount_non_negative",
        ),
        CheckConstraint(
            "currency = UPPER(currency) AND CHAR_LENGTH(currency) = 3",
            name="currency_iso_format",
        ),
        Index("ix_cases_user_id_status", "user_id", "status"),
        Index("ix_cases_user_id_created_at_desc", "user_id", desc("created_at")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CaseStatus.OPEN.value,
        server_default=text(f"'{CaseStatus.OPEN.value}'"),
    )
    priority: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=CasePriority.MEDIUM.value,
        server_default=text(f"'{CasePriority.MEDIUM.value}'"),
    )
    merchant_name: Mapped[str] = mapped_column(String(150), nullable=False)
    order_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    disputed_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(
        CHAR(3),
        nullable=False,
        default="INR",
        server_default=text("'INR'"),
    )
    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    desired_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="cases")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="case",
        passive_deletes=True,
    )
    status_history: Mapped[list["CaseStatusHistory"]] = relationship(
        back_populates="case",
        order_by="CaseStatusHistory.created_at",
        passive_deletes=True,
    )
    communications: Mapped[list["CaseCommunication"]] = relationship(
        back_populates="case",
        passive_deletes=True,
    )
