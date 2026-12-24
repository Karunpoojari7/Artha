"""Shared domain primitives, identifiers, and module ownership definitions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class ArthaModule(StrEnum):
    GUARD = "artha_guard"
    CONNECT = "artha_connect"
    SENTINEL = "artha_sentinel"
    TRACE = "artha_trace"
    ALERT = "artha_alert"
    RESPONSE = "artha_response"
    INTEL = "artha_intel"


# Logical PostgreSQL table ownership per bounded context (enforced by convention & boundary tests)
MODULE_TABLE_OWNERSHIP: dict[ArthaModule, tuple[str, ...]] = {
    ArthaModule.GUARD: (
        "users",
        "refresh_tokens",
        "external_identities",
        "oidc_states",
        "otp_challenges",
        "user_passkeys",
        "user_totp_factors",
        "user_recovery_codes",
        "auth_security_events",
        "audit_events",
    ),
    ArthaModule.CONNECT: (
        "financial_connections",
        "consents",
        "consent_events",
        "bank_accounts",
        "import_batches",
        "raw_transaction_records",
        "transactions",
    ),
    ArthaModule.SENTINEL: (
        "risk_assessments",
        "detection_findings",
        "detection_rules",
        "assessment_evidence_refs",
        "ml_model_versions",
    ),
    ArthaModule.TRACE: (
        "trace_entities",
        "trace_relationships",
        "trace_graph_snapshots",
    ),
    ArthaModule.ALERT: (
        "alerts",
        "alert_source_references",
        "alert_assignments",
        "alert_lifecycle_events",
        "alert_comments",
        "alert_escalations",
        "alert_policies",
        "notification_records",
    ),
    ArthaModule.RESPONSE: (
        "investigation_cases",
        "case_alert_links",
        "case_assignments",
        "case_evidence",
        "evidence_custody_events",
        "case_notes",
        "case_tasks",
        "case_findings",
        "case_timeline_events",
        "incidents",
        "incident_evidence",
    ),
    ArthaModule.INTEL: (
        "threat_indicators",
        "intel_indicators",
        "intel_context_relationships",
        "intel_indicator_events",
        "intel_findings",
        "intel_analyses",
        "intel_correlations",
        "intel_recommendations",
        "intel_review_events",
    ),
}


@dataclass(frozen=True)
class MoneyPaise:
    """Exact integer paise monetary value object (never float)."""

    paise: int
    currency: str = "INR"

    def __post_init__(self) -> None:
        if not isinstance(self.paise, int) or isinstance(self.paise, bool):
            raise TypeError("MoneyPaise.paise must be an integer.")
        if len(self.currency) != 3:
            raise ValueError("MoneyPaise.currency must be a 3-letter ISO code.")


@dataclass(frozen=True)
class DomainEventEnvelope:
    """Pure domain event envelope persisted to the Transactional Outbox."""

    event_type: str
    event_version: int
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, Any]
    correlation_id: str
    idempotency_key: str
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
