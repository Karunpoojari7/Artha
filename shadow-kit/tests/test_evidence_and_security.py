"""Tests for evidence integrity, tamper detection, path traversal, webhook HMAC, and API RBAC."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SHADOW_ROOT.parent
for _p in (str(_SHADOW_ROOT), str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.evidence.integrity import verify_integrity_manifest
from app.main import create_shadow_app
from app.security.webhook_security import (
    ReplayNonceStore,
    WebhookSecurityError,
    verify_webhook_signature,
)


def test_webhook_hmac_freshness_and_replay_protection() -> None:
    import hashlib
    import hmac

    secret = "webhook-hmac-secret-123"
    store = ReplayNonceStore()
    body = b'{"tx":"1"}'
    ts = int(time.time())
    nonce = "nonce-abc-1"
    sig = hmac.new(secret.encode(), f"{ts}.{nonce}.".encode() + body, hashlib.sha256).hexdigest()

    verify_webhook_signature(
        raw_body=body,
        signature_hex=sig,
        timestamp_epoch=ts,
        nonce=nonce,
        secret=secret,
        nonce_store=store,
        now=float(ts),
    )

    with pytest.raises(WebhookSecurityError, match="WEBHOOK_REPLAY_DETECTED"):
        verify_webhook_signature(
            raw_body=body,
            signature_hex=sig,
            timestamp_epoch=ts,
            nonce=nonce,
            secret=secret,
            nonce_store=store,
            now=float(ts),
        )

    with pytest.raises(WebhookSecurityError, match="WEBHOOK_SIGNATURE_INVALID"):
        verify_webhook_signature(
            raw_body=body,
            signature_hex="0" * 64,
            timestamp_epoch=ts,
            nonce="nonce-abc-2",
            secret=secret,
            nonce_store=store,
            now=float(ts),
        )


def test_admin_api_auth_path_traversal_and_evidence_tamper_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_dir = tmp_path / "local_data"
    config_dir = tmp_path / "config"
    output_dir = tmp_path / "output"
    local_dir.mkdir()
    config_dir.mkdir()
    output_dir.mkdir()

    (local_dir / "sample.csv").write_text(
        (_SHADOW_ROOT / "sample_data" / "synthetic_bank_transactions.csv").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (config_dir / "map.json").write_text(
        (_SHADOW_ROOT / "config" / "generic_bank_csv.example.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    monkeypatch.setenv("SHADOW_HASH_SECRET", "api-test-hmac-secret-12345")
    monkeypatch.setenv("SHADOW_ADMIN_TOKEN", "admin-token-xyz")
    monkeypatch.setenv("SHADOW_OPERATOR_TOKEN", "op-token-xyz")
    monkeypatch.setenv("SHADOW_LOCAL_DATA_DIR", str(local_dir))
    monkeypatch.setenv("SHADOW_OUTPUT_DIR", str(output_dir))

    from app.config import get_shadow_settings

    get_shadow_settings.cache_clear()
    client = TestClient(create_shadow_app())

    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200

    approval = json.loads(
        (_SHADOW_ROOT / "sample_data" / "sample_approval.json").read_text(encoding="utf-8")
    )

    # Unauthenticated rejected
    assert (
        client.post(
            "/api/v1/evaluations",
            json={"dataset_filename": "sample.csv", "mapping_filename": "map.json", "approval": approval},
        ).status_code
        == 401
    )

    # Path traversal blocked
    r_trav = client.post(
        "/api/v1/datasets/validate",
        headers={"Authorization": "Bearer admin-token-xyz"},
        json={"dataset_filename": "../secret.csv", "mapping_filename": "map.json", "approval": approval},
    )
    assert r_trav.status_code == 400

    # End-to-end evaluation via API
    r_eval = client.post(
        "/api/v1/evaluations",
        headers={"Authorization": "Bearer admin-token-xyz"},
        json={"dataset_filename": "sample.csv", "mapping_filename": "map.json", "approval": approval},
    )
    assert r_eval.status_code == 201, r_eval.text
    eval_id = r_eval.json()["evaluation_id"]

    # Org isolation: operator from another org cannot read evaluation
    r_iso = client.get(
        f"/api/v1/evaluations/{eval_id}/summary",
        headers={"Authorization": "Bearer op-token-xyz", "X-Shadow-Org": "other_bank"},
    )
    assert r_iso.status_code == 403

    # Verify integrity passes before tampering
    r_ver = client.post(
        f"/api/v1/evaluations/{eval_id}/verify",
        headers={"Authorization": "Bearer admin-token-xyz"},
    )
    assert r_ver.status_code == 200
    assert r_ver.json()["valid"] is True

    # Tamper with evidence_bundle.jsonl -> verification fails
    bundle_path = output_dir / eval_id / "evidence_bundle.jsonl"
    bundle_path.write_text(bundle_path.read_text(encoding="utf-8") + '{"tampered":true}\n', encoding="utf-8")
    valid, errors = verify_integrity_manifest(output_dir / eval_id)
    assert valid is False
    assert any("SHA-256 mismatch" in e for e in errors)
    get_shadow_settings.cache_clear()
