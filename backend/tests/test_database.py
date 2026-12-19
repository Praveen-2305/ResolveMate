from collections.abc import Generator
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import (
    check_database_connection,
    create_db_engine,
    create_session_factory,
    get_db,
)
from app.main import create_app
from app.models.base import NAMING_CONVENTION, Base


def _get_test_database_url() -> str | None:
    """Read TEST_DATABASE_URL from environment or backend/.env without hardcoding secrets."""
    return Settings().test_database_url


def test_declarative_base_has_naming_convention() -> None:
    assert Base.metadata.naming_convention == NAMING_CONVENTION
    assert set(Base.metadata.naming_convention.keys()) == {"ix", "uq", "ck", "fk", "pk"}


def test_get_settings_reads_pool_configuration() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://user:pass@localhost:5432/app_db",
        test_database_url="postgresql+psycopg://user:pass@localhost:5432/test_db",
        db_pool_size=8,
        db_max_overflow=12,
        db_pool_timeout=20,
        db_pool_recycle=900,
    )
    assert settings.db_pool_size == 8
    assert settings.db_max_overflow == 12
    assert settings.db_pool_timeout == 20
    assert settings.db_pool_recycle == 900


def test_create_db_engine_and_session_factory() -> None:
    engine = create_db_engine(
        "postgresql+psycopg://user:pass@localhost:5432/nonexistent_db",
        pool_size=3,
        max_overflow=4,
    )
    try:
        assert isinstance(engine, Engine)
        assert engine.pool.size() == 3  # type: ignore[attr-defined]
        assert engine.pool._pre_ping is True  # type: ignore[attr-defined]

        session_factory = create_session_factory(engine)
        session = session_factory()
        try:
            assert isinstance(session, Session)
        finally:
            session.close()
    finally:
        engine.dispose()


def test_get_db_closes_session_on_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    closed = False

    class DummySession:
        def close(self) -> None:
            nonlocal closed
            closed = True

    monkeypatch.setattr("app.core.database.get_engine", lambda: object())
    monkeypatch.setattr(
        "app.core.database.create_session_factory",
        lambda _engine: (lambda: DummySession()),
    )

    gen: Generator[Session, None, None] = get_db()
    session = next(gen)
    assert isinstance(session, DummySession)
    assert closed is False

    gen.close()
    assert closed is True


def test_health_returns_503_when_database_disconnected() -> None:
    db_settings = Settings(
        environment="test",
        database_url="postgresql+psycopg://user:pass@localhost:5432/unreachable_db",
    )
    app = create_app(db_settings)
    app.dependency_overrides[get_settings] = lambda: db_settings

    with patch("app.api.v1.health.check_database_connection", return_value=False):
        with TestClient(app) as client:
            response = client.get("/api/v1/health")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["database"] == "disconnected"


def test_dedicated_test_database_connectivity() -> None:
    test_db_url = _get_test_database_url()
    if not test_db_url:
        pytest.skip(
            "TEST_DATABASE_URL is not set in environment or backend/.env; skipping live PostgreSQL test."
        )

    engine = create_db_engine(test_db_url)
    try:
        assert check_database_connection(engine) is True

        session_factory = create_session_factory(engine)
        with session_factory() as session:
            result = session.execute(text("SELECT 1")).scalar_one()
            assert result == 1
    finally:
        engine.dispose()


def test_health_endpoint_with_dedicated_test_database() -> None:
    test_db_url = _get_test_database_url()
    if not test_db_url:
        pytest.skip(
            "TEST_DATABASE_URL is not set in environment or backend/.env; skipping live PostgreSQL health test."
        )

    db_settings = Settings(
        app_name="ResolveMate API Test",
        environment="test",
        database_url=test_db_url,
    )
    app = create_app(db_settings)
    app.dependency_overrides[get_settings] = lambda: db_settings

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
