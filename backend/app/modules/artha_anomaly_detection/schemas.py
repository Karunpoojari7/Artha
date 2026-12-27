"""Pydantic schemas for Model 2 — Transaction Anomaly Detection."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AnomalyStatus = Literal[
    "NORMAL",
    "ANOMALOUS",
    "HIGHLY_ANOMALOUS",
    "INSUFFICIENT_DATA",
    "ANALYSIS_UNAVAILABLE",
]
BaselineQuality = Literal["INSUFFICIENT_DATA", "BUILDING", "READY", "STALE"]
AnomalyCategory = Literal[
    "amount",
    "frequency",
    "beneficiary",
    "timing",
    "behavioral",
    "relationship",
]
FeedbackVerdict = Literal["expected_activity", "suspicious", "incorrect_context"]


class AnomalyAnalyzeRequest(BaseModel):
    transaction_id: uuid.UUID
    scope: Literal["account", "user"] = "account"
    refresh_baseline: bool = True


class BaselineRefreshRequest(BaseModel):
    account_id: uuid.UUID | None = None
    window_days: int = Field(default=90, ge=7, le=365)


class AnomalyIndicatorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    indicator_code: str
    category: AnomalyCategory
    severity: str
    title: str
    explanation: str
    evidence_json: dict[str, object]
    weight: int


class UserBaselineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    scope_account_id: uuid.UUID | None
    baseline_version: str
    window_days: int
    sample_count: int
    baseline_status: BaselineQuality
    median_amount_minor: int
    mad_amount_minor: int
    p90_amount_minor: int
    avg_daily_tx_count: Decimal
    active_hours_histogram: dict[str, int]
    channel_distribution: dict[str, int]
    known_counterparties_count: int
    last_transaction_at: datetime | None
    computed_at: datetime


class AnomalyAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    account_id: uuid.UUID
    transaction_id: uuid.UUID
    baseline_id: uuid.UUID | None
    status: AnomalyStatus
    anomaly_score: Decimal | None
    confidence_level: str
    baseline_quality: BaselineQuality
    detection_method: str
    model_version: str
    baseline_version: str
    summary_explanation: str
    limitations: list[str]
    indicators: list[AnomalyIndicatorResponse] = Field(default_factory=list)
    created_at: datetime


class AnomalyHistoryResponse(BaseModel):
    items: list[AnomalyAnalysisResponse]
    total: int
    limit: int
    offset: int


class AnomalyFeedbackRequest(BaseModel):
    verdict: FeedbackVerdict
    notes: str | None = Field(default=None, max_length=1000)


class AnomalyFeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_id: uuid.UUID
    user_id: uuid.UUID
    verdict: FeedbackVerdict
    notes_redacted: str | None
    created_at: datetime


class AnomalyHealthResponse(BaseModel):
    status: str
    module: str
    model_version: str
    baseline_version: str
    detection_mode: str
