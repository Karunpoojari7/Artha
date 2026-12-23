# ARTHA Observability & Security Monitoring

## 1. Implemented Telemetry
- **Structured JSON Logging (`backend/app/core/logging.py`)**: Emits UTC timestamps, logger name, and `X-Correlation-ID` with sensitive-field redaction (never logs passwords, tokens, bank statements, or evidence bytes).
- **Operational & Security Counters (`backend/app/core/observability.py`)**:
  - `http_requests_total`
  - `http_401_unauthorized_total` (authentication failure / invalid token signal)
  - `http_403_forbidden_total` (authorization / cross-user probe signal)
  - `http_5xx_errors_total`
- **Role-Gated Metrics Endpoint**: `GET /v1/ops/metrics` requires `analyst` or `admin` (`403 FORBIDDEN` for `customer`).
- **Health & Readiness**: `GET /v1/health` (liveness) and `GET /v1/health/ready` (DB `SELECT 1` without DSN/credential leakage).
- **Audit Trail (`audit_events`)**: Persists security-sensitive operations across GUARD, CONNECT, SENTINEL, TRACE, ALERT, RESPONSE, and INTEL.

## 2. Pilot Monitoring Recommendations
- Ship JSON stdout logs to centralized SIEM/log aggregation (e.g., Loki/OpenSearch) with alerting on spikes in `http_401_unauthorized_total`, `http_403_forbidden_total`, `RATE_LIMIT_EXCEEDED`, and `EVIDENCE_INTEGRITY_FAILED`.
