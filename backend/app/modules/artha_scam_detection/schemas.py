"""Pydantic v2 request and response schemas for Model 1 Scam Detection Engine."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ContextSource = Literal["manual_input", "sms", "whatsapp", "email", "qr_code", "browser"]
MessageChannel = Literal["sms", "whatsapp", "email", "telegram", "voice_transcript", "other"]
FeedbackLabel = Literal["confirmed_scam", "confirmed_safe", "false_positive", "false_negative", "unsure"]
RiskLevel = Literal["low", "medium", "high", "critical", "inconclusive"]
ClassificationLevel = Literal["MALICIOUS", "SUSPICIOUS", "NO_KNOWN_THREATS_DETECTED", "INCONCLUSIVE"]


class UrlScanRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    context_source: ContextSource = "manual_input"
    include_threat_intel: bool = True

    @field_validator("url")
    @classmethod
    def reject_control_chars(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ord(c) < 32 or ord(c) == 127 for c in cleaned):
            raise ValueError("URL must not be empty or contain control characters.")
        return cleaned


class MessageScanRequest(BaseModel):
    message_text: str = Field(..., min_length=3, max_length=10000)
    channel: MessageChannel = "other"
    sender_label: str | None = Field(default=None, max_length=128)
    include_threat_intel: bool = True

    @field_validator("message_text")
    @classmethod
    def strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Message text must contain at least 3 non-whitespace characters.")
        return cleaned


class CombinedScanRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    message_text: str | None = Field(default=None, max_length=10000)
    channel: MessageChannel = "other"
    context_source: ContextSource = "manual_input"
    include_threat_intel: bool = True

    @model_validator(mode="after")
    def require_at_least_one_input(self) -> CombinedScanRequest:
        has_url = bool(self.url and self.url.strip())
        has_msg = bool(self.message_text and len(self.message_text.strip()) >= 3)
        if not has_url and not has_msg:
            raise ValueError("Provide either a valid URL or message_text (min 3 characters).")
        return self


class FeedbackCreateRequest(BaseModel):
    label: FeedbackLabel
    reason_code: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)


class ScamAnalysisFeedbackRequest(FeedbackCreateRequest):
    scan_id: uuid.UUID


class IndicatorResponse(BaseModel):
    code: str
    category: str
    severity: str
    title: str
    evidence: str
    weight: int
    rule_version: str = "m1-rules-2026.12"


class RecommendedActionResponse(BaseModel):
    priority: int
    action_code: str
    label: str
    details: str


class ExtractedObservableResponse(BaseModel):
    indicator_type: str
    masked_value: str
    fingerprint: str


class NormalizedUrlResponse(BaseModel):
    scheme: str
    ascii_host: str
    unicode_host: str
    registrable_domain: str | None = None
    subdomain: str | None = None
    is_idn: bool
    path_redacted: str
    url_fingerprint: str


class ThreatIntelResponse(BaseModel):
    checked: bool
    status: str
    matches: int
    provider_ids: list[str]
    is_synthetic: bool = True
    cache_hit: bool = False
    freshness_seconds: int = 0


class ModelInfoResponse(BaseModel):
    engine_version: str
    ruleset_version: str
    url_model_version: str | None = None
    message_model_version: str | None = None
    ml_status: str


class EmbeddedUrlSummaryResponse(BaseModel):
    ascii_host: str
    registrable_domain: str | None = None
    risk_score: int
    risk_level: RiskLevel


class ScamScanResponse(BaseModel):
    scan_id: uuid.UUID
    scan_type: Literal["url", "message", "combined"]
    created_at: datetime
    normalized_url: NormalizedUrlResponse | None = None
    redacted_preview: str | None = None
    detected_language: str | None = None
    language_supported: bool = True
    risk_score: int
    risk_level: RiskLevel
    classification: ClassificationLevel = "INCONCLUSIVE"
    analysis_status: str = "completed"
    confidence: float
    uncertainty_state: str
    uncertainty_statement: str = ""
    scam_category: str
    reason_codes: list[str] = Field(default_factory=list)
    retention_expires_at: datetime | None = None
    indicators: list[IndicatorResponse]
    extracted_observables: list[ExtractedObservableResponse] = Field(default_factory=list)
    embedded_urls: list[EmbeddedUrlSummaryResponse] = Field(default_factory=list)
    url_features: dict[str, float] | None = None
    threat_intel_summary: ThreatIntelResponse
    summary_explanation: str
    recommended_actions: list[RecommendedActionResponse]
    model_info: ModelInfoResponse


class ScamScanHistoryItem(BaseModel):
    scan_id: uuid.UUID
    scan_type: str
    normalized_host: str | None
    redacted_preview: str | None
    risk_score: int
    risk_level: str
    confidence: float
    uncertainty_state: str
    scam_category: str
    created_at: datetime


class ScamScanHistoryResponse(BaseModel):
    items: list[ScamScanHistoryItem]
    total: int
    limit: int
    offset: int


class FeedbackResponse(BaseModel):
    feedback_id: uuid.UUID
    scan_id: uuid.UUID
    label: str
    created_at: datetime


class ScamModuleHealthResponse(BaseModel):
    status: str
    module: str
    engine_version: str
    ruleset_version: str
    ml_status: str
    threat_intel_enabled: bool
    retention_days: int
