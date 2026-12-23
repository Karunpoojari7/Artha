# ARTHA Dependency & Supply-Chain Inventory

**Date:** 2026-12-23

## 1. Python Backend (`backend/.venv` — 62 installed packages)
- **Core Stack**: `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `psycopg`, `pydantic`, `pydantic-settings`, `argon2-cffi`, `PyJWT`, `scikit-learn`, `xgboost`, `networkx`, `python-multipart`.
- **Status**: No `pip-audit` tool installed in `.venv`; lock/pinning via `pyproject.toml` / `requirements` recommended before pilot.

## 2. Web Console (`apps/web/package-lock.json`)
- **Production Stack**: `next` (15.5.31), `react` (19.x), `react-dom` (19.x), `lucide-react`.
- **Dev/Test Stack**: `vitest`, `@testing-library/react`, `@playwright/test`, `eslint`, `tailwindcss` v4.
- **`npm audit --omit=dev` Observed Output**: `{"info":0,"low":0,"moderate":1,"high":1,"critical":0,"total":2}` — 1 moderate and 1 high vulnerability in production transitive dependencies; triage/patch before external pilot.

## 3. Mobile Application (`apps/mobile/pubspec.lock`)
- **Flutter/Dart Stack**: Flutter 3.50.1, Dart 3.14.0, `material_ui` (1.14.0), `http` (1.7.0), `flutter_secure_storage` (9.2.4), `intl` (0.20.3).
- **Android Gradle**: Generated via `flutter create`; Android APK compilation pending Android SDK installation.
