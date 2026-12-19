from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    DateTime,
    Numeric,
    UniqueConstraint,
    Uuid,
    inspect,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.models import (
    ALLOWED_CASE_STATUS_TRANSITIONS,
    Base,
    Case,
    CaseCategory,
    CaseCommunication,
    CasePriority,
    CaseStatus,
    CaseStatusHistory,
    CommunicationChannel,
    CommunicationDirection,
    Document,
    DocumentType,
    PendingFileDeletion,
    User,
    UserSession,
)

EXPECTED_TABLES = {
    "users",
    "user_sessions",
    "cases",
    "documents",
    "case_status_history",
    "case_communications",
    "pending_file_deletions",
}


def test_all_seven_models_registered_and_mappers_valid() -> None:
    configure_mappers()
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES
    assert User.__tablename__ == "users"
    assert UserSession.__tablename__ == "user_sessions"
    assert Case.__tablename__ == "cases"
    assert Document.__tablename__ == "documents"
    assert CaseStatusHistory.__tablename__ == "case_status_history"
    assert CaseCommunication.__tablename__ == "case_communications"
    assert PendingFileDeletion.__tablename__ == "pending_file_deletions"


def test_primary_keys_and_column_types() -> None:
    tables = Base.metadata.tables

    for table_name in EXPECTED_TABLES:
        pk_cols = [col.name for col in tables[table_name].primary_key.columns]
        assert pk_cols == ["id"]
        assert isinstance(tables[table_name].c.id.type, Uuid)

    # Timezone-aware timestamps
    for table_name, col_names in [
        ("users", ("created_at", "updated_at")),
        ("user_sessions", ("expires_at", "revoked_at", "created_at", "last_used_at")),
        ("cases", ("created_at", "updated_at")),
        ("documents", ("created_at",)),
        ("case_status_history", ("created_at",)),
        ("case_communications", ("communicated_at", "created_at", "updated_at")),
        ("pending_file_deletions", ("next_retry_at", "created_at")),
    ]:
        for col_name in col_names:
            col_type = tables[table_name].c[col_name].type
            assert isinstance(col_type, DateTime)
            assert col_type.timezone is True

    # Monetary numeric and currency CHAR(3)
    disputed_amount_type = tables["cases"].c.disputed_amount.type
    assert isinstance(disputed_amount_type, Numeric)
    assert disputed_amount_type.precision == 12
    assert disputed_amount_type.scale == 2

    currency_col = tables["cases"].c.currency
    assert isinstance(currency_col.type, CHAR)
    assert currency_col.type.length == 3
    assert currency_col.default.arg == "INR"
    assert tables["cases"].c.status.default.arg == "open"

    # BigInteger file size & CHAR(64) digests
    assert isinstance(tables["documents"].c.file_size_bytes.type, BigInteger)
    assert isinstance(tables["documents"].c.sha256_hash.type, CHAR)
    assert tables["documents"].c.sha256_hash.type.length == 64
    assert isinstance(tables["user_sessions"].c.refresh_token_hash.type, CHAR)
    assert tables["user_sessions"].c.refresh_token_hash.type.length == 64


def test_nullability_rules() -> None:
    tables = Base.metadata.tables

    assert tables["users"].c.email.nullable is False
    assert tables["users"].c.password_hash.nullable is False
    assert tables["users"].c.full_name.nullable is False
    assert tables["users"].c.is_active.nullable is False

    assert tables["user_sessions"].c.revoked_at.nullable is True
    assert tables["user_sessions"].c.revocation_reason.nullable is True
    assert tables["user_sessions"].c.replaced_by_session_id.nullable is True
    assert tables["user_sessions"].c.user_agent.nullable is True
    assert tables["user_sessions"].c.ip_address.nullable is True

    assert tables["cases"].c.order_reference.nullable is True
    assert tables["cases"].c.disputed_amount.nullable is True
    assert tables["cases"].c.incident_date.nullable is True
    assert tables["cases"].c.desired_resolution.nullable is True
    assert tables["cases"].c.title.nullable is False
    assert tables["cases"].c.description.nullable is False

    assert tables["case_status_history"].c.changed_by_user_id.nullable is True
    assert tables["case_status_history"].c.from_status.nullable is True
    assert tables["case_status_history"].c.to_status.nullable is False
    assert tables["case_status_history"].c.note.nullable is True

    assert tables["documents"].c.notes.nullable is True
    assert tables["case_communications"].c.contact_person.nullable is True
    assert tables["case_communications"].c.external_reference.nullable is True
    assert tables["pending_file_deletions"].c.last_error.nullable is True


def test_foreign_keys_and_composite_ownership_constraints() -> None:
    tables = Base.metadata.tables

    # cases has composite unique constraint (id, user_id)
    case_unique_sets = {
        tuple(col.name for col in c.columns)
        for c in tables["cases"].constraints
        if isinstance(c, UniqueConstraint)
    }
    assert ("id", "user_id") in case_unique_sets

    # documents enforces composite ownership FK (case_id, user_id) -> cases(id, user_id)
    doc_fks = list(tables["documents"].foreign_key_constraints)
    assert len(doc_fks) == 1
    assert [col.name for col in doc_fks[0].columns] == ["case_id", "user_id"]
    assert [el.target_fullname for el in doc_fks[0].elements] == [
        "cases.id",
        "cases.user_id",
    ]
    assert doc_fks[0].ondelete == "CASCADE"

    # case_communications enforces composite ownership FK (case_id, user_id) -> cases(id, user_id)
    comm_fks = list(tables["case_communications"].foreign_key_constraints)
    assert len(comm_fks) == 1
    assert [col.name for col in comm_fks[0].columns] == ["case_id", "user_id"]
    assert [el.target_fullname for el in comm_fks[0].elements] == [
        "cases.id",
        "cases.user_id",
    ]
    assert comm_fks[0].ondelete == "CASCADE"

    # case_status_history FK behaviors
    history_fks = {
        tuple(col.name for col in fk.columns): fk
        for fk in tables["case_status_history"].foreign_key_constraints
    }
    assert history_fks[("case_id",)].ondelete == "CASCADE"
    assert history_fks[("changed_by_user_id",)].ondelete == "SET NULL"

    # user_sessions FK behaviors
    session_fks = {
        tuple(col.name for col in fk.columns): fk
        for fk in tables["user_sessions"].foreign_key_constraints
    }
    assert session_fks[("user_id",)].ondelete == "CASCADE"
    assert session_fks[("replaced_by_session_id",)].ondelete == "SET NULL"


def test_unique_and_check_constraints_defined() -> None:
    tables = Base.metadata.tables

    def check_names(table_name: str) -> set[str]:
        return {
            c.name
            for c in tables[table_name].constraints
            if isinstance(c, CheckConstraint) and c.name is not None
        }

    def unique_names(table_name: str) -> set[str]:
        return {
            c.name
            for c in tables[table_name].constraints
            if isinstance(c, UniqueConstraint) and c.name is not None
        }

    assert "ck_users_email_lowercase" in check_names("users")
    assert "ck_user_sessions_revocation_reason_valid" in check_names("user_sessions")
    assert {
        "ck_cases_category_valid",
        "ck_cases_status_valid",
        "ck_cases_priority_valid",
        "ck_cases_disputed_amount_non_negative",
        "ck_cases_currency_iso_format",
    }.issubset(check_names("cases"))
    assert {
        "ck_documents_file_size_positive",
        "ck_documents_document_type_valid",
    }.issubset(check_names("documents"))
    assert {
        "ck_case_status_history_from_status_valid",
        "ck_case_status_history_to_status_valid",
    }.issubset(check_names("case_status_history"))
    assert {
        "ck_case_communications_channel_valid",
        "ck_case_communications_direction_valid",
    }.issubset(check_names("case_communications"))
    assert "ck_pending_file_deletions_attempt_count_non_negative" in check_names(
        "pending_file_deletions"
    )

    assert "uq_users_email" in unique_names("users")
    assert "uq_user_sessions_refresh_token_hash" in unique_names("user_sessions")
    assert "uq_cases_id_user_id" in unique_names("cases")
    assert "uq_documents_storage_key" in unique_names("documents")
    assert "uq_pending_file_deletions_storage_key" in unique_names(
        "pending_file_deletions"
    )


def test_relationships_and_no_redundant_indexes() -> None:
    user_rels = set(inspect(User).relationships.keys())
    assert {"sessions", "cases"} == user_rels

    case_rels = set(inspect(Case).relationships.keys())
    assert {"user", "documents", "status_history", "communications"} == case_rels

    assert "case" in inspect(Document).relationships.keys()
    assert "case" in inspect(CaseCommunication).relationships.keys()
    assert {"case", "changed_by_user"} == set(
        inspect(CaseStatusHistory).relationships.keys()
    )
    assert {"user", "replaced_by_session"} == set(
        inspect(UserSession).relationships.keys()
    )

    # Confirm no redundant standalone indexes on documents(user_id) or users(email)
    doc_indexes = {idx.name for idx in Base.metadata.tables["documents"].indexes}
    assert doc_indexes == {"ix_documents_case_id_created_at_desc"}
    assert Base.metadata.tables["users"].indexes == set()


def test_case_status_transition_matrix() -> None:
    assert set(ALLOWED_CASE_STATUS_TRANSITIONS.keys()) == set(CaseStatus)
    assert ALLOWED_CASE_STATUS_TRANSITIONS[CaseStatus.DRAFT] == frozenset(
        {CaseStatus.OPEN, CaseStatus.CLOSED}
    )
    assert ALLOWED_CASE_STATUS_TRANSITIONS[CaseStatus.OPEN] == frozenset(
        {
            CaseStatus.IN_PROGRESS,
            CaseStatus.AWAITING_MERCHANT,
            CaseStatus.ESCALATED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
        }
    )
    assert ALLOWED_CASE_STATUS_TRANSITIONS[CaseStatus.RESOLVED] == frozenset(
        {CaseStatus.IN_PROGRESS, CaseStatus.CLOSED}
    )
    assert ALLOWED_CASE_STATUS_TRANSITIONS[CaseStatus.CLOSED] == frozenset()


@pytest.fixture
def pg_test_session() -> Generator[Session, None, None]:
    """Create schema temporarily on dedicated TEST_DATABASE_URL and tear down cleanly."""
    settings = Settings()
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not configured; skipping PostgreSQL ORM test.")
    if settings.database_url and settings.test_database_url == settings.database_url:
        pytest.fail("TEST_DATABASE_URL must be isolated from DATABASE_URL.")

    engine = create_db_engine(settings.test_database_url)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_postgres_composite_ownership_and_constraints(pg_test_session: Session) -> None:
    owner = User(
        email="owner@example.com",
        password_hash="hashed_pw",
        full_name="Owner User",
    )
    other_user = User(
        email="other@example.com",
        password_hash="hashed_pw",
        full_name="Other User",
    )
    pg_test_session.add_all([owner, other_user])
    pg_test_session.flush()

    case = Case(
        user_id=owner.id,
        title="Warranty repair denied",
        category=CaseCategory.WARRANTY_DISPUTE.value,
        priority=CasePriority.HIGH.value,
        merchant_name="ElectroMart",
        disputed_amount=Decimal("14999.50"),
        description="Display stopped working within warranty window.",
    )
    pg_test_session.add(case)
    pg_test_session.flush()

    # Defaults applied
    assert case.status == CaseStatus.OPEN.value
    assert case.currency == "INR"

    # Valid document & communication attached to same owner
    doc = Document(
        case_id=case.id,
        user_id=owner.id,
        original_filename="invoice.pdf",
        storage_key=f"{owner.id}/{case.id}/{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        file_size_bytes=1024,
        sha256_hash="a" * 64,
        document_type=DocumentType.INVOICE.value,
    )
    comm = CaseCommunication(
        case_id=case.id,
        user_id=owner.id,
        channel=CommunicationChannel.EMAIL.value,
        direction=CommunicationDirection.OUTBOUND.value,
        subject="Requested warranty service",
        summary="Sent invoice copy to support.",
        communicated_at=datetime.now(timezone.utc),
    )
    history = CaseStatusHistory(
        case_id=case.id,
        changed_by_user_id=owner.id,
        from_status=None,
        to_status=CaseStatus.OPEN.value,
        note="Initial case filing",
    )
    session_row = UserSession(
        user_id=owner.id,
        token_family_id=uuid.uuid4(),
        refresh_token_hash="b" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    cleanup_row = PendingFileDeletion(
        storage_key=f"stale/{uuid.uuid4()}.pdf",
    )
    pg_test_session.add_all([doc, comm, history, session_row, cleanup_row])
    pg_test_session.commit()

    # Cross-owner Document must fail composite FK (case_id, user_id) -> cases(id, user_id)
    cross_owner_doc = Document(
        case_id=case.id,
        user_id=other_user.id,
        original_filename="hijack.pdf",
        storage_key=f"{other_user.id}/{case.id}/{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        file_size_bytes=512,
        sha256_hash="c" * 64,
    )
    pg_test_session.add(cross_owner_doc)
    with pytest.raises(IntegrityError):
        pg_test_session.commit()
    pg_test_session.rollback()

    # Cross-owner CaseCommunication must fail composite FK
    cross_owner_comm = CaseCommunication(
        case_id=case.id,
        user_id=other_user.id,
        channel=CommunicationChannel.PHONE.value,
        direction=CommunicationDirection.INBOUND.value,
        subject="Unauthorized log",
        summary="Should be rejected by DB constraint.",
        communicated_at=datetime.now(timezone.utc),
    )
    pg_test_session.add(cross_owner_comm)
    with pytest.raises(IntegrityError):
        pg_test_session.commit()
    pg_test_session.rollback()
