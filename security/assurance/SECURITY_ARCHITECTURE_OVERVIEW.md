# ARTHA Security Architecture Overview

> [!IMPORTANT]
> This document describes ARTHA's source-verified security architecture across all seven backend modules, Web Console, Mobile App, and Infrastructure. It is an engineering and assurance reference, **not** legal compliance certification.

---

## 1. Security Layers & Trust Boundaries

```mermaid
flowchart TB
    subgraph Clients["Untrusted / Client Boundary"]
        WEB["Web Analyst Console (Next.js)\nIn-memory access token + HttpOnly cookie"]
        MOB["Android Analyst App (Flutter)\nSecureTokenStore, allowBackup=false"]
    end

    subgraph Edge["API Edge & Transport Controls"]
        HDR["SecurityHeadersMiddleware\nnosniff, DENY, no-store, Referrer/Permissions"]
        RL["DistributedRateLimiter\nRedis ZSET / local fallback on client.host"]
        JWT["GUARD JWT & RBAC\nHS256 PyJWT + get_current_user + require_roles"]
    end

    subgraph Core["ARTHA Seven-Module Core (FastAPI + SQLAlchemy ORM)"]
        GUARD["ARTHA GUARD\nArgon2id, Refresh Rotation, enforce_ownership, AuditEvent"]
        CONN["ARTHA CONNECT\nverify_active_consent, sanitize_csv_cell, BIGINT paise"]
        SENT["ARTHA SENTINEL\nCausal immediate baseline, append-only assessments"]
        TRAC["ARTHA TRACE\nUser-scoped graph, bounded hops/paths"]
        ALRT["ARTHA ALERT\nIdempotent ingestion, server-side lifecycle, note isolation"]
        RESP["ARTHA RESPONSE\nMagic-byte/size checks, AES-256-GCM ARTHAENC1, SHA-256"]
        INTL["ARTHA INTEL\nKeyed HMAC-SHA256, AEAD1:, evidence-backed VERIFIED"]
    end

    subgraph Data["Protected Data & External Boundary"]
        DB["Database (PostgreSQL 16 / SQLite test)\nHashed refresh tokens, AuditEvent, ORM"]
        VAULT["Evidence Vault (.artha_evidence)\nAtomic mkstemp+os.replace, outside web root"]
        EXT["External Threat Providers\nHTTPS allowlist + DNS-rebinding/private-IP block"]
    end

    WEB --> HDR
    MOB --> HDR
    HDR --> RL --> JWT --> GUARD
    GUARD --> CONN --> SENT --> ALRT --> RESP
    CONN --> TRAC --> ALRT
    INTL --> SENT
    INTL --> TRAC
    INTL --> RESP
    GUARD --> DB
    RESP --> VAULT
    INTL --> EXT
```

## 2. Sensitive Data & Evidence Flow

```mermaid
sequenceDiagram
    participant U as Authenticated User / Analyst
    participant G as ARTHA GUARD
    participant C as ARTHA CONNECT
    participant R as ARTHA RESPONSE
    participant I as ARTHA INTEL

    U->>G: POST /v1/auth/login (rate-limited)
    G-->>U: Short-lived HS256 JWT + rotating opaque refresh token (SHA-256 stored)
    U->>C: Upload CSV / ingest with active Consent ID
    C->>G: enforce_ownership() + verify_active_consent(scope="ingest")
    C-->>U: Normalized BIGINT paise records (formula-neutralized)
    U->>R: Upload Evidence file (case_id)
    R->>R: Validate MIME, magic bytes, PDF active tags, <=10MB
    R->>R: Compute SHA-256 + Seal AES-256-GCM (ARTHAENC1) -> atomic write
    U->>I: Submit/enrich sensitive indicator (bank_account/phone/device)
    I->>I: Keyed HMAC-SHA256 fingerprint + AES-256-GCM (AEAD1:) encryption
```

## 3. Module-by-Module Security Responsibilities

1. **ARTHA GUARD (`backend/app/modules/artha_guard/`):** Argon2id password hashing, HS256 JWT issuance/validation, single-use refresh-token rotation with reuse detection, `enforce_ownership()` BOLA/IDOR checks, RBAC (`require_roles`), and immutable `AuditEvent` persistence with correlation IDs.
2. **ARTHA CONNECT (`backend/app/modules/artha_connect/`):** Explicit consent verification (`verify_active_consent` checking ownership, status, expiry, revocation, provider/connection, and exact scope), CSV formula injection neutralization (`sanitize_csv_cell`), and integer paise (`BIGINT`) normalization.
3. **ARTHA SENTINEL (`backend/app/modules/artha_sentinel/`):** Causal `immediate` feature isolation (never leaking future transactions), non-destructive `evolving`/`retrospective` assessments, and integer paise calculations.
4. **ARTHA TRACE (`backend/app/modules/artha_trace/`):** User/role-scoped graph isolation, bounded hop/path traversal, and separation of observed transaction edges from inferred context.
5. **ARTHA ALERT (`backend/app/modules/artha_alert/`):** Ownership-checked alert generation, deterministic correlation, server-side lifecycle state machine, and isolation of internal analyst notes.
6. **ARTHA RESPONSE (`backend/app/modules/artha_response/`):** Streaming/bounded upload validation (MIME, extension, magic bytes, prohibited executable/PDF script tokens), symlink/path-traversal prevention, atomic disk writes, `AES-256-GCM` (`ARTHAENC1`) envelope encryption, `SHA-256` integrity verification, and chain-of-custody tracking.
7. **ARTHA INTEL (`backend/app/modules/artha_intel/`):** Keyed `HMAC-SHA256` indicator fingerprinting, `AES-256-GCM` (`AEAD1:`) encryption for `bank_account`/`phone`/`device`, allowlisted HTTPS provider transport with private-IP/DNS-rebinding blocks, and evidence-backed `VERIFIED` transitions.
