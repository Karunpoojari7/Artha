# ARTHA Deployment Architecture (Dev / Staging / Controlled Pilot)

## 1. Three-Environment Topology
| Layer | Local Development | Staging | Controlled Institutional Pilot |
|---|---|---|---|
| **Backend API** | FastAPI (`uvicorn --port 8000`) | Containerized FastAPI behind TLS reverse proxy | Multi-worker FastAPI behind WAF/TLS ingress |
| **Database** | PostgreSQL 16 (`docker-compose`) / SQLite unit | Managed PostgreSQL 16 (`sslmode=require`) | Dedicated PostgreSQL 16 with least-privilege app role, TLS, and automated encrypted snapshots |
| **Web Console** | Next.js (`localhost:3000`) | Next.js SSR/Node behind HTTPS | Next.js behind HTTPS with strict `ARTHA_CORS_ORIGINS` |
| **Mobile App** | Flutter debug build (`10.0.2.2:8000`) | Internal APK (`--dart-define=ARTHA_API_BASE_URL=https://...`) | Signed release APK distributed via MDM / internal track |
| **Evidence Vault** | Local `.artha_evidence/` | Isolated volume + daily encrypted backup | Dedicated encrypted volume / S3-compatible object store with SSE-KMS (planned) |
| **Secrets** | `.env` (gitignored) | Secret manager / env injection | KMS / Vault secret injection (`ARTHA_JWT_SECRET_KEY` >=32 chars) |
