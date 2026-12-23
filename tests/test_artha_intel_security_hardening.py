"""Milestone 14.1 security hardening tests: HMAC fingerprints, AEAD, evidence verification, concurrency."""

from __future__ import annotations

import base64
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, IntelIndicator, User
from app.modules.artha_intel.crypto import (
    AEAD_PREFIX,
    IntelKeyring,
    all_candidate_fingerprints,
    compute_keyed_fingerprint,
    decrypt_sensitive_indicator_value,
    encrypt_sensitive_indicator_value,
    legacy_sha256_fingerprint,
    rekey_sensitive_indicator_value,
)


def _auth(client: TestClient, test_engine, *, email: str, role: str = "analyst") -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    if role != "customer":
        with Session(test_engine) as session:
            u = session.scalar(select(User).where(User.email == email))
            assert u is not None
            u.role = role
            session.commit()
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_keyed_hmac_and_aead_encryption_rotation() -> None:
    k1 = os.urandom(32)
    k2 = os.urandom(32)
    kr_v1 = IntelKeyring(
        active_hmac_kid="hmac-1",
        hmac_keys={"hmac-1": k1},
        active_aead_kid="aead-1",
        aead_keys={"aead-1": k1},
    )
    kr_v2 = IntelKeyring(
        active_hmac_kid="hmac-2",
        hmac_keys={"hmac-1": k1, "hmac-2": k2},
        active_aead_kid="aead-2",
        aead_keys={"aead-1": k1, "aead-2": k2},
    )

    fp_v1 = compute_keyed_fingerprint("bank_account", "123456789012", keyring=kr_v1)
    fp_v2 = compute_keyed_fingerprint("bank_account", "123456789012", keyring=kr_v2)
    fp_leg = legacy_sha256_fingerprint("bank_account", "123456789012")
    assert fp_v1 != fp_leg
    assert fp_v1 != fp_v2

    candidates = all_candidate_fingerprints("bank_account", "123456789012", keyring=kr_v2)
    assert fp_v1 in candidates
    assert fp_v2 in candidates
    assert fp_leg in candidates

    aad = "user-1:bank_account"
    ct_v1 = encrypt_sensitive_indicator_value("bank_account", "123456789012", aad=aad, keyring=kr_v1)
    assert ct_v1.startswith(f"{AEAD_PREFIX}aead-1:")
    assert "123456789012" not in ct_v1
    assert decrypt_sensitive_indicator_value(ct_v1, aad=aad, keyring=kr_v2) == "123456789012"

    # Tampered AAD must fail authentication
    with pytest.raises(ValueError):
        decrypt_sensitive_indicator_value(ct_v1, aad="other-user:bank_account", keyring=kr_v2)

    # Rekey to aead-2
    ct_v2 = rekey_sensitive_indicator_value(
        ct_v1, indicator_type="bank_account", aad=aad, keyring=kr_v2
    )
    assert ct_v2.startswith(f"{AEAD_PREFIX}aead-2:")
    assert decrypt_sensitive_indicator_value(ct_v2, aad=aad, keyring=kr_v2) == "123456789012"
    assert len(base64.b64encode(k1)) > 0


def test_evidence_backed_verification_concurrency_and_relationship_integrity(
    client: TestClient, test_engine
) -> None:
    analyst = _auth(client, test_engine, email="hard_analyst@artha.local", role="analyst")
    cust = _auth(client, test_engine, email="hard_cust@artha.local", role="customer")

    ind = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "phone",
            "indicator_value": "+919876543210",
            "source_type": "analyst_submitted",
            "source_name": "manual_intake",
        },
        headers=analyst,
    )
    assert ind.status_code == 201
    ind_id = ind.json()["id"]
    assert ind.json()["protected_value"] == "+91****10"

    # Raw sensitive phone number must NOT appear in DB indicator_value column (AES-GCM encrypted)
    with Session(test_engine) as db:
        row = db.get(IntelIndicator, uuid.UUID(ind_id))
        assert row is not None
        assert row.indicator_value.startswith(AEAD_PREFIX)
        assert "9876543210" not in row.indicator_value

    # Verification without reason -> 422 VERIFICATION_REASON_REQUIRED
    no_reason = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={"new_status": "VERIFIED"},
        headers=analyst,
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "VERIFICATION_REASON_REQUIRED"

    # Verification with reason but NO supporting evidence/basis -> 422 VERIFICATION_BASIS_REQUIRED
    no_basis = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={"new_status": "VERIFIED", "reason": "Looks suspicious to me"},
        headers=analyst,
    )
    assert no_basis.status_code == 422
    assert no_basis.json()["error"]["code"] == "VERIFICATION_BASIS_REQUIRED"

    # Customer cannot reject or verify
    assert (
        client.post(
            f"/v1/intel/indicators/{ind_id}/lifecycle",
            json={"new_status": "REJECTED", "reason": "Unauthorized attempt"},
            headers=cust,
        ).status_code
        == 403
    )

    # Valid evidence-backed verification preserves original provenance
    ver = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={
            "new_status": "VERIFIED",
            "reason": "Corroborated with synthetic case evidence",
            "basis": "analyst_corroboration",
            "expected_current_status": "NEW",
        },
        headers=analyst,
    )
    assert ver.status_code == 200
    ver_body = ver.json()
    assert ver_body["source_name"] == "manual_intake"
    assert ver_body["provenance_json"]["origin_immutable"]["source_name"] == "manual_intake"
    assert len(ver_body["provenance_json"]["verification_history"]) == 1

    # Stale expected_current_status -> 409 CONCURRENT_LIFECYCLE_CONFLICT
    stale = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={
            "new_status": "REJECTED",
            "reason": "Stale worker retry",
            "expected_current_status": "NEW",
        },
        headers=analyst,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "CONCURRENT_LIFECYCLE_CONFLICT"

    # Duplicate same-status transition -> 409 INVALID_LIFECYCLE_TRANSITION
    dup_tr = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={
            "new_status": "VERIFIED",
            "reason": "Duplicate verify",
            "basis": "analyst_corroboration",
        },
        headers=analyst,
    )
    assert dup_tr.status_code == 409

    # Expire indicator -> cannot be used to create new relationship (409 STALE_OR_REJECTED_INDICATOR)
    exp = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={"new_status": "EXPIRED", "reason": "TTL expired", "basis": "ttl_expired"},
        headers=analyst,
    )
    assert exp.status_code == 200

    dom = client.post(
        "/v1/intel/indicators",
        json={"indicator_type": "domain", "indicator_value": "stale-rel.example", "source_name": "test"},
        headers=analyst,
    ).json()
    bad_rel = client.post(
        "/v1/intel/relationships",
        json={
            "source_indicator_id": ind_id,
            "target_indicator_id": dom["id"],
            "relationship_type": "SHARED_INFRASTRUCTURE",
            "classification": "inferred",
            "source_name": "test",
            "provenance_ref": "ref-1",
        },
        headers=analyst,
    )
    assert bad_rel.status_code == 409
    assert bad_rel.json()["error"]["code"] == "STALE_OR_REJECTED_INDICATOR"

    with Session(test_engine) as db:
        audits = list(db.scalars(select(AuditEvent).where(AuditEvent.resource_id == ind_id)).all())
        assert len(audits) >= 3
