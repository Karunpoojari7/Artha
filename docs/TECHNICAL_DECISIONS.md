# ARTHA Platform — Technical Decisions

Engineering decisions made during implementation, subordinate to `../ARTHA-Documentation/08_DECISIONS/ADRs.md`.

## TD-001: Modular Monolith Package Layout Preserving 7 Product Modules
- **Context:** `ARTHA-Documentation/README.md` suggests generic folders (`auth`, `accounts`, `transactions`), while `PRD.md` and Master Instructions define 7 named modules (`ARTHA CONNECT`, `ARTHA SENTINEL`, `ARTHA INTEL`, `ARTHA ALERT`, `ARTHA GUARD`, `ARTHA TRACE`, `ARTHA RESPONSE`).
- **Decision:** Place all 7 named modules as explicit packages under `backend/app/modules/artha_*` inside the modular FastAPI monolith.
- **Rationale:** Preserves product module identity and clear ownership boundaries while honoring `ADR-001`.

## TD-002: RabbitMQ in Docker Compose with Clean Worker Abstraction
- **Context:** `ADR-007` recommends starting with a simple worker/queue and delaying Kafka; Master Instructions specify RabbitMQ initially with future Kafka migration considered.
- **Decision:** Provision RabbitMQ 3 in `docker-compose.yml` and depend on `aio-pika` in `backend/pyproject.toml`.
- **Rationale:** Satisfies both `ADR-007` (no premature Kafka) and the approved technical baseline.

## TD-003: Cross-Dialect SQLAlchemy Types (`Uuid`, `JSON().with_variant(JSONB(), "postgresql")`)
- **Context:** PostgreSQL is the primary system of record, while fast local unit/migration tests benefit from isolated SQLite execution without requiring a live database server.
- **Decision:** Use SQLAlchemy 2.0 `Uuid` and `JSON().with_variant(JSONB(), "postgresql")` in ORM models and Alembic migrations.
- **Rationale:** Guarantees identical schema semantics in PostgreSQL and reproducible offline unit testing in SQLite.

## TD-004: Pending Decisions Requiring Product/Security Sign-off Before Next Milestones
- **OIDC Provider Selection:** `API_SPECIFICATION.md` prefers an established OIDC provider over custom password/session code. Local-first prototype requires deciding between embedded OIDC-compatible JWT/Argon2id auth vs. Keycloak/ORY in Docker.
- **Encrypted Object Storage:** `SYSTEM_ARCHITECTURE.md` specifies encrypted object storage for incident evidence; local emulator choice (e.g., MinIO vs. encrypted local filesystem adapter) is pending Milestone 5.
