# ARTHA Zero-Downtime Shadow Kit — Deployment Guide

## 1. Prerequisites
- Docker Engine / Docker Desktop with Compose v2, OR Python 3.11+.
- Strong random secrets for `SHADOW_HASH_SECRET` (>= 16 chars) and `SHADOW_ADMIN_TOKEN`.

## 2. Standalone Docker Deployment
```powershell
cd D:\Artha\ARTHA-Platform\shadow-kit
copy .env.example .env
# Edit .env with real random secrets (never commit .env)
docker compose up -d --build
```

## 3. Verify Health & Readiness
```powershell
Invoke-RestMethod http://127.0.0.1:8090/health
Invoke-RestMethod http://127.0.0.1:8090/ready
```

## 4. Local Python Execution (Without Docker)
```powershell
cd D:\Artha\ARTHA-Platform
$env:SHADOW_HASH_SECRET = "your-strong-secret-at-least-16-chars"
$env:PYTHONPATH = "D:\Artha\ARTHA-Platform\shadow-kit;D:\Artha\ARTHA-Platform\backend;D:\Artha\ARTHA-Platform"
.\backend\.venv\Scripts\python.exe shadow-kit/scripts/run_offline_replay.py `
  --input shadow-kit/sample_data/synthetic_bank_transactions.csv `
  --mapping shadow-kit/config/generic_bank_csv.example.json `
  --approval shadow-kit/sample_data/sample_approval.json `
  --out-dir shadow-kit/output
```
