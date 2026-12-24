"""Architecture boundary, hexagonal isolation, transactional outbox, and DLQ contract tests."""

from __future__ import annotations

import ast
import uuid
from datetime import UTC, datetime
from pathlib import Path

from artha_contracts import EVENT_CONTRACT_REGISTRY
from artha_domain_types import MODULE_TABLE_OWNERSHIP, ArthaModule, DomainEventEnvelope
from artha_security_sdk import redact_pii_dict
from sqlalchemy import select

from app.core import database as db_module
from app.core.outbox import IdempotentEventConsumer, OutboxRelayService, SqlAlchemyOutboxWriter
from app.models import Alert, AuditEvent, OutboxEvent, User
from app.modules.artha_alert.adapters.sqlalchemy_alert_repo import SqlAlchemyAlertRepository
from app.modules.artha_alert.application.use_cases import CreateAlertWithOutboxUseCase
from app.modules.artha_alert.domain.entities import AlertSeverity
from app.modules.artha_guard.security import hash_password

_ROOT = Path(__file__).resolve().parents[2]
_FORBIDDEN_DOMAIN_IMPORTS = frozenset(
    {"fastapi", "sqlalchemy", "redis", "aio_pika", "httpx", "starlette"}
)


def _iter_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
    return found


def test_hexagonal_domain_layers_have_no_framework_or_adapter_imports() -> None:
    domain_files = list((_ROOT / "backend" / "app" / "modules").glob("*/domain/**/*.py"))
    assert domain_files, "Expected at least one hexagonal domain/ module"
    for py_file in domain_files:
        for mod in _iter_imports(py_file):
            top = mod.split(".")[0]
            assert top not in _FORBIDDEN_DOMAIN_IMPORTS, (
                f"Forbidden framework import '{mod}' in domain file {py_file}"
            )
            assert ".adapters" not in mod, f"Domain file {py_file} cannot import adapters ('{mod}')"


def test_shared_packages_do_not_depend_on_backend_modules_or_orm() -> None:
    pkg_files = list((_ROOT / "packages").glob("**/*.py"))
    assert pkg_files, "Expected shared packages under packages/"
    for py_file in pkg_files:
        for mod in _iter_imports(py_file):
            assert not mod.startswith("app.modules"), f"{py_file} must not import {mod}"
            assert not mod.startswith("app.models"), f"{py_file} must not import {mod}"


def test_module_table_ownership_covers_all_seven_modules() -> None:
    assert set(MODULE_TABLE_OWNERSHIP.keys()) == set(ArthaModule)
    assert len(EVENT_CONTRACT_REGISTRY) == 6


class _FakeBrokerPublisher:
    def __init__(self, *, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.published: list[str] = []
        self.dead_lettered: list[tuple[str, str]] = []

    def publish(self, event: OutboxEvent) -> None:
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("Simulated RabbitMQ outage")
        self.published.append(event.event_id)

    def publish_dead_letter(self, event: OutboxEvent, *, reason: str) -> None:
        self.dead_lettered.append((event.event_id, reason))


def test_hexagonal_create_alert_outbox_pii_redaction_retry_dlq_and_idempotency(client) -> None:
    with db_module.SessionLocal() as db:
        user = User(
            email="hex.alert@artha.local",
            password_hash=hash_password("HexAlert!123"),
            role="analyst",
            status="active",
        )
        db.add(user)
        db.commit()
        user_id = str(user.id)

        # 1. Hexagonal use case writes Alert + OutboxEvent in the same transaction
        uc = CreateAlertWithOutboxUseCase(
            repository=SqlAlchemyAlertRepository(db),
            outbox=SqlAlchemyOutboxWriter(db),
        )
        saved = uc.execute(
            owner_user_id=user_id,
            severity=AlertSeverity.HIGH,
            title="Layered UPI mule ring",
            summary="Detected multi-hop transfer",
            correlation_id="corr-hex-1",
            idempotency_key="alert-hex-idem-1",
        )
        # Duplicate idempotency_key in same/subsequent call is safely ignored
        SqlAlchemyOutboxWriter(db).enqueue(
            saved.to_created_event(
                correlation_id="corr-hex-1",
                idempotency_key="alert-hex-idem-1",
            )
        )
        db.commit()

        assert db.scalar(select(Alert).where(Alert.id == uuid.UUID(saved.alert_id))) is not None
        outbox_rows = db.scalars(
            select(OutboxEvent).where(OutboxEvent.idempotency_key == "alert-hex-idem-1")
        ).all()
        assert len(outbox_rows) == 1
        assert outbox_rows[0].status == "pending"

        # 2. Relay retries on transient failure, then publishes on recovery
        broker = _FakeBrokerPublisher(fail_times=1)
        relay = OutboxRelayService(publisher=broker)
        s1 = relay.relay_pending(db)
        assert s1 == {"published": 0, "retried": 1, "dead_lettered": 0}

        # Force next_attempt_at to now for retry test
        outbox_rows[0].next_attempt_at = datetime.now(UTC)
        db.commit()
        s2 = relay.relay_pending(db)
        assert s2 == {"published": 1, "retried": 0, "dead_lettered": 0}
        assert outbox_rows[0].event_id in broker.published

        # 3. Poison message routes to dead_letter + DLQ + AuditEvent after max_attempts
        poison = DomainEventEnvelope(
            event_type="TransactionIngested",
            event_version=1,
            aggregate_type="transaction",
            aggregate_id="tx-poison-1",
            correlation_id="corr-poison-1",
            idempotency_key="tx-poison-idem-1",
            payload={
                "transaction_id": "tx-poison-1",
                "account_id": "acc-1",
                "owner_user_id": user_id,
                "amount_paise": 50000,
                "direction": "debit",
                "channel": "UPI",
            },
        )
        poison_row = SqlAlchemyOutboxWriter(db).enqueue(poison)
        assert poison_row is not None
        poison_row.max_attempts = 1
        db.commit()

        poison_broker = _FakeBrokerPublisher(fail_times=5)
        s3 = OutboxRelayService(publisher=poison_broker).relay_pending(db)
        assert s3 == {"published": 0, "retried": 0, "dead_lettered": 1}
        assert poison_row.status == "dead_letter"
        assert len(poison_broker.dead_lettered) == 1
        assert (
            db.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "outbox.event_dead_lettered",
                    AuditEvent.resource_id == poison_row.event_id,
                )
            )
            is not None
        )

        # 4. Idempotent consumer prevents duplicate side-effects
        side_effects = 0

        def _handle() -> None:
            nonlocal side_effects
            side_effects += 1

        consumer = IdempotentEventConsumer(consumer_name="sentinel-scorer")
        assert (
            consumer.consume(
                db,
                event_id="evt-dup-1",
                idempotency_key="idem-dup-1",
                handler=_handle,
            )
            is True
        )
        assert (
            consumer.consume(
                db,
                event_id="evt-dup-1",
                idempotency_key="idem-dup-1",
                handler=_handle,
            )
            is False
        )
        assert side_effects == 1

    # 5. PII redaction helper masks sensitive boundary fields
    sanitized = redact_pii_dict(
        {"email": "user@artha.in", "pan": "ABCDE1234F", "note": "PAN ABCDE1234F linked"}
    )
    assert sanitized["email"] != "user@artha.in"
    assert "[REDACTED_PAN]" in sanitized["note"]
