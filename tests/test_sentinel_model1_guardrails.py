"""Contract and security guardrail tests for SENTINEL evidence consumption and Model 1 SSRF/config."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.core.errors import ArthaError
from app.modules.artha_anomaly_detection.baseline_service import compute_baseline_snapshot
from app.modules.artha_anomaly_detection.detector import detect_transaction_anomalies
from app.modules.artha_anomaly_detection.feature_extractor import extract_anomaly_features
from app.modules.artha_intel.provider import validate_outbound_endpoint
from app.modules.artha_scam_detection.risk_aggregator import aggregate_risk, derive_classification
from intelligence.features import TxnRecord


def test_sentinel_evidence_namespaces_and_non_fraud_guardrails() -> None:
    # 1. Distinct source_module namespaces exist across SENTINEL / Model 1 / Model 2
    from app.models import AlertSourceReference

    ref_model1 = AlertSourceReference(
        alert_id=uuid.uuid4(),
        source_module="ARTHA_SCAM_DETECTION",
        source_ref_id=str(uuid.uuid4()),
    )
    ref_model2 = AlertSourceReference(
        alert_id=uuid.uuid4(),
        source_module="ARTHA_ANOMALY_DETECTION",
        source_ref_id=str(uuid.uuid4()),
    )
    ref_sentinel = AlertSourceReference(
        alert_id=uuid.uuid4(),
        source_module="ARTHA_SENTINEL",
        source_ref_id=str(uuid.uuid4()),
    )
    assert len({ref_model1.source_module, ref_model2.source_module, ref_sentinel.source_module}) == 3

    # 2. Model 2 preserves non-fraud framing and limitations across NORMAL and INSUFFICIENT_DATA
    base_time = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    target = TxnRecord(
        id=uuid.uuid4(),
        amount_minor=25_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="GROCERY_1",
        occurred_at=base_time + timedelta(days=10),
    )
    sparse_snap = compute_baseline_snapshot([], as_of=target.occurred_at, exclude_transaction_id=target.id)
    insuff_res = detect_transaction_anomalies(
        target, extract_anomaly_features(target, [], sparse_snap)
    )
    assert insuff_res.status == "INSUFFICIENT_DATA"
    assert insuff_res.anomaly_score is None
    assert any("does not confirm fraud" in lim.lower() for lim in insuff_res.limitations)

    priors = [
        TxnRecord(
            id=uuid.uuid4(),
            amount_minor=25_000,
            direction="debit",
            transaction_type="UPI",
            counterparty="GROCERY_1",
            occurred_at=base_time + timedelta(days=i),
        )
        for i in range(6)
    ]
    normal_snap = compute_baseline_snapshot(
        priors, as_of=target.occurred_at, exclude_transaction_id=target.id
    )
    normal_res = detect_transaction_anomalies(
        target, extract_anomaly_features(target, priors, normal_snap)
    )
    assert normal_res.status == "NORMAL"
    assert any("does not confirm fraud" in lim.lower() for lim in normal_res.limitations)


def test_model1_never_claims_guaranteed_safe_and_enforces_ssrf_and_disabled_providers() -> None:
    settings = get_settings()
    assert settings.web_risk_enabled is False

    # Model 1 clean/no-evidence classification must not claim guaranteed safety
    assert derive_classification("low", "sufficient_evidence") == "NO_KNOWN_THREATS_DETECTED"
    assert derive_classification("low", "provider_degraded") == "INCONCLUSIVE"
    agg = aggregate_risk(
        evidence_items=[],
        threat_intel_matches=0,
        threat_intel_status="unavailable",
        ml_probability=None,
        input_length=5,
        scam_category="unknown",
    )
    assert agg.classification == "INCONCLUSIVE"
    assert agg.uncertainty_state == "insufficient_evidence"

    # Outbound threat-intel SSRF checks reject private/loopback/metadata/http endpoints
    for unsafe in (
        "http://urlhaus-api.abuse.ch/v1/url/",
        "https://localhost/v1/lookup",
        "https://127.0.0.1/v1/lookup",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.1/internal",
    ):
        with pytest.raises(ArthaError):
            validate_outbound_endpoint(unsafe, allowed_hosts=frozenset({"urlhaus-api.abuse.ch"}))

    # Allowlisted HTTPS host passes
    validate_outbound_endpoint(
        "https://urlhaus-api.abuse.ch/v1/url/",
        allowed_hosts=frozenset({"urlhaus-api.abuse.ch"}),
    )
