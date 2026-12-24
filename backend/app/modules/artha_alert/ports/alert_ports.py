"""Ports (interfaces) for ARTHA ALERT hexagonal boundaries."""

from __future__ import annotations

from typing import Protocol

from artha_domain_types import DomainEventEnvelope

from app.modules.artha_alert.domain.entities import AlertDomainEntity


class AlertRepositoryPort(Protocol):
    """Persistence port for Alert aggregates."""

    def save_alert(self, alert: AlertDomainEntity, *, summary: str) -> AlertDomainEntity: ...


class AlertOutboxPort(Protocol):
    """Outbox port for publishing domain events transactionally."""

    def enqueue(self, envelope: DomainEventEnvelope) -> object: ...
