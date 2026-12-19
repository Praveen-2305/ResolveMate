from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    Uuid,
    desc,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.models.enums import DocumentType, sql_enum_values

if TYPE_CHECKING:
    from app.models.case import Case


class Document(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Metadata and storage pointer for an evidence file attached to a case."""

    __tablename__ = "documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["case_id", "user_id"],
            ["cases.id", "cases.user_id"],
            ondelete="CASCADE",
            name="fk_documents_case_id_user_id_cases",
        ),
        CheckConstraint("file_size_bytes > 0", name="file_size_positive"),
        CheckConstraint(
            f"document_type IN ({sql_enum_values(DocumentType)})",
            name="document_type_valid",
        ),
        Index("ix_documents_case_id_created_at_desc", "case_id", desc("created_at")),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    document_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=DocumentType.OTHER.value,
        server_default=text(f"'{DocumentType.OTHER.value}'"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped["Case"] = relationship(back_populates="documents")
