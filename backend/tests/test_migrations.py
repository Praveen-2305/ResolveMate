from collections.abc import Generator
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import Engine, inspect, make_url, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.database import create_db_engine, create_session_factory
from app.models import (
    Case,
    CaseCategory,
    CaseCommunication,
    CaseStatus,
    CaseStatusHistory,
    CommunicationChannel,
    CommunicationDirection,
    Document,
    DocumentType,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
EXPECTED_APP_TABLES = {
    "users",
    "user_sessions",
    "cases",
    "documents",
    "case_status_history",
    "case_communications",
    "pending_file_deletions",
}


def _normalize_db_target(raw_url: str) -> tuple[str, int | None, str | None]:
    parsed = make_url(raw_url)
    host = (parsed.host or "").lower()
    if host in {"127.0.0.1", "::1"}:
        host = "localhost"
    return (host, parsed.port, parsed.database)


def _build_test_alembic_config(test_database_url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = test_database_url
    return cfg


def _reset_test_database(engine: Engine) -> None:
    """Drop all tables and trigger artifacts on TEST_DATABASE_URL only."""
    with engine.begin() as conn:
        for table_name in (
            "documents",
            "case_status_history",
            "case_communications",
            "user_sessions",
            "cases",
            "users",
            "pending_file_deletions",
            "alembic_version",
        ):
            conn.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE"))
        conn.execute(
            text("DROP FUNCTION IF EXISTS prevent_case_status_history_mutation() CASCADE")
        )


@pytest.fixture
def migrated_test_db() -> Generator[tuple[Engine, Config], None, None]:
    """Run Alembic migrations strictly against TEST_DATABASE_URL and clean up afterward."""
    settings = Settings()
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not configured; skipping migration tests.")

    if settings.database_url:
        assert settings.test_database_url != settings.database_url, (
            "TEST_DATABASE_URL must be different from DATABASE_URL."
        )
        assert _normalize_db_target(settings.test_database_url) != _normalize_db_target(
            settings.database_url
        ), "TEST_DATABASE_URL must not point to the same PostgreSQL database as DATABASE_URL."

    engine = create_db_engine(settings.test_database_url)
    alembic_cfg = _build_test_alembic_config(settings.test_database_url)

    _reset_test_database(engine)
    command.upgrade(alembic_cfg, "head")
    try:
        yield engine, alembic_cfg
    finally:
        _reset_test_database(engine)
        engine.dispose()


def test_alembic_upgrade_creates_tables_trigger_and_function(
    migrated_test_db: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_test_db

    table_names = set(inspect(engine).get_table_names())
    assert EXPECTED_APP_TABLES.issubset(table_names)
    assert "alembic_version" in table_names

    with engine.connect() as conn:
        trigger_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_trigger t
                JOIN pg_class c ON c.oid = t.tgrelid
                WHERE c.relname = 'case_status_history'
                  AND t.tgname = 'trg_case_status_history_append_only'
                  AND NOT t.tgisinternal
                """
            )
        ).scalar_one()
        assert trigger_count == 1

        function_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_proc
                WHERE proname = 'prevent_case_status_history_mutation'
                """
            )
        ).scalar_one()
        assert function_count == 1


def test_case_status_history_rejects_direct_update_and_delete(
    migrated_test_db: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_test_db
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        user = User(
            email="audit-user@example.com",
            password_hash="hashed_pw",
            full_name="Audit User",
        )
        session.add(user)
        session.flush()

        case = Case(
            user_id=user.id,
            title="Refund delayed 30 days",
            category=CaseCategory.REFUND_DELAY.value,
            merchant_name="ShopKart",
            disputed_amount=Decimal("2499.00"),
            description="Returned item weeks ago; refund still pending.",
        )
        session.add(case)
        session.flush()

        history = CaseStatusHistory(
            case_id=case.id,
            changed_by_user_id=user.id,
            from_status=None,
            to_status=CaseStatus.OPEN.value,
            note="Initial filing",
        )
        session.add(history)
        session.commit()
        history_id = history.id

    with session_factory() as session:
        with pytest.raises(DBAPIError) as update_exc:
            session.execute(
                text("UPDATE case_status_history SET note = 'tampered' WHERE id = :id"),
                {"id": history_id},
            )
            session.commit()
        assert "append-only" in str(update_exc.value).lower()
        session.rollback()

        with pytest.raises(DBAPIError) as delete_exc:
            session.execute(
                text("DELETE FROM case_status_history WHERE id = :id"),
                {"id": history_id},
            )
            session.commit()
        assert "append-only" in str(delete_exc.value).lower()
        session.rollback()


def test_parent_case_delete_cascades_and_user_deactivation_preserves_history(
    migrated_test_db: tuple[Engine, Config],
) -> None:
    engine, _ = migrated_test_db
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        user = User(
            email="cascade-user@example.com",
            password_hash="hashed_pw",
            full_name="Cascade User",
        )
        session.add(user)
        session.flush()

        case_to_delete = Case(
            user_id=user.id,
            title="Case to delete",
            category=CaseCategory.BILLING_ISSUE.value,
            merchant_name="TelcoMax",
            description="Double billed in November.",
        )
        case_to_keep = Case(
            user_id=user.id,
            title="Case to preserve on user deactivation",
            category=CaseCategory.WARRANTY_DISPUTE.value,
            merchant_name="LaptopHub",
            description="Keyboard failure under warranty.",
        )
        session.add_all([case_to_delete, case_to_keep])
        session.flush()

        session.add_all(
            [
                CaseStatusHistory(
                    case_id=case_to_delete.id,
                    changed_by_user_id=user.id,
                    from_status=None,
                    to_status=CaseStatus.OPEN.value,
                    note="Opened case 1",
                ),
                Document(
                    case_id=case_to_delete.id,
                    user_id=user.id,
                    original_filename="bill.pdf",
                    storage_key=f"{user.id}/{case_to_delete.id}/{uuid.uuid4()}.pdf",
                    content_type="application/pdf",
                    file_size_bytes=512,
                    sha256_hash="d" * 64,
                    document_type=DocumentType.INVOICE.value,
                ),
                CaseCommunication(
                    case_id=case_to_delete.id,
                    user_id=user.id,
                    channel=CommunicationChannel.EMAIL.value,
                    direction=CommunicationDirection.OUTBOUND.value,
                    subject="Billing dispute",
                    summary="Requested reversal.",
                    communicated_at=datetime.now(timezone.utc),
                ),
                CaseStatusHistory(
                    case_id=case_to_keep.id,
                    changed_by_user_id=user.id,
                    from_status=None,
                    to_status=CaseStatus.OPEN.value,
                    note="Opened case 2",
                ),
            ]
        )
        session.commit()
        user_id = user.id
        delete_case_id = case_to_delete.id
        keep_case_id = case_to_keep.id

    # Deleting a parent Case cascades to its history, documents, and communications
    with session_factory() as session:
        target_case = session.get(Case, delete_case_id)
        assert target_case is not None
        session.delete(target_case)
        session.commit()

    with session_factory() as session:
        assert session.get(Case, delete_case_id) is None
        assert (
            session.query(CaseStatusHistory)
            .filter(CaseStatusHistory.case_id == delete_case_id)
            .count()
            == 0
        )
        assert (
            session.query(Document).filter(Document.case_id == delete_case_id).count()
            == 0
        )
        assert (
            session.query(CaseCommunication)
            .filter(CaseCommunication.case_id == delete_case_id)
            .count()
            == 0
        )

        # User deactivation preserves case_status_history and changed_by_user_id
        owner = session.get(User, user_id)
        assert owner is not None
        owner.is_active = False
        session.commit()

        preserved_history = (
            session.query(CaseStatusHistory)
            .filter(CaseStatusHistory.case_id == keep_case_id)
            .one()
        )
        assert preserved_history.changed_by_user_id == user_id


def test_alembic_downgrade_and_reupgrade(
    migrated_test_db: tuple[Engine, Config],
) -> None:
    engine, alembic_cfg = migrated_test_db

    # Downgrade to base
    command.downgrade(alembic_cfg, "base")

    tables_after_downgrade = set(inspect(engine).get_table_names())
    assert EXPECTED_APP_TABLES.isdisjoint(tables_after_downgrade)

    with engine.connect() as conn:
        trigger_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_trigger
                WHERE tgname = 'trg_case_status_history_append_only'
                """
            )
        ).scalar_one()
        assert trigger_count == 0

        function_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_proc
                WHERE proname = 'prevent_case_status_history_mutation'
                """
            )
        ).scalar_one()
        assert function_count == 0

    # Re-upgrade to head
    command.upgrade(alembic_cfg, "head")

    tables_after_reupgrade = set(inspect(engine).get_table_names())
    assert EXPECTED_APP_TABLES.issubset(tables_after_reupgrade)

    with engine.connect() as conn:
        trigger_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_trigger t
                JOIN pg_class c ON c.oid = t.tgrelid
                WHERE c.relname = 'case_status_history'
                  AND t.tgname = 'trg_case_status_history_append_only'
                  AND NOT t.tgisinternal
                """
            )
        ).scalar_one()
        assert trigger_count == 1
