"""Tests for health endpoints, security headers, correlation IDs, and error envelope."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.core import database as db_module
from app.core.errors import ArthaError
from app.main import create_app


def test_liveness_health(client: TestClient) -> None:
    response = client.get("/v1/health", headers={"X-Correlation-ID": "corr_test_123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "corr_test_123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"

    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "ARTHA"
    assert body["environment"] == "test"


def test_readiness_health_ok(client: TestClient) -> None:
    response = client.get("/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["dependencies"]["database"]["status"] == "healthy"


def test_readiness_health_degraded_without_leaking_dsn(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_engine = create_engine("postgresql+psycopg://secret_user:secret_pass@127.0.0.1:1/bad_db")
    monkeypatch.setattr(db_module, "engine", bad_engine)

    response = client.get("/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["database"]["status"] == "unavailable"
    assert "secret_pass" not in response.text
    assert "secret_user" not in response.text
    bad_engine.dispose()


def test_standard_error_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTHA_ENV", "test")
    app = create_app()

    @app.get("/v1/_test_error")
    def raise_artha_error() -> None:
        raise ArthaError(
            code="CONSENT_REQUIRED",
            message="A valid provider consent is required.",
            status_code=403,
        )

    with TestClient(app) as test_client:
        resp = test_client.get("/v1/_test_error", headers={"X-Correlation-ID": "corr_err_001"})
        assert resp.status_code == 403
        assert resp.json() == {
            "error": {
                "code": "CONSENT_REQUIRED",
                "message": "A valid provider consent is required.",
                "correlation_id": "corr_err_001",
            }
        }
