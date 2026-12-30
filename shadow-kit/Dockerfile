# ARTHA Zero-Downtime Shadow Kit — Standalone Non-Root Container
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/shadow-kit:/app/backend \
    SHADOW_LOCAL_DATA_DIR=/app/local_data \
    SHADOW_OUTPUT_DIR=/app/output

RUN groupadd --gid 10001 shadow && \
    useradd --uid 10001 --gid shadow --shell /bin/bash --create-home shadow

WORKDIR /app

COPY shadow-kit/pyproject.toml /app/shadow-kit/pyproject.toml
RUN pip install --no-cache-dir \
    fastapi==0.115.12 \
    "uvicorn[standard]==0.34.0" \
    pydantic==2.10.6 \
    pydantic-settings==2.8.1 \
    sqlalchemy==2.0.38 \
    numpy==2.2.3

# Reuse exact production Model 2 + intelligence primitives (read-only)
COPY intelligence/__init__.py /app/intelligence/__init__.py
COPY intelligence/features.py /app/intelligence/features.py
COPY backend/app/__init__.py /app/backend/app/__init__.py
COPY backend/app/models/__init__.py /app/backend/app/models/__init__.py
COPY backend/app/models/base.py /app/backend/app/models/base.py
COPY backend/app/modules/__init__.py /app/backend/app/modules/__init__.py
COPY backend/app/modules/artha_anomaly_detection/__init__.py /app/backend/app/modules/artha_anomaly_detection/__init__.py
COPY backend/app/modules/artha_anomaly_detection/baseline_service.py /app/backend/app/modules/artha_anomaly_detection/baseline_service.py
COPY backend/app/modules/artha_anomaly_detection/feature_extractor.py /app/backend/app/modules/artha_anomaly_detection/feature_extractor.py
COPY backend/app/modules/artha_anomaly_detection/detector.py /app/backend/app/modules/artha_anomaly_detection/detector.py
COPY backend/app/modules/artha_anomaly_detection/explainer.py /app/backend/app/modules/artha_anomaly_detection/explainer.py

# Copy Shadow Kit application
COPY shadow-kit/app /app/shadow-kit/app
COPY shadow-kit/config /app/shadow-kit/config
COPY shadow-kit/scripts /app/shadow-kit/scripts
COPY shadow-kit/sample_data /app/shadow-kit/sample_data

RUN mkdir -p /app/local_data /app/output && \
    chown -R shadow:shadow /app

USER shadow

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--app-dir", "/app/shadow-kit", "--host", "0.0.0.0", "--port", "8090"]
