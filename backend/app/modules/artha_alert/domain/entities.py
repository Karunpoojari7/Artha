"""Pure domain entities and business rules for ARTHA ALERT (zero framework dependencies)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from artha_domain_types import DomainEventEnvelope


class AlertSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


ALLOWED_ALERT_TRANSITIONS: dict[AlertStatus, frozenset[AlertStatus]] = {
    AlertStatus.OPEN: frozenset(
        {AlertStatus.ACKNOWLEDGED, AlertStatus.ESCALATED, AlertStatus.RESOLVED, AlertStatus.DISMISSED}
    ),
    AlertStatus.ACKNOWLEDGED: frozenset(
        {AlertStatus.ESCALATED, AlertStatus.RESOLVED, AlertStatus.DISMISSED}
    ),
    AlertStatus.ESCALATED: frozenset({AlertStatus.RESOLVED, AlertStatus.DISMISSED}),
    AlertStatus.RESOLVED: frozenset({AlertStatus.OPEN}),
    AlertStatus.DISMISSED: frozenset({AlertStatus.OPEN}),
}


@dataclass(frozen=True)
class AlertDomainEntity:
    """Immutable domain representation of a correlated fraud alert."""

    alert_id: str
    owner_user_id: str
    severity: AlertSeverity
    status: AlertStatus
    title: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def can_transition_to(self, target: AlertStatus) -> bool:
        return target in ALLOWED_ALERT_TRANSITIONS.get(self.status, frozenset())

    def to_created_event(
        self,
        *,
        correlation_id: str,
        idempotency_key: str | None = None,
    ) -> DomainEventEnvelope:
        return DomainEventEnvelope(
            event_id=str(uuid.uuid4()),
            event_type="FraudAlertCreated",
            event_version=1,
            aggregate_type="alert",
            aggregate_id=self.alert_id,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key or f"alert-created:{self.alert_id}",
            occurred_at=self.created_at,
            payload={
                "alert_id": self.alert_id,
                "owner_user_id": self.owner_user_id,
                "severity": self.severity.value,
                "status": self.status.value,
                "title": self.title,
            },
        )
