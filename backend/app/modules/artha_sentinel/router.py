"""FastAPI router for ARTHA SENTINEL (/v1/risk/*)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from intelligence.features import FEATURE_SCHEMA_VERSION
from intelligence.rules import RULE_SET_VERSION
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user, require_roles
from app.modules.artha_sentinel.schemas import (
    AssessTransactionRequest,
    EngineMetadataResponse,
    EvidenceRefResponse,
    FindingResponse,
    MLModelVersionResponse,
    RiskAssessmentDetailResponse,
    RiskAssessmentResponse,
    RuleDefinitionResponse,
    TrainBaselineRequest,
)
from app.modules.artha_sentinel.service import (
    ENGINE_VERSION,
    activate_model_version,
    assess_transaction,
    get_active_ml_model,
    get_assessment_for_user,
    list_assessments_for_user,
    list_rule_definitions,
    train_and_register_baseline_model,
)

risk_router = APIRouter(prefix="/risk", tags=["ARTHA SENTINEL - Risk Intelligence"])


@risk_router.post(
    "/assess",
    response_model=RiskAssessmentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_risk_assessment(
    payload: AssessTransactionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskAssessmentDetailResponse:
    assessment = assess_transaction(db, user=current_user, transaction_id=payload.transaction_id)
    _, findings, evidence_refs = get_assessment_for_user(
        db, user=current_user, assessment_id=assessment.id
    )
    return RiskAssessmentDetailResponse(
        **RiskAssessmentResponse.model_validate(assessment).model_dump(),
        findings=[FindingResponse.model_validate(f) for f in findings],
        evidence_refs=[EvidenceRefResponse.model_validate(e) for e in evidence_refs],
        features_snapshot=assessment.features_snapshot,
    )


@risk_router.get("/assessments", response_model=list[RiskAssessmentResponse])
def list_risk_assessments(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RiskAssessmentResponse]:
    items = list_assessments_for_user(db, user=current_user, limit=limit, offset=offset)
    return [RiskAssessmentResponse.model_validate(a) for a in items]


@risk_router.get("/assessments/{assessment_id}", response_model=RiskAssessmentDetailResponse)
def get_risk_assessment_detail(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskAssessmentDetailResponse:
    assessment, findings, evidence_refs = get_assessment_for_user(
        db, user=current_user, assessment_id=assessment_id
    )
    return RiskAssessmentDetailResponse(
        **RiskAssessmentResponse.model_validate(assessment).model_dump(),
        findings=[FindingResponse.model_validate(f) for f in findings],
        evidence_refs=[EvidenceRefResponse.model_validate(e) for e in evidence_refs],
        features_snapshot=assessment.features_snapshot,
    )


@risk_router.get("/assessments/{assessment_id}/findings", response_model=list[FindingResponse])
def get_risk_assessment_findings(
    assessment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FindingResponse]:
    _, findings, _ = get_assessment_for_user(
        db, user=current_user, assessment_id=assessment_id
    )
    return [FindingResponse.model_validate(f) for f in findings]


@risk_router.get("/rules", response_model=list[RuleDefinitionResponse])
def get_detection_rules(
    _: User = Depends(get_current_user),
) -> list[RuleDefinitionResponse]:
    return list_rule_definitions()


@risk_router.get("/engine", response_model=EngineMetadataResponse)
def get_engine_metadata(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EngineMetadataResponse:
    active_model = get_active_ml_model(db)
    return EngineMetadataResponse(
        engine_version=ENGINE_VERSION,
        rule_set_version=RULE_SET_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        active_model=(
            MLModelVersionResponse.model_validate(active_model) if active_model else None
        ),
        score_type="heuristic_index",
        advisory_notice=(
            "ARTHA SENTINEL scores are advisory heuristic indices (0-100), "
            "not calibrated fraud probabilities or definitive findings."
        ),
        limitations=[
            "Evaluates only transactions ingested into ARTHA CONNECT.",
            "Baseline Isolation Forest is trained on synthetic data only.",
        ],
    )


@risk_router.post(
    "/models/train-baseline",
    response_model=MLModelVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def train_baseline_model(
    payload: TrainBaselineRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> MLModelVersionResponse:
    record = train_and_register_baseline_model(db, actor=current_user, payload=payload)
    return MLModelVersionResponse.model_validate(record)


@risk_router.post(
    "/models/{model_version}/activate",
    response_model=MLModelVersionResponse,
)
def activate_baseline_model(
    model_version: str,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> MLModelVersionResponse:
    record = activate_model_version(db, actor=current_user, model_version=model_version)
    return MLModelVersionResponse.model_validate(record)
