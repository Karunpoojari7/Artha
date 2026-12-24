# ADR-0010: Modular Monolith, Hexagonal Boundaries, and Transactional Outbox

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
ARTHA already operates seven cohesive domain modules (`artha_guard`, `artha_connect`, `artha_sentinel`, `artha_trace`, `artha_alert`, `artha_response`, `artha_intel`) backed by PostgreSQL 16, Redis 7, and RabbitMQ. Prematurely splitting into microservices would add operational overhead without business benefit, while leaving modules coupled to ORM/HTTP internals risks architectural erosion.

## Decision
1. **Modular Monolith + Hexagonal Architecture:**
   - Keep PostgreSQL as the primary transactional database with logical table ownership per module (`artha_domain_types.MODULE_TABLE_OWNERSHIP`).
   - Introduce `domain/`, `ports/`, `application/`, and `adapters/` incrementally inside domain modules. `domain/` must have zero imports from `fastapi`, `sqlalchemy`, `redis`, `aio_pika`, or `httpx`.
2. **Shared Packages (`packages/`):**
   - `artha_domain_types`, `artha_contracts` (versioned v1 event schemas), `artha_security_sdk` (boundary PII redaction + constant-time crypto), and `artha_observability` (correlation IDs & audit access events).
3. **Transactional Outbox + Idempotent Consumers + RabbitMQ DLQ:**
   - Domain events (`TransactionIngested`, `RiskScoreCalculated`, `FraudAlertCreated`, `InvestigationOpened`, `EvidenceRegistered`, `ThreatIndicatorEnriched`) are written to `outbox_events` in the **same database transaction** as domain writes (`SqlAlchemyOutboxWriter`).
   - `OutboxRelayService` publishes committed events to RabbitMQ (`artha.events` topic exchange) with exponential backoff retries and routes poison messages to `artha.dlq` + `AuditEvent`.
   - Consumers use `processed_events` (`IdempotentEventConsumer`) to guarantee duplicate deliveries never create duplicate records or alerts.
4. **Automated Enforcement:**
   - `tests/contract/test_architecture_boundaries.py` enforces hexagonal import boundaries and event contract validation in CI.
