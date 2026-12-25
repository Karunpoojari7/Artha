# Model 1 — End-to-End & Regression Test Report (Stage 09)

## 1. Automated Test Coverage
- **Backend Model 1 (`tests/test_scam_*.py`):** URL normalization, lexical rules, synthetic URL corpus (`24` URLs), message rules, language detection, synthetic message corpus (`20` messages), threat-intel provider (10 failure/cache/rate scenarios), risk aggregation & explainability, Stage 08 `/v1/scam-analysis/*` routes, Stage 02 infra & Alembic `0015`/`0016` upgrade/downgrade, and Stage 09 security/QA tests.
- **Backend Regression:** Full `pytest` suite + `ruff check`.
- **Web (`apps/web`):** `npm test -- --run` (including `scam_detector.test.tsx`), `npm run lint`, and `npm run build` (`next build`).
- **Flutter (`apps/mobile`):** `flutter analyze`, `flutter test` (including `scam_detector_test.dart`), and `flutter build apk --debug`.

## 2. Environment Notes
- Backend `pytest` runs against isolated per-test SQLite databases (`tests/conftest.py`) and `mock` threat-intel provider.
- Docker Compose containers (`artha-postgres`, `artha-redis`, `artha-rabbitmq`, `artha-backend`) are running and healthy; rebuilding `artha-backend` and running `alembic upgrade head` inside Docker is required to serve Model 1 routes from the Docker container.
