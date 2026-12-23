"""FastAPI router for ARTHA INTEL (/v1/intel)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.base import IntelAnalysis, IntelCorrelation, IntelRecommendation, User
from app.modules.artha_guard.dependencies import get_current_user, require_roles
from app.modules.artha_intel.schemas import (
    IntelAnalysisResponse,
    IntelAnalyzeRequest,
    IntelCorrelationResponse,
    IntelFindingDetailResponse,
    IntelFindingResponse,
    IntelRecommendationResponse,
    IntelReviewEventResponse,
    IntelReviewRequest,
)
from app.modules.artha_intel.service import (
    get_entity_intel,
    get_finding_detail,
    get_intel_overview,
    get_network_intel_for_actor,
    get_transaction_intel,
    list_intel_findings,
    review_intel_finding,
    run_intel_analysis,
)

intel_router = APIRouter(prefix="/intel", tags=["ARTHA INTEL"])


@intel_router.post("/analyze", status_code=status.HTTP_201_CREATED)
def analyze_intelligence(
    payload: IntelAnalyzeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    corr_id = request.headers.get("X-Correlation-ID")
    analysis, findings = run_intel_analysis(
        db, actor=current_user, payload=payload, correlation_id=corr_id
    )
    return {
        "analysis": IntelAnalysisResponse.model_validate(analysis).model_dump(mode="json"),
        "findings": [
            IntelFindingResponse.model_validate(f).model_dump(mode="json") for f in findings
        ],
    }


@intel_router.get("/overview")
def intel_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_intel_overview(db, actor=current_user)


@intel_router.get("/findings")
def list_findings(
    pattern_code: str | None = Query(default=None, max_length=32),
    review_status: str | None = Query(default=None, max_length=32),
    min_score: int | None = Query(default=None, ge=0, le=100),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    items = list_intel_findings(
        db,
        actor=current_user,
        pattern_code=pattern_code,
        review_status=review_status,
        min_score=min_score,
        limit=limit,
    )
    return {
        "items": [IntelFindingResponse.model_validate(f).model_dump(mode="json") for f in items],
        "total": len(items),
    }


@intel_router.get("/findings/{finding_id}", response_model=IntelFindingDetailResponse)
def get_finding(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IntelFindingDetailResponse:
    finding, corrs, recs, events = get_finding_detail(
        db, actor=current_user, finding_id=finding_id
    )
    base = IntelFindingResponse.model_validate(finding).model_dump()
    return IntelFindingDetailResponse(
        **base,
        correlations=[IntelCorrelationResponse.model_validate(c) for c in corrs],
        recommendations=[IntelRecommendationResponse.model_validate(r) for r in recs],
        review_events=[IntelReviewEventResponse.model_validate(e) for e in events],
    )


@intel_router.post("/findings/{finding_id}/review", response_model=IntelFindingResponse)
def review_finding(
    finding_id: uuid.UUID,
    payload: IntelReviewRequest,
    request: Request,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> IntelFindingResponse:
    corr_id = request.headers.get("X-Correlation-ID")
    updated = review_intel_finding(
        db, actor=current_user, finding_id=finding_id, payload=payload, correlation_id=corr_id
    )
    return IntelFindingResponse.model_validate(updated)


@intel_router.get("/network")
def network_intelligence(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_network_intel_for_actor(db, actor=current_user)


@intel_router.get("/entities/{entity_id}")
def entity_intelligence(
    entity_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_entity_intel(db, actor=current_user, entity_id=entity_id)


@intel_router.get("/transactions/{transaction_id}")
def transaction_intelligence(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_transaction_intel(db, actor=current_user, transaction_id=transaction_id)


@intel_router.get("/correlations")
def list_correlations(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    stmt = select(IntelCorrelation)
    if current_user.role.lower() not in {"analyst", "admin"}:
        stmt = stmt.where(IntelCorrelation.owner_user_id == current_user.id)
    items = db.scalars(stmt.order_by(desc(IntelCorrelation.created_at)).limit(limit)).all()
    return {
        "items": [IntelCorrelationResponse.model_validate(c).model_dump(mode="json") for c in items]
    }


@intel_router.get("/recommendations")
def list_recommendations(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    stmt = select(IntelRecommendation)
    if current_user.role.lower() not in {"analyst", "admin"}:
        stmt = stmt.where(IntelRecommendation.owner_user_id == current_user.id)
    items = db.scalars(stmt.order_by(IntelRecommendation.priority_rank).limit(limit)).all()
    return {
        "items": [
            IntelRecommendationResponse.model_validate(r).model_dump(mode="json") for r in items
        ]
    }


@intel_router.get("/history")
def list_history(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    stmt = select(IntelAnalysis)
    if current_user.role.lower() not in {"analyst", "admin"}:
        stmt = stmt.where(IntelAnalysis.owner_user_id == current_user.id)
    items = db.scalars(stmt.order_by(desc(IntelAnalysis.created_at)).limit(limit)).all()
    return {
        "items": [IntelAnalysisResponse.model_validate(a).model_dump(mode="json") for a in items]
    }
