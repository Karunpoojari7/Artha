"""Stage 02 infrastructure tests: schema validation, DB persistence, migrations, rate limits, redaction, and health."""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.core.logging import RedactingPlainFormatter
from app.models import ScamModelVersion, ScamScan
from app.modules.artha_scam_detection.router import scam_scan_rate_limiter
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker


def _register_and_login(client: TestClient, email: str) -> str:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "display_name": "Infra Tester"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!2026"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_module_health_and_schema_validation(client: TestClient):
    health = client.get("/v1/scam-detection/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["module"] == "artha_scam_detection"
    assert body["engine_version"] == "m1-1.0.0"

    token = _register_and_login(client, "schema@artha.local")
    headers = {"Authorization": f"Bearer {token}"}

    # Reject control characters in URL
    bad_url = client.post(
        "/v1/scam-detection/url",
        json={"url": "https://example.com/\x00bad"},
        headers=headers,
    )
    assert bad_url.status_code == 422

    # Reject oversized message (>10,000 chars)
    oversized = client.post(
        "/v1/scam-detection/message",
        json={"message_text": "a" * 10001, "channel": "sms"},
        headers=headers,
    )
    assert oversized.status_code == 422

    # Reject unsupported channel
    bad_channel = client.post(
        "/v1/scam-detection/message",
        json={"message_text": "Verify your account", "channel": "pigeon"},
        headers=headers,
    )
    assert bad_channel.status_code == 422


def test_persistence_model_version_retention_and_log_redaction(
    client: TestClient, test_engine, caplog
):
    scam_scan_rate_limiter.reset()
    token = _register_and_login(client, "persist@artha.local")
    headers = {"Authorization": f"Bearer {token}"}

    caplog.set_level(logging.INFO, logger="artha.scam_detection")
    res = client.post(
        "/v1/scam-detection/message",
        json={
            "message_text": "Your OTP: 654321 for account 987654321012. Share OTP immediately.",
            "channel": "sms",
        },
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["analysis_status"] == "completed"
    assert data["retention_expires_at"] is not None

    # Verify DB persistence of ScamScan + ScamModelVersion
    Session = sessionmaker(bind=test_engine)
    with Session() as db:
        scans = db.execute(select(ScamScan)).scalars().all()
        assert len(scans) == 1
        assert scans[0].retention_expires_at is not None
        assert "654321" not in (scans[0].redacted_preview or "")

        versions = db.execute(select(ScamModelVersion)).scalars().all()
        assert len(versions) == 1
        assert versions[0].engine_version == "m1-1.0.0"

    # Verify logs never contain raw OTP or raw account number
    formatter = RedactingPlainFormatter()
    formatted_logs = "\n".join(formatter.format(rec) for rec in caplog.records)
    assert "654321" not in formatted_logs
    assert "987654321012" not in formatted_logs


def test_rate_limiting_enforced_per_user(client: TestClient, monkeypatch):
    scam_scan_rate_limiter.reset()
    monkeypatch.setattr(scam_scan_rate_limiter._fallback, "max_requests", 2)
    token = _register_and_login(client, "ratelimit@artha.local")
    headers = {"Authorization": f"Bearer {token}"}

    for _ in range(2):
        ok = client.post(
            "/v1/scam-detection/url",
            json={"url": "https://www.sbi.co.in", "include_threat_intel": False},
            headers=headers,
        )
        assert ok.status_code == 200

    blocked = client.post(
        "/v1/scam-detection/url",
        json={"url": "https://www.sbi.co.in", "include_threat_intel": False},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    scam_scan_rate_limiter.reset()


def test_alembic_migrations_0015_and_0016_upgrade_and_downgrade(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "alembic_m1.sqlite"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("ARTHA_DATABASE_URL", db_url)

    repo_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(repo_root / "backend" / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(repo_root / "backend" / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    eng = create_engine(db_url)
    tables = set(inspect(eng).get_table_names())
    assert {"scam_scans", "scam_scan_indicators", "scam_scan_feedback", "scam_model_versions"}.issubset(tables)
    eng.dispose()

    # Verify clean downgrade to 0014 and re-upgrade to head
    command.downgrade(alembic_cfg, "0014_outbox_and_idempotency")
    eng2 = create_engine(db_url)
    tables_after_down = set(inspect(eng2).get_table_names())
    assert "scam_scans" not in tables_after_down
    assert "scam_model_versions" not in tables_after_down
    eng2.dispose()

    command.upgrade(alembic_cfg, "head")
    eng3 = create_engine(db_url)
    assert "scam_scans" in set(inspect(eng3).get_table_names())
    eng3.dispose()
