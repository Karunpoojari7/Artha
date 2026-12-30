"""Tests for keyed HMAC-SHA-256 pseudonymisation, tenant isolation, and approval governance."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
if str(_SHADOW_ROOT) not in sys.path:
    sys.path.insert(0, str(_SHADOW_ROOT))

from app.privacy.consent import ApprovalError, ApprovalRecord, verify_approval_record
from app.privacy.pseudonymization import SecretMissingError, hmac_pseudonymize
from app.privacy.redaction import redact_text


def test_hmac_pseudonymisation_tenant_isolation_and_missing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SHADOW_HASH_SECRET", raising=False)
    with pytest.raises(SecretMissingError):
        hmac_pseudonymize("CUST_001", organization_id="bank_a", namespace="cust")

    monkeypatch.setenv("SHADOW_HASH_SECRET", "super-strong-hmac-secret-key-01")
    p_bank_a = hmac_pseudonymize("CUST_001", organization_id="bank_a", namespace="cust")
    p_bank_b = hmac_pseudonymize("CUST_001", organization_id="bank_b", namespace="cust")
    assert p_bank_a != p_bank_b
    assert "CUST_001" not in p_bank_a
    assert p_bank_a.startswith("v1_")


def test_approval_governance_rejects_missing_revoked_and_expired() -> None:
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    with pytest.raises(ApprovalError, match="CONSENT_REQUIRED_OR_REVOKED"):
        verify_approval_record(None, now=now)

    base_kwargs = {
        "organization_id": "bank_a",
        "evaluation_id": "eval_1",
        "purpose": "Shadow test",
        "approved_scope": ["model2_shadow_replay"],
        "approval_ref": "REF-1",
        "effective_at": now - timedelta(days=1),
        "expires_at": now + timedelta(days=14),
        "retention_deadline": now + timedelta(days=28),
        "authorized_operator": "op1",
    }

    revoked = ApprovalRecord(status="revoked", **base_kwargs)
    with pytest.raises(ApprovalError, match="CONSENT_REQUIRED_OR_REVOKED"):
        verify_approval_record(revoked, now=now)

    expired = ApprovalRecord(
        status="active",
        **{**base_kwargs, "expires_at": now - timedelta(minutes=1)},
    )
    with pytest.raises(ApprovalError, match="CONSENT_REQUIRED_OR_REVOKED"):
        verify_approval_record(expired, now=now)

    valid = ApprovalRecord(status="active", **base_kwargs)
    assert verify_approval_record(valid, now=now).evaluation_id == "eval_1"

    redacted = redact_text("Contact user@example.com or 9876543210 acct 123456789012")
    assert "user@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "123456789012" not in redacted
