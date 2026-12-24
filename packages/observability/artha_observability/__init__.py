"""Observability abstractions: correlation IDs, tracing context, and read/export audit events."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime


def ensure_correlation_id(candidate: str | None = None) -> str:
    cleaned = (candidate or "").strip()
    return cleaned if cleaned else f"corr-{uuid.uuid4().hex[:16]}"


@dataclass(frozen=True)
class TracingContext:
    correlation_id: str
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])


@dataclass(frozen=True)
class AuditAccessEvent:
    actor_id: str
    action: str  # e.g. "case.read", "evidence.export"
    resource_type: str
    resource_id: str
    correlation_id: str
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
