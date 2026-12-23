"""Security audit event persistence for ARTHA GUARD."""

import uuid

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx
from app.models import AuditEvent


def record_audit_event(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, object] | None = None,
) -> AuditEvent:
    """Persist a security-relevant audit event with correlation ID."""
    event = AuditEvent(
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=correlation_id_ctx.get() or None,
        metadata_json=metadata or {},
    )
    db.add(event)
    return event
