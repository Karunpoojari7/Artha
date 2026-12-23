"""Pydantic schemas for ARTHA RESPONSE case management, evidence, custody, and reporting."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CaseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=4000)
    category: str = Field(default="suspected_fraud", min_length=2, max_length=64)
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"] = "MEDIUM"
    priority_level: Literal["P1", "P2", "P3", "P4"] = "P3"
    alert_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    scope_json: dict[str, object] = Field(default_factory=dict)
    bank_complaint_ref: str | None = Field(default=None, max_length=128)


class CaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_number: str
    owner_user_id: uuid.UUID
    created_by: uuid.UUID
    title: str
    description: str
    category: str
    scope_json: dict[str, object]
    status: str
    severity: str
    priority_level: str
    assigned_investigator_id: uuid.UUID | None
    supervisor_id: uuid.UUID | None
    conclusion_category: str | None
    conclusion_summary: str | None
    bank_complaint_ref: str | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None


class CaseTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: Literal[
        "ASSIGNED",
        "IN_PROGRESS",
        "PENDING_REVIEW",
        "ESCALATED",
        "RESOLVED",
        "CLOSED",
        "REOPENED",
    ]
    reason: str = Field(min_length=5, max_length=500)
    conclusion_category: Literal[
        "suspicious_activity_identified",
        "insufficient_evidence",
        "false_positive",
        "no_suspicious_activity_established",
        "further_investigation_required",
    ] | None = None
    conclusion_summary: str | None = Field(default=None, max_length=2000)


class CaseAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigator_id: uuid.UUID | None = None
    supervisor_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=300)


class CaseLinkAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_id: uuid.UUID


class CaseReferenceEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "transaction",
        "bank_statement",
        "csv_import",
        "relationship",
        "risk_assessment",
        "alert",
    ]
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=3, max_length=2000)
    source_module: Literal[
        "ARTHA_CONNECT", "ARTHA_SENTINEL", "ARTHA_TRACE", "ARTHA_ALERT"
    ]
    source_ref_id: uuid.UUID
    access_classification: Literal["restricted", "internal", "customer_shareable"] = "restricted"


class CaseEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    category: str
    title: str
    description: str
    source_module: str
    source_ref_id: str | None
    collected_by: uuid.UUID
    collected_at: datetime
    original_filename: str | None
    mime_type: str | None
    file_size_bytes: int | None
    sha256_hash: str | None
    preservation_metadata: dict[str, object]
    status: str
    access_classification: str


class CustodyEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: Literal["transferred", "legal_hold", "released", "accessed"]
    new_custodian_id: uuid.UUID | None = None
    reason: str = Field(min_length=5, max_length=500)


class CustodyEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID
    previous_custodian_id: uuid.UUID | None
    new_custodian_id: uuid.UUID | None
    reason: str
    integrity_hash: str | None
    correlation_id: str | None
    created_at: datetime


class TimelineEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    event_type: str
    event_origin: str
    actor_id: uuid.UUID
    summary: str
    source_ref: str | None
    metadata_json: dict[str, object]
    created_at: datetime


class CaseNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_type: Literal["observation", "annotation", "question", "handover", "correction"] = (
        "observation"
    )
    is_internal: bool = True
    evidence_id: uuid.UUID | None = None
    body: str = Field(min_length=1, max_length=4000)


class CaseNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    author_id: uuid.UUID
    note_type: str
    is_internal: bool
    evidence_id: uuid.UUID | None
    body: str
    created_at: datetime


class CaseTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=160)
    assigned_to: uuid.UUID | None = None
    due_at: datetime | None = None


class CaseTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    title: str
    assigned_to: uuid.UUID | None
    created_by: uuid.UUID
    status: str
    due_at: datetime | None
    created_at: datetime


class CaseFindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=5, max_length=4000)
    category: str = Field(min_length=2, max_length=64)
    evidential_strength: Literal["strong", "moderate", "preliminary"]
    supporting_evidence_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    transaction_refs: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class CaseFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    title: str
    description: str
    category: str
    evidential_strength: str
    supporting_evidence_ids: list[str]
    transaction_refs: list[str]
    investigator_id: uuid.UUID
    review_status: str
    created_at: datetime
