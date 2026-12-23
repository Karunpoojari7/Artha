"""Pydantic schemas for ARTHA ALERT operational alerts, lifecycle, collaboration, and notifications."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IngestSentinelAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_id: uuid.UUID


class IngestTraceAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relationship_id: uuid.UUID


class AlertSourceRefResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_module: str
    source_type: str
    source_ref_id: str
    transaction_id: uuid.UUID | None
    assessment_id: uuid.UUID | None
    rule_id: str | None
    rule_version: str | None
    model_version: str | None
    engine_version: str | None
    details_json: dict[str, object]
    created_at: datetime


class AlertLifecycleEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_status: str | None
    to_status: str
    actor_id: uuid.UUID
    reason: str
    metadata_json: dict[str, object]
    created_at: datetime


class AlertAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assigned_to: uuid.UUID | None
    assigned_by: uuid.UUID
    action: str
    reason: str | None
    created_at: datetime


class AlertCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_id: uuid.UUID
    is_internal: bool
    body: str
    created_at: datetime


class AlertEscalationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    policy_id: str
    escalated_by: uuid.UUID | None
    escalated_to_role: str
    reason: str
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    created_at: datetime


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    account_id: uuid.UUID | None
    assessment_id: uuid.UUID | None
    alert_type: str
    source_module: str
    correlation_key: str | None
    correlation_version: str
    status: str
    severity: str
    priority_score: Decimal
    priority_level: str
    sentinel_score: Decimal | None
    title: str
    explanation: str | None
    financial_exposure_minor: int
    assigned_analyst_id: uuid.UUID | None
    source_event_at: datetime | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AlertDetailResponse(AlertResponse):
    source_references: list[AlertSourceRefResponse]
    lifecycle_history: list[AlertLifecycleEventResponse]
    assignments: list[AlertAssignmentResponse]
    escalations: list[AlertEscalationResponse]


class AlertTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: Literal["ACKNOWLEDGED", "IN_REVIEW", "ESCALATED", "RESOLVED", "DISMISSED"]
    reason: str = Field(min_length=5, max_length=500)


class AlertResolveOrDismissRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class AlertAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analyst_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=300)


class AlertCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=2000)
    is_internal: bool = False


class AlertEscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str = Field(default="POL-ESC-MANUAL", min_length=3, max_length=64)
    escalated_to_role: Literal["analyst", "admin"] = "admin"
    reason: str = Field(min_length=5, max_length=500)


class AlertMetadataUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=160)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_id: uuid.UUID
    alert_id: uuid.UUID | None
    channel: str
    notification_type: str
    title: str
    message: str
    delivery_status: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class BulkNotificationReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notification_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class AlertPolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_json: dict[str, object]


class AlertPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    policy_key: str
    version: str
    config_json: dict[str, object]
    updated_at: datetime


class AlertDashboardMetricsResponse(BaseModel):
    timezone: str = "UTC"
    total_alerts: int
    new_alerts: int
    critical_and_high_alerts: int
    escalated_alerts: int
    assigned_alerts: int
    unassigned_alerts: int
    by_status: dict[str, int]
    by_source_module: dict[str, int]
    avg_acknowledgement_seconds: float | None
    avg_resolution_seconds: float | None
