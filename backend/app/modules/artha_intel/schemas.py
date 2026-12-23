"""Pydantic schemas for ARTHA INTEL."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IntelAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: int = Field(default=30, ge=1, le=365)
    max_transactions: int = Field(default=1000, ge=1, le=5000)
    target_user_id: uuid.UUID | None = None


class IntelReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_status: Literal["RELEVANT", "NOT_RELEVANT", "UNREVIEWED"]
    observation: str | None = Field(default=None, max_length=2000)
    linked_alert_id: uuid.UUID | None = None
    linked_case_id: uuid.UUID | None = None


class IntelCorrelationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_module: str
    source_type: str
    source_id: str
    correlation_reason: str
    created_at: datetime


class IntelRecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    priority_rank: int
    action_title: str
    rationale: str
    status: str
    created_at: datetime


class IntelReviewEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID
    action: str
    previous_status: str | None
    new_status: str | None
    observation: str | None
    created_at: datetime


class IntelFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_id: uuid.UUID
    owner_user_id: uuid.UUID
    pattern_code: str
    detection_category: str
    title: str
    detection_method: str
    feature_version: str
    scoring_version: str
    evidential_strength: str
    confidence_rationale: str
    intel_score: int
    score_breakdown_json: dict[str, object]
    transaction_refs_json: list[str]
    entity_refs_json: list[str]
    deduplicated_exposure_minor: int
    window_start: datetime
    window_end: datetime
    explanation: str
    limitations_json: list[str]
    suggested_actions_json: list[str]
    review_status: str
    linked_alert_id: uuid.UUID | None
    linked_case_id: uuid.UUID | None
    detected_at: datetime


class IntelFindingDetailResponse(IntelFindingResponse):
    correlations: list[IntelCorrelationResponse]
    recommendations: list[IntelRecommendationResponse]
    review_events: list[IntelReviewEventResponse]


class IntelAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_user_id: uuid.UUID
    triggered_by: uuid.UUID
    window_start: datetime
    window_end: datetime
    engine_version: str
    feature_version: str
    scoring_version: str
    transactions_analyzed: int
    findings_count: int
    deduplicated_exposure_minor: int
    summary_json: dict[str, object]
    created_at: datetime


class IntelIndicatorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indicator_type: Literal[
        "bank_account",
        "counterparty",
        "merchant",
        "ip_address",
        "domain",
        "hosting_asn",
        "device",
        "phone",
        "other",
    ]
    indicator_value: str = Field(min_length=1, max_length=256)
    source_type: Literal[
        "system_generated",
        "analyst_submitted",
        "synthetic_imported",
        "external_feed",
    ] = "analyst_submitted"
    source_name: str = Field(min_length=1, max_length=128)
    provenance_json: dict[str, object] = Field(default_factory=dict)
    epistemic_class: Literal[
        "observed_fact",
        "derived_indicator",
        "analyst_hypothesis",
        "analyst_confirmed",
        "unverified_intel",
    ] = "unverified_intel"
    confidence_level: Literal["low", "medium", "high"] = "low"
    first_observed_at: datetime | None = None
    last_observed_at: datetime | None = None
    expires_at: datetime | None = None
    analyst_notes: str | None = Field(default=None, max_length=2000)
    linked_alert_id: uuid.UUID | None = None
    linked_case_id: uuid.UUID | None = None
    linked_evidence_id: uuid.UUID | None = None


class IntelIndicatorLifecycleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: Literal["NEW", "UNDER_REVIEW", "VERIFIED", "REJECTED", "EXPIRED"]
    notes: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=1000)
    basis: Literal[
        "evidence_backed_review",
        "analyst_corroboration",
        "contradicted_by_evidence",
        "ttl_expired",
        "triage_started",
    ] | None = None
    supporting_evidence_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    expected_current_status: Literal["NEW", "UNDER_REVIEW", "VERIFIED", "REJECTED", "EXPIRED"] | None = None


class IntelIndicatorEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID
    action: str
    previous_status: str | None
    new_status: str | None
    notes: str | None
    created_at: datetime


class IntelIndicatorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_user_id: uuid.UUID
    created_by: uuid.UUID
    indicator_type: str
    protected_value: str
    source_type: str
    source_name: str
    provenance_json: dict[str, object]
    epistemic_class: str
    confidence_level: str
    verification_status: str
    collected_at: datetime
    first_observed_at: datetime
    last_observed_at: datetime
    expires_at: datetime | None
    analyst_notes: str | None
    linked_alert_id: uuid.UUID | None
    linked_case_id: uuid.UUID | None
    linked_evidence_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class IntelIndicatorDetailResponse(IntelIndicatorResponse):
    events: list[IntelIndicatorEventResponse]


class IntelInfraLookupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indicator_type: Literal["domain", "ip_address"]
    indicator_value: str = Field(min_length=1, max_length=256)


class IntelContextRelationshipCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_indicator_id: uuid.UUID
    target_indicator_id: uuid.UUID
    relationship_type: Literal[
        "ACCOUNT_TO_COUNTERPARTY",
        "COUNTERPARTY_TO_DOMAIN",
        "DOMAIN_TO_IP",
        "IP_TO_HOSTING_ASN",
        "CROSS_CASE_ASSOCIATION",
        "SHARED_INFRASTRUCTURE",
    ]
    classification: Literal["observed", "inferred"] = "observed"
    source_name: str = Field(min_length=1, max_length=128)
    provenance_ref: str = Field(min_length=1, max_length=256)
    linked_transaction_id: uuid.UUID | None = None
    linked_alert_id: uuid.UUID | None = None
    linked_case_id: uuid.UUID | None = None


class IntelCaseLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=2000)


class IntelAlertAckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=2000)


class IntelMultiProviderQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indicator_type: Literal["domain", "ip_address", "counterparty", "merchant", "bank_account", "device"]
    indicator_value: str = Field(min_length=1, max_length=256)
    provider_ids: list[str] | None = Field(default=None, max_length=10)
