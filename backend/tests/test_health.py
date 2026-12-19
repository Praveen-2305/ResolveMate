from datetime import datetime
import json
import logging
import uuid

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import JsonFormatter


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "not_configured"
    assert data["app_name"] == "ResolveMate API Test"
    assert data["version"] == "0.1.0"
    assert data["environment"] == "test"
    # Ensure timestamp parses as valid ISO-8601 datetime
    parsed_ts = datetime.fromisoformat(data["timestamp"])
    assert parsed_ts.tzinfo is not None


def test_request_id_generated_when_missing(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None
    assert len(request_id) == 32
    uuid.UUID(request_id)


def test_request_id_preserved_when_provided(client: TestClient) -> None:
    custom_id = "client-trace-abc-123"
    response = client.get("/api/v1/health", headers={"X-Request-ID": custom_id})

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_id


def test_request_id_replaces_blank_or_oversized_header(client: TestClient) -> None:
    blank_resp = client.get("/api/v1/health", headers={"X-Request-ID": "   "})
    oversized_resp = client.get("/api/v1/health", headers={"X-Request-ID": "x" * 200})

    for resp in (blank_resp, oversized_resp):
        generated_id = resp.headers.get("X-Request-ID")
        assert generated_id is not None
        assert len(generated_id) == 32
        uuid.UUID(generated_id)


def test_request_id_included_in_structured_json_logs(
    client: TestClient, caplog
) -> None:
    custom_id = "log-corr-999"
    formatter = JsonFormatter()

    with caplog.at_level(logging.INFO, logger="resolvemate.http"):
        response = client.get("/api/v1/health", headers={"X-Request-ID": custom_id})

    assert response.status_code == 200
    http_records = [r for r in caplog.records if r.name == "resolvemate.http"]
    assert len(http_records) == 1

    # Capture formatted JSON while verifying the active request_id was present in the log message path
    assert http_records[0].method == "GET"
    assert http_records[0].path == "/api/v1/health"
    assert http_records[0].status_code == 200
    assert isinstance(http_records[0].duration_ms, float)

    # Confirm JsonFormatter emits valid JSON containing core fields and request_id
    formatted = json.loads(formatter.format(http_records[0]))
    assert formatted["level"] == "INFO"
    assert formatted["message"] == "Request completed"
    assert formatted["path"] == "/api/v1/health"
    assert formatted["request_id"] == custom_id


def test_settings_parses_comma_separated_origins() -> None:
    settings = Settings(allowed_origins="http://localhost:5173, https://app.example.com")
    assert settings.allowed_origins == ["http://localhost:5173", "https://app.example.com"]
