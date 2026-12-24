"""Application use cases for ARTHA ALERT."""

from __future__ import annotations

import uuid

from app.modules.artha_alert.domain.entities import (
    AlertDomainEntity,
    AlertSeverity,
    AlertStatus,
)
from app.modules.artha_alert.ports.alert_ports import AlertOutboxPort, AlertRepositoryPort


class CreateAlertWithOutboxUseCase:
    """Creates an alert and enqueues FraudAlertCreatedV1 in the same transaction."""

    def __init__(
        self,
        *,
        repository: AlertRepositoryPort,
        outbox: AlertOutboxPort,
    ) -> None:
        self._repository = repository
        self._outbox = outbox

    def execute(
        self,
        *,
        owner_user_id: str,
        severity: AlertSeverity,
        title: str,
        summary: str,
        correlation_id: str,
        idempotency_key: str | None = None,
    ) -> AlertDomainEntity:
        entity = AlertDomainEntity(
            alert_id=str(uuid.uuid4()),
            owner_user_id=owner_user_id,
            severity=severity,
            status=AlertStatus.OPEN,
            title=title.strip(),
        )
        saved = self._repository.save_alert(entity, summary=summary)
        event = saved.to_created_event(
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
        )
        self._outbox.enqueue(event)
        return saved
