# ARTHA Backend — Reproducible Non-Root Container
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/packages/domain-types:/app/packages/contracts:/app/packages/security-sdk:/app/packages/observability

RUN groupadd --gid 10001 artha && \
    useradd --uid 10001 --gid artha --shell /bin/bash --create-home artha

WORKDIR /app

COPY backend/pyproject.toml ./
COPY backend/app ./app
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY intelligence ./intelligence
COPY packages ./packages

RUN pip install --upgrade pip && \
    pip install . && \
    chown -R artha:artha /app

USER artha

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/v1/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
