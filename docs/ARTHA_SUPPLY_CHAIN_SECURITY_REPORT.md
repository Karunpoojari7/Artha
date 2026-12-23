# ARTHA Supply-Chain Security Report (Milestone 18)

- **Node.js (`apps/web`):** `npm audit --omit=dev` $\to$ **0 vulnerabilities** (`package-lock.json` locked, `next@16.5.3`).
- **Python (`backend`):** Key security libraries current (`cryptography==51.0.1`, `argon2-cffi==25.1.0`, `PyJWT==2.15.1`, `fastapi==0.168.4`, `SQLAlchemy==2.1.10`, `psycopg==3.3.10`).
- **Flutter/Dart (`apps/mobile`):** `flutter analyze` $\to$ `No issues found!`; `pubspec.lock` pinned.
- **Docker:** Non-root `artha` user (`UID 10001`), pinned `postgres:16-alpine` and `redis:7-alpine`, `.env.example` free of real secrets.
