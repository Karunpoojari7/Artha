"""FastAPI router for Model 2 — Transaction Anomaly Detection (/v1/anomalies)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import DistributedRateLimiter
from app.models import User
from app.modules.artha_anomaly_detection.baseline_service import BASELINE_VERSION
from app.modules.artha_anomaly_detection.detector import DETECTION_METHOD, MODEL_VERSION
from app.modules.artha_anomaly_detection.schemas import (
    AnomalyAnalysisResponse,
    AnomalyAnalyzeRequest,
    AnomalyFeedbackRequest,
    AnomalyFeedbackResponse,
    AnomalyHealthResponse,
    AnomalyHistoryResponse,
    BaselineRefreshRequest,
    UserBaselineResponse,
)
from app.modules.artha_anomaly_detection.service import (
    analyze_transaction_anomaly,
    get_anomaly_detail,
    get_or_build_user_baseline,
    list_anomaly_history,
    refresh_user_baseline,
    submit_anomaly_feedback,
)
from app.modules.artha_guard.dependencies import get_current_user

anomaly_detection_router = APIRouter(
    prefix="/anomalies", tags=["Transaction Anomaly Detection (Model 2)"]
)

anomaly_rate_limiter = DistributedRateLimiter(max_requests=60, window_seconds=60)


@anomaly_detection_router.get("/health", response_model=AnomalyHealthResponse)
def get_anomaly_module_health() -> AnomalyHealthResponse:
    return AnomalyHealthResponse(
        status="ok",
        module="artha_anomaly_detection",
        model_version=MODEL_VERSION,
        baseline_version=BASELINE_VERSION,
        detection_mode=DETECTION_METHOD,
    )


@anomaly_detection_router.post(
    "/analyze", response_model=AnomalyAnalysisResponse, status_code=status.HTTP_201_CREATED
)
def analyze_transaction(
    payload: AnomalyAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalyAnalysisResponse:
    anomaly_rate_limiter.check(f"anomaly_analyze:{current_user.id}")
    return analyze_transaction_anomaly(
        db,
        user=current_user,
        transaction_id=payload.transaction_id,
        scope=payload.scope,
        refresh_baseline=payload.refresh_baseline,
    )


@anomaly_detection_router.get("/baseline", response_model=UserBaselineResponse)
def get_baseline(
    account_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserBaselineResponse:
    anomaly_rate_limiter.check(f"anomaly_baseline:{current_user.id}")
    baseline = get_or_build_user_baseline(db, user=current_user, account_id=account_id)
    return UserBaselineResponse.model_validate(baseline)


@anomaly_detection_router.post("/baseline/refresh", response_model=UserBaselineResponse)
def refresh_baseline(
    payload: BaselineRefreshRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserBaselineResponse:
    anomaly_rate_limiter.check(f"anomaly_baseline_refresh:{current_user.id}")
    baseline = refresh_user_baseline(
        db,
        user=current_user,
        account_id=payload.account_id,
        window_days=payload.window_days,
    )
    return UserBaselineResponse.model_validate(baseline)


@anomaly_detection_router.get("/history", response_model=AnomalyHistoryResponse)
def get_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalyHistoryResponse:
    items, total = list_anomaly_history(db, user=current_user, limit=limit, offset=offset)
    return AnomalyHistoryResponse(items=items, total=total, limit=limit, offset=offset)


@anomaly_detection_router.get("/{analysis_id}", response_model=AnomalyAnalysisResponse)
def get_analysis(
    analysis_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalyAnalysisResponse:
    return get_anomaly_detail(db, user=current_user, analysis_id=analysis_id)


@anomaly_detection_router.post(
    "/{analysis_id}/feedback",
    response_model=AnomalyFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_feedback(
    analysis_id: uuid.UUID,
    payload: AnomalyFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalyFeedbackResponse:
    anomaly_rate_limiter.check(f"anomaly_fb:{current_user.id}")
    fb = submit_anomaly_feedback(db, user=current_user, analysis_id=analysis_id, payload=payload)
    return AnomalyFeedbackResponse.model_validate(fb)
