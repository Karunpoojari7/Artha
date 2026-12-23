"""FastAPI router for ARTHA INTEL (/v1/intel)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.base import IntelAnalysis, IntelCorrelation, IntelRecommendation, User
from app.modules.artha_guard.dependencies import get_current_user, require_roles
from app.modules.artha_intel.context_service import (
    acknowledge_alert_intel_context,
    create_context_relationship,
    create_indicator,
    get_alert_intel_context,
    get_indicator_detail,
    get_sentinel_assessment_context,
    get_trace_context_relationships,
    link_indicator_to_case,
    list_case_indicators,
    list_indicators,
    lookup_infrastructure_context,
    transition_indicator_lifecycle,
)
from app.modules.artha_intel.provider_service import (
    list_registered_providers,
    query_providers_and_correlate,
)
from app.modules.artha_intel.schemas import (
    IntelAlertAckRequest,
    IntelAnalysisResponse,
    IntelAnalyzeRequest,
    IntelCaseLinkRequest,
    IntelContextRelationshipCreateRequest,
    IntelCorrelationResponse,
    IntelFindingDetailResponse,
    IntelFindingResponse,
    IntelIndicatorCreateRequest,
    IntelIndicatorDetailResponse,
    IntelIndicatorEventResponse,
    IntelIndicatorLifecycleRequest,
    IntelIndicatorResponse,
    IntelInfraLookupRequest,
    IntelMultiProviderQueryRequest,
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


@intel_router.post(
    "/indicators",
    response_model=IntelIndicatorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_intel_indicator(
    payload: IntelIndicatorCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IntelIndicatorResponse:
    ind = create_indicator(db, actor=current_user, payload=payload)
    return IntelIndicatorResponse.model_validate(ind)


@intel_router.get("/indicators")
def list_intel_indicators(
    q: str | None = Query(default=None, max_length=128),
    indicator_type: str | None = Query(default=None, max_length=32),
    verification_status: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    items = list_indicators(
        db,
        actor=current_user,
        q=q,
        indicator_type=indicator_type,
        verification_status=verification_status,
        limit=limit,
    )
    return {
        "items": [IntelIndicatorResponse.model_validate(i).model_dump(mode="json") for i in items],
        "total": len(items),
    }


@intel_router.get("/indicators/{indicator_id}", response_model=IntelIndicatorDetailResponse)
def get_intel_indicator(
    indicator_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IntelIndicatorDetailResponse:
    ind, events = get_indicator_detail(db, actor=current_user, indicator_id=indicator_id)
    base = IntelIndicatorResponse.model_validate(ind).model_dump()
    return IntelIndicatorDetailResponse(
        **base,
        events=[IntelIndicatorEventResponse.model_validate(e) for e in events],
    )


@intel_router.post("/indicators/{indicator_id}/lifecycle", response_model=IntelIndicatorResponse)
def transition_intel_indicator(
    indicator_id: uuid.UUID,
    payload: IntelIndicatorLifecycleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IntelIndicatorResponse:
    ind = transition_indicator_lifecycle(
        db, actor=current_user, indicator_id=indicator_id, payload=payload
    )
    return IntelIndicatorResponse.model_validate(ind)


@intel_router.post("/indicators/{indicator_id}/link-case", response_model=IntelIndicatorResponse)
def link_intel_indicator_to_case(
    indicator_id: uuid.UUID,
    payload: IntelCaseLinkRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> IntelIndicatorResponse:
    ind = link_indicator_to_case(
        db, actor=current_user, indicator_id=indicator_id, case_id=payload.case_id, notes=payload.notes
    )
    return IntelIndicatorResponse.model_validate(ind)


@intel_router.get("/providers")
def list_intel_providers(
    _: User = Depends(get_current_user),
) -> dict[str, object]:
    items = list_registered_providers()
    return {"items": items, "total": len(items)}


@intel_router.post("/providers/query")
def query_intel_providers(
    payload: IntelMultiProviderQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return query_providers_and_correlate(
        db,
        actor=current_user,
        indicator_type=payload.indicator_type,
        indicator_value=payload.indicator_value,
        provider_ids=payload.provider_ids,
    )


@intel_router.post("/providers/lookup")
def lookup_intel_provider(
    payload: IntelInfraLookupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return lookup_infrastructure_context(
        db,
        actor=current_user,
        indicator_type=payload.indicator_type,
        indicator_value=payload.indicator_value,
    )


@intel_router.post("/relationships", status_code=status.HTTP_201_CREATED)
def create_intel_relationship(
    payload: IntelContextRelationshipCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    rel = create_context_relationship(db, actor=current_user, payload=payload)
    return {
        "id": str(rel.id),
        "relationship_type": rel.relationship_type,
        "classification": rel.classification,
        "verification_status": rel.verification_status,
    }


@intel_router.get("/trace/context")
def get_intel_trace_context(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_trace_context_relationships(db, actor=current_user, limit=limit)


@intel_router.get("/sentinel/{assessment_id}/context")
def get_intel_sentinel_context(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_sentinel_assessment_context(db, actor=current_user, assessment_id=assessment_id)


@intel_router.get("/alerts/{alert_id}/context")
def get_intel_alert_context_endpoint(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return get_alert_intel_context(db, actor=current_user, alert_id=alert_id)


@intel_router.post("/alerts/{alert_id}/acknowledge-context")
def acknowledge_intel_alert_context_endpoint(
    alert_id: uuid.UUID,
    payload: IntelAlertAckRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return acknowledge_alert_intel_context(
        db, actor=current_user, alert_id=alert_id, notes=payload.notes
    )


@intel_router.get("/cases/{case_id}/indicators")
def get_case_intel_indicators(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    items = list_case_indicators(db, actor=current_user, case_id=case_id)
    return {
        "items": [IntelIndicatorResponse.model_validate(i).model_dump(mode="json") for i in items],
        "total": len(items),
    }
