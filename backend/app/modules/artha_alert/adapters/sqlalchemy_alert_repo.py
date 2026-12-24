"""SQLAlchemy persistence adapter for ARTHA ALERT."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models import Alert
from app.modules.artha_alert.domain.entities import (
    AlertDomainEntity,
    AlertSeverity,
    AlertStatus,
)


class SqlAlchemyAlertRepository:
    """Concrete SQLAlchemy adapter implementing AlertRepositoryPort."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def save_alert(self, alert: AlertDomainEntity, *, summary: str) -> AlertDomainEntity:
        orm_alert = Alert(
            id=uuid.UUID(alert.alert_id),
            user_id=uuid.UUID(alert.owner_user_id),
            alert_type="FRAUD_CORRELATED",
            source_module="ARTHA_ALERT",
            correlation_key=f"hex-{alert.alert_id}",
            title=alert.title,
            severity=alert.severity.value.upper(),
            status="NEW",
        )
        self._db.add(orm_alert)
        self._db.flush()
        return AlertDomainEntity(
            alert_id=str(orm_alert.id),
            owner_user_id=str(orm_alert.user_id),
            severity=AlertSeverity(orm_alert.severity.lower()),
            status=AlertStatus.OPEN,
            title=orm_alert.title,
            created_at=orm_alert.created_at,
        )
