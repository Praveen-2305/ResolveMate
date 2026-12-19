from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without relying on local .env files."""
    return Settings(
        _env_file=None,
        app_name="ResolveMate API Test",
        app_version="0.1.0",
        environment="test",
        debug=True,
        log_level="DEBUG",
        allowed_origins=["http://localhost:5173"],
        database_url=None,
        test_database_url=None,
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Create a FastAPI TestClient with overridden test settings."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
