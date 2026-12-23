# ARTHA Platform

**Your Money. Your Security. Your Control.**

ARTHA is an India-first, hybrid financial crime intelligence platform designed to help individuals and authorized organizations understand financial activity, detect suspicious patterns with explainable reasons, and organize responses to suspected financial fraud.

> **Current Phase:** Phase 0 — Architecture & Backend Foundation (Synthetic/local-first development only).  
> Master product, architecture, security, and compliance specifications live in `../ARTHA-Documentation`.

## Core Product Modules

1. **ARTHA CONNECT** — Financial data connectivity and ingestion.
2. **ARTHA SENTINEL** — Fraud detection and risk monitoring.
3. **ARTHA INTEL** — Threat and financial intelligence.
4. **ARTHA ALERT** — Alert generation and notification.
5. **ARTHA GUARD** — Security, identity and access protection.
6. **ARTHA TRACE** — Financial transaction tracing and relationship analysis.
7. **ARTHA RESPONSE** — Investigation and incident response.

## Quickstart (Local Development)

```powershell
# 1. Start PostgreSQL, Redis, RabbitMQ, and Backend API via Docker Compose
cp .env.example .env
docker compose up --build -d

# 2. Check API health
curl http://localhost:8000/v1/health
```

## Engineering Documentation

- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
- [Development Log](docs/DEVELOPMENT_LOG.md)
- [Technical Decisions](docs/TECHNICAL_DECISIONS.md)
- [Requirement Traceability](docs/REQUIREMENT_TRACEABILITY.md)
