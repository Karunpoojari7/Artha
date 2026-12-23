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
