"""Transactional Outbox, Idempotent Consumer, and RabbitMQ + DLQ Event Relay."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from artha_contracts import EVENT_CONTRACT_REGISTRY
from artha_domain_types import DomainEventEnvelope
from artha_observability import ensure_correlation_id
from artha_security_sdk import redact_pii_dict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import OutboxEvent, ProcessedEvent
from app.modules.artha_guard.audit import record_audit_event

logger = logging.getLogger("artha.outbox")


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class OutboxWriterPort(Protocol):
    """Port for recording domain events inside the active database transaction."""

    def enqueue(self, envelope: DomainEventEnvelope) -> OutboxEvent | None: ...


class EventPublisherPort(Protocol):
    """Port for publishing validated outbox events to the message broker or DLQ."""

    def publish(self, event: OutboxEvent) -> None: ...
    def publish_dead_letter(self, event: OutboxEvent, *, reason: str) -> None: ...


class SqlAlchemyOutboxWriter:
    """Writes versioned, PII-redacted events into outbox_events in the current DB transaction."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def enqueue(self, envelope: DomainEventEnvelope) -> OutboxEvent | None:
        schema_cls = EVENT_CONTRACT_REGISTRY.get((envelope.event_type, envelope.event_version))
        if schema_cls is not None:
            schema_cls.model_validate(
                {
                    "event_id": envelope.event_id,
                    "event_type": envelope.event_type,
                    "event_version": envelope.event_version,
                    "correlation_id": ensure_correlation_id(envelope.correlation_id),
                    "idempotency_key": envelope.idempotency_key,
                    "occurred_at": envelope.occurred_at,
                    **envelope.payload,
                }
            )

        existing = self._db.scalar(
            select(OutboxEvent).where(OutboxEvent.idempotency_key == envelope.idempotency_key)
        )
        if existing is not None:
            return None

        sanitized_payload = redact_pii_dict(envelope.payload)
        record = OutboxEvent(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            event_version=envelope.event_version,
            aggregate_type=envelope.aggregate_type,
            aggregate_id=envelope.aggregate_id,
            correlation_id=ensure_correlation_id(envelope.correlation_id),
            idempotency_key=envelope.idempotency_key,
            payload=sanitized_payload,
            status="pending",
        )
        self._db.add(record)
        self._db.flush()
        return record


class RabbitMqEventPublisher:
    """RabbitMQ topic + Dead Letter Exchange (DLQ) publisher backed by aio-pika."""

    def __init__(
        self,
        *,
        amqp_url: str | None = None,
        exchange_name: str = "artha.events",
        dlx_name: str = "artha.dlq",
        dlq_name: str = "artha.dlq.queue",
    ) -> None:
        self._amqp_url = amqp_url or get_settings().rabbitmq_url
        self._exchange_name = exchange_name
        self._dlx_name = dlx_name
        self._dlq_name = dlq_name

    async def _publish_async(
        self,
        *,
        exchange_name: str,
        routing_key: str,
        body: bytes,
        correlation_id: str,
        message_id: str,
        headers: dict[str, Any],
    ) -> None:
        import aio_pika

        conn = await aio_pika.connect_robust(self._amqp_url, timeout=5.0)
        try:
            channel = await conn.channel()
            dlx = await channel.declare_exchange(
                self._dlx_name, aio_pika.ExchangeType.TOPIC, durable=True
            )
            dlq = await channel.declare_queue(self._dlq_name, durable=True)
            await dlq.bind(dlx, routing_key="#")

            if exchange_name == self._dlx_name:
                target_exchange = dlx
            else:
                target_exchange = await channel.declare_exchange(
                    self._exchange_name, aio_pika.ExchangeType.TOPIC, durable=True
                )

            msg = aio_pika.Message(
                body=body,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json",
                correlation_id=correlation_id,
                message_id=message_id,
                headers=headers,
            )
            await target_exchange.publish(msg, routing_key=routing_key)
        finally:
            await conn.close()

    def publish(self, event: OutboxEvent) -> None:
        body = json.dumps(
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "event_version": event.event_version,
                "aggregate_type": event.aggregate_type,
                "aggregate_id": event.aggregate_id,
                "correlation_id": event.correlation_id,
                "idempotency_key": event.idempotency_key,
                "payload": event.payload,
            }
        ).encode("utf-8")
        asyncio.run(
            self._publish_async(
                exchange_name=self._exchange_name,
                routing_key=f"artha.{event.aggregate_type}.{event.event_type}.v{event.event_version}",
                body=body,
                correlation_id=event.correlation_id,
                message_id=event.event_id,
                headers={"x-idempotency-key": event.idempotency_key},
            )
        )

    def publish_dead_letter(self, event: OutboxEvent, *, reason: str) -> None:
        body = json.dumps(
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "correlation_id": event.correlation_id,
                "reason": reason,
                "payload": event.payload,
            }
        ).encode("utf-8")
        asyncio.run(
            self._publish_async(
                exchange_name=self._dlx_name,
                routing_key=f"dlq.{event.event_type}",
                body=body,
                correlation_id=event.correlation_id,
                message_id=event.event_id,
                headers={"x-dlq-reason": reason[:200]},
            )
        )


class OutboxRelayService:
    """Relays committed outbox_events with exponential backoff and DLQ poison handling."""

    def __init__(self, *, publisher: EventPublisherPort, batch_size: int = 50) -> None:
        self._publisher = publisher
        self._batch_size = batch_size

    def relay_pending(self, db: Session) -> dict[str, int]:
        now = datetime.now(UTC)
        rows = db.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.status.in_(["pending", "failed"]),
                OutboxEvent.next_attempt_at <= now,
            )
            .order_by(OutboxEvent.created_at.asc())
            .limit(self._batch_size)
        ).all()

        stats = {"published": 0, "retried": 0, "dead_lettered": 0}
        for row in rows:
            try:
                self._publisher.publish(row)
                row.status = "published"
                row.published_at = now
                row.last_error = None
                stats["published"] += 1
            except Exception as exc:  # noqa: BLE001
                row.attempts += 1
                row.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
                if row.attempts >= row.max_attempts:
                    row.status = "dead_letter"
                    try:
                        self._publisher.publish_dead_letter(row, reason=row.last_error)
                    except Exception:  # noqa: BLE001
                        logger.error("Failed to forward poison event %s to DLQ.", row.event_id)
                    record_audit_event(
                        db,
                        actor_id=None,
                        action="outbox.event_dead_lettered",
                        resource_type="outbox_event",
                        resource_id=row.event_id,
                        metadata={
                            "correlation_id": row.correlation_id,
                            "event_type": row.event_type,
                            "attempts": row.attempts,
                            "error": row.last_error,
                        },
                    )
                    stats["dead_lettered"] += 1
                else:
                    backoff_seconds = min(300, 2 ** row.attempts)
                    row.status = "failed"
                    row.next_attempt_at = now + timedelta(seconds=backoff_seconds)
                    stats["retried"] += 1
        db.commit()
        return stats


class IdempotentEventConsumer:
    """Ensures duplicate event deliveries never execute side effects twice."""

    def __init__(self, *, consumer_name: str) -> None:
        self._consumer_name = consumer_name

    def consume(
        self,
        db: Session,
        *,
        event_id: str,
        idempotency_key: str,
        handler: Callable[[], None],
    ) -> bool:
        already = db.scalar(
            select(ProcessedEvent.id).where(
                ProcessedEvent.consumer_name == self._consumer_name,
                ProcessedEvent.event_id == event_id,
            )
        )
        if already is not None:
            return False

        try:
            with db.begin_nested():
                db.add(
                    ProcessedEvent(
                        consumer_name=self._consumer_name,
                        event_id=event_id,
                        idempotency_key=idempotency_key,
                    )
                )
                db.flush()
                handler()
            db.commit()
            return True
        except IntegrityError:
            db.rollback()
            return False
