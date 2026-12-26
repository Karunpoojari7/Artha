# ARTHA Model 1 — End-to-End Functional & ML Verification

**Date:** 2026-12-26

---

## 1. Running Services & Health
- **Docker Compose:** `backend`, `postgres` (PostgreSQL 16), `redis` (Redis 7), and `rabbitmq` running.
- `GET http://127.0.0.1:8001/v1/health` -> `200 OK` (`{"status":"ok","service":"ARTHA","version":"0.1.0","environment":"development"}`).
- `GET http://127.0.0.1:8001/v1/scam-analysis/health` -> `200 OK` (`engine_version=m1-1.0.0`, `ml_status=ready`, `retention_days=90`).
- `GET http://localhost:3000/scam-detector` -> `200 OK`.

## 2. Real Functionality & Security Scenarios (`http://127.0.0.1:8001/v1`)
1. **Suspicious URL (`https://sbi-kyc-update.top/login`):** `critical:75`
2. **Legitimate URL (`https://www.rbi.org.in/Scripts/NotificationUser.aspx`):** `low:7 (sufficient_evidence)`
3. **Suspicious Message (`Urgent KYC suspended! Share OTP immediately https://bank-verify.co/kyc`):** `critical:91`
4. **Legitimate Message (`Reminder: team standup meeting tomorrow at 10 AM.`):** `low:8`
5. **Re-open Previous Scan (`GET /v1/scam-analysis/scans/{scan_id}`):** `reopen_match=true`
6. **Submit Feedback (`POST /v1/scam-analysis/feedback`):** `201 Created` (`feedback_ok=true`)
7. **Invalid Input (`url="x"`):** `HTTP 422` (`VALIDATION_ERROR`)
8. **Unauthenticated Access (`GET /v1/scam-analysis/history` without token):** `HTTP 401`
9. **Cross-User Isolation (`GET /v1/scam-analysis/scans/{user1_scan_id}` as `user2`):** `HTTP 403`

## 3. Machine Learning Verification (`backend/app/modules/artha_scam_detection/ml_classifier.py`)
- Inspected `.artha_models/` (no pre-saved `.pkl` artefacts on disk; `ml_classifier.py` trains and caches calibrated `TfidfVectorizer` + `LogisticRegression` pipelines from `_SYNTHETIC_URL_TRAIN` / `_SYNTHETIC_MSG_TRAIN` when `.pkl` files are absent, and `ml/train_and_eval.py` provides offline artefact training).
- Executed live inference inside `backend` container:
  - `score_url_ml('https://sbi-kyc-update.top/login')` -> `MlScoreResult(probability=0.6786, status='ready', model_version='m1-url-tfidf-v1')`
  - `score_message_ml('Your bank account will be blocked today. Complete KYC immediately.')` -> `MlScoreResult(probability=0.604, status='ready', model_version='m1-msg-tfidf-v1')`
