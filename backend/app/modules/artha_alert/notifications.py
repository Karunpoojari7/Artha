"""Extensible notification abstraction with in-app delivery as the initial channel."""

import uuid
from typing import Protocol

from sqlalchemy.orm import Session

from app.models import NotificationRecord


class NotificationProvider(Protocol):
    channel_name: str

    def send(
        self,
        db: Session,
        *,
        recipient_id: uuid.UUID,
        alert_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
    ) -> NotificationRecord: ...


class InAppNotificationProvider:
    """In-app notification channel (no external email/SMS provider is claimed)."""

    channel_name = "in_app"

    def send(
        self,
        db: Session,
        *,
        recipient_id: uuid.UUID,
        alert_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
    ) -> NotificationRecord:
        record = NotificationRecord(
            recipient_id=recipient_id,
            alert_id=alert_id,
            channel=self.channel_name,
            notification_type=notification_type,
            title=title[:160],
            message=message[:1000],
            delivery_status="delivered",
            is_read=False,
        )
        db.add(record)
        return record


_default_in_app_provider = InAppNotificationProvider()


def dispatch_in_app_notification(
    db: Session,
    *,
    recipient_id: uuid.UUID,
    alert_id: uuid.UUID | None,
    notification_type: str,
    title: str,
    message: str,
) -> NotificationRecord:
    """Create a safe in-app notification without sensitive financial payloads."""
    return _default_in_app_provider.send(
        db,
        recipient_id=recipient_id,
        alert_id=alert_id,
        notification_type=notification_type,
        title=title,
        message=message,
    )
