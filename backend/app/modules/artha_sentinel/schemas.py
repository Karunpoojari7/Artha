"""Pydantic schemas for ARTHA SENTINEL risk assessments, rules, findings, and ML metadata."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AssessTransactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_id: uuid.UUID
    stage: Literal["immediate", "evolving", "retrospective"] = "immediate"
    evaluation_as_of: datetime | None = None


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: str
    rule_version: str
    category: str
    severity: str
    score_contribution: Decimal
    title: str
    rationale: str
    details_json: dict[str, object]
    created_at: datetime


class EvidenceRefResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_id: uuid.UUID | None
    transaction_id: uuid.UUID
    role_in_evidence: str
    created_at: datetime


class RiskAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_id: uuid.UUID
    account_id: uuid.UUID | None
    score: Decimal
    risk_level: str
    score_type: str
    detection_method: str
    engine_version: str
    feature_version: str
    model_version: str
    rule_version: str
    reasons: list[dict[str, object]]
    explanation: str | None
    limitations: list[str]
    assessed_at: datetime
    assessment_stage: str = "immediate"
    is_retrospective: bool = False


class RiskAssessmentDetailResponse(RiskAssessmentResponse):
    findings: list[FindingResponse]
    evidence_refs: list[EvidenceRefResponse]
    features_snapshot: dict[str, object]
    explanation_details: dict[str, object] | None = None


class RuleDefinitionResponse(BaseModel):
    rule_id: str
    version: str
    category: str
    name: str
    description: str
    rationale: str
    severity: str
    thresholds: dict[str, object]


class MLModelVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_name: str
    model_version: str
    feature_schema_version: str
    algorithm: str
    training_source: str
    training_sample_count: int
    random_seed: int
    artifact_sha256: str
    limitations: str
    status: str
    created_at: datetime


class TrainBaselineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_version: str = Field(default="iforest-0.1.0", min_length=3, max_length=64)
    random_seed: int = Field(default=42, ge=1, le=999999)
    sample_count: int = Field(default=120, ge=20, le=5000)


class EngineMetadataResponse(BaseModel):
    engine_version: str
    rule_set_version: str
    feature_schema_version: str
    active_model: MLModelVersionResponse | None
    score_type: str
    advisory_notice: str
    limitations: list[str]
