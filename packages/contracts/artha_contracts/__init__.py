"""Versioned domain event contracts and shared DTO schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BaseEventContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=8, max_length=128)
    event_version: int = 1
    correlation_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=256)
    occurred_at: datetime


class TransactionIngestedV1(BaseEventContract):
    event_type: Literal["TransactionIngested"] = "TransactionIngested"
    transaction_id: str
    account_id: str
    owner_user_id: str
    amount_paise: int
    direction: Literal["debit", "credit"]
    channel: str


class RiskScoreCalculatedV1(BaseEventContract):
    event_type: Literal["RiskScoreCalculated"] = "RiskScoreCalculated"
    assessment_id: str
    transaction_id: str
    owner_user_id: str
    risk_score: int = Field(ge=0, le=100)
    risk_level: str


class FraudAlertCreatedV1(BaseEventContract):
    event_type: Literal["FraudAlertCreated"] = "FraudAlertCreated"
    alert_id: str
    owner_user_id: str
    severity: str
    status: str
    title: str


class InvestigationOpenedV1(BaseEventContract):
    event_type: Literal["InvestigationOpened"] = "InvestigationOpened"
    case_id: str
    case_reference: str
    opened_by_user_id: str
    priority: str


class EvidenceRegisteredV1(BaseEventContract):
    event_type: Literal["EvidenceRegistered"] = "EvidenceRegistered"
    evidence_id: str
    case_id: str
    sha256_hex: str = Field(min_length=64, max_length=64)
    registered_by_user_id: str


class ThreatIndicatorEnrichedV1(BaseEventContract):
    event_type: Literal["ThreatIndicatorEnriched"] = "ThreatIndicatorEnriched"
    indicator_id: str
    indicator_type: str
    confidence: int = Field(ge=0, le=100)
    provider_name: str


EVENT_CONTRACT_REGISTRY: dict[tuple[str, int], type[BaseEventContract]] = {
    ("TransactionIngested", 1): TransactionIngestedV1,
    ("RiskScoreCalculated", 1): RiskScoreCalculatedV1,
    ("FraudAlertCreated", 1): FraudAlertCreatedV1,
    ("InvestigationOpened", 1): InvestigationOpenedV1,
    ("EvidenceRegistered", 1): EvidenceRegisteredV1,
    ("ThreatIndicatorEnriched", 1): ThreatIndicatorEnrichedV1,
}
