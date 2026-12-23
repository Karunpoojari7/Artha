"""Service layer for ARTHA SENTINEL: feature extraction, rule evaluation, ML scoring, and persistence."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from fastapi import status
from intelligence.anomaly import (
    build_synthetic_training_vectors,
    score_with_isolation_forest,
    train_baseline_isolation_forest,
)
from intelligence.features import (
    FEATURE_SCHEMA_VERSION,
    TxnRecord,
    compute_temporal_stage_features,
)
from intelligence.rules import RULE_CATALOG, RULE_SET_VERSION, evaluate_deterministic_rules
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import (
    AssessmentEvidenceRef,
    BankAccount,
    DetectionFinding,
    DetectionRuleRecord,
    FinancialConnection,
    MLModelVersion,
    RiskAssessment,
    Transaction,
    User,
)
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership
from app.modules.artha_sentinel.schemas import RuleDefinitionResponse, TrainBaselineRequest

ENGINE_VERSION = "sentinel-0.1.0"
_ARTIFACTS_DIR = Path(__file__).resolve().parents[3] / ".artha_models"


def _sync_rule_catalog(db: Session) -> None:
    """Ensure versioned rule metadata records exist in detection_rules."""
    existing_ids = set(db.scalars(select(DetectionRuleRecord.rule_id)).all())
    for r in RULE_CATALOG:
        if r.rule_id not in existing_ids:
            db.add(
                DetectionRuleRecord(
                    rule_id=r.rule_id,
                    version=r.version,
                    category=r.category,
                    name=r.name,
                    description=r.description,
                    rationale=r.rationale,
                    severity=r.severity,
                    thresholds_json=r.thresholds,
                    is_active=True,
                )
            )


def list_rule_definitions() -> list[RuleDefinitionResponse]:
    """Return all deterministic rule definitions from the versioned catalog."""
    return [
        RuleDefinitionResponse(
            rule_id=r.rule_id,
            version=r.version,
            category=r.category,
            name=r.name,
            description=r.description,
            rationale=r.rationale,
            severity=r.severity,
            thresholds=r.thresholds,
        )
        for r in RULE_CATALOG
    ]


def get_active_ml_model(db: Session) -> MLModelVersion | None:
    return db.scalar(
        select(MLModelVersion)
        .where(MLModelVersion.status == "active")
        .order_by(MLModelVersion.created_at.desc())
    )


def train_and_register_baseline_model(
    db: Session,
    *,
    actor: User,
    payload: TrainBaselineRequest,
    artifacts_dir: Path | None = None,
) -> MLModelVersion:
    """Train a synthetic Isolation Forest baseline, store artifact, and register metadata."""
    existing = db.scalar(
        select(MLModelVersion).where(MLModelVersion.model_version == payload.model_version)
    )
    if existing is not None:
        raise ArthaError(
            code="MODEL_VERSION_EXISTS",
            message=f"Model version '{payload.model_version}' is already registered.",
            status_code=status.HTTP_409_CONFLICT,
        )

    vectors = build_synthetic_training_vectors(
        seed=payload.random_seed, count=payload.sample_count
    )
    trained = train_baseline_isolation_forest(
        vectors,
        model_version=payload.model_version,
        random_seed=payload.random_seed,
    )

    target_dir = artifacts_dir or _ARTIFACTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    artifact_file = target_dir / f"{trained.model_name}_{trained.model_version}.pkl"
    artifact_file.write_bytes(trained.artifact_bytes)

    # Mark prior active models inactive
    db.execute(
        update(MLModelVersion)
        .where(MLModelVersion.status == "active")
        .values(status="superseded")
    )

    record = MLModelVersion(
        model_name=trained.model_name,
        model_version=trained.model_version,
        feature_schema_version=trained.feature_schema_version,
        algorithm=trained.algorithm,
        training_source=trained.training_source,
        training_sample_count=trained.training_sample_count,
        random_seed=trained.random_seed,
        artifact_sha256=trained.artifact_sha256,
        artifact_path=str(artifact_file),
        metrics_json={"contamination": 0.05, "n_estimators": 100},
        limitations=trained.limitations,
        status="active",
    )
    db.add(record)
    record_audit_event(
        db,
        actor_id=actor.id,
        action="sentinel.model_trained",
        resource_type="ml_model_version",
        resource_id=trained.model_version,
        metadata={
            "algorithm": trained.algorithm,
            "sample_count": trained.training_sample_count,
            "sha256": trained.artifact_sha256,
        },
    )
    db.commit()
    db.refresh(record)
    return record


def _aggregate_rule_score(findings: list) -> Decimal:
    """Aggregate rule contributions with per-category correlation dampening (capped at 100.00)."""
    by_category: dict[str, list[Decimal]] = {}
    for f in findings:
        by_category.setdefault(f.category, []).append(f.score_contribution)

    total = Decimal("0.00")
    for contribs in by_category.values():
        ordered = sorted(contribs, reverse=True)
        total += ordered[0] + sum((c * Decimal("0.50") for c in ordered[1:]), Decimal("0.00"))
    return min(Decimal("100.00"), total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def activate_model_version(
    db: Session,
    *,
    actor: User,
    model_version: str,
) -> MLModelVersion:
    """Explicitly activate (or roll back to) a registered ML model version."""
    target = db.scalar(
        select(MLModelVersion).where(MLModelVersion.model_version == model_version)
    )
    if target is None:
        raise ArthaError(
            code="MODEL_VERSION_NOT_FOUND",
            message=f"Model version '{model_version}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    db.execute(
        update(MLModelVersion)
        .where(MLModelVersion.status == "active")
        .values(status="superseded")
    )
    target.status = "active"
    record_audit_event(
        db,
        actor_id=actor.id,
        action="sentinel.model_activated",
        resource_type="ml_model_version",
        resource_id=target.model_version,
        metadata={"sha256": target.artifact_sha256},
    )
    db.commit()
    db.refresh(target)
    return target


def _risk_level_from_score(score: Decimal) -> str:
    if score >= Decimal("70.00"):
        return "high"
    if score >= Decimal("35.00"):
        return "medium"
    if score > Decimal("0.00"):
        return "low"
    return "minimal"


def _build_explanation(
    score: Decimal,
    risk_level: str,
    findings_count: int,
    ml_used: bool,
    stage: str = "immediate",
) -> str:
    stage_prefix = "[RETROSPECTIVE] " if stage == "retrospective" else ("[EVOLVING] " if stage == "evolving" else "")
    if findings_count == 0 and risk_level == "minimal":
        return (
            f"{stage_prefix}No deterministic risk rules triggered for this transaction "
            f"(heuristic index {score}/100). This advisory assessment is based on available "
            "data only and does not guarantee transaction safety."
        )
    method_desc = "deterministic rules and baseline anomaly signals" if ml_used else "deterministic rules"
    return (
        f"{stage_prefix}This transaction is rated '{risk_level}' (heuristic index {score}/100) based on "
        f"{findings_count} finding(s) from {method_desc}. This assessment is advisory only, "
        "is not a fraud probability, and is not a confirmed fraud finding."
    )


def _build_explanation_details(
    *,
    txn: Transaction,
    stage: str,
    evaluation_as_of: datetime | None,
    score: Decimal,
    risk_level: str,
    findings: list[object],
    parent_assessment_id: uuid.UUID | None,
) -> dict[str, object]:
    occurred_utc = txn.occurred_at.astimezone(UTC) if txn.occurred_at.tzinfo else txn.occurred_at.replace(tzinfo=UTC)
    occurred_ist = occurred_utc + timedelta(hours=5, minutes=30)
    contributing_ids = list(
        dict.fromkeys(
            [str(txn.id)]
            + [str(ev_id) for f in findings for ev_id, _ in f.evidence_refs]
        )
    )
    rules_triggered = [
        {
            "rule_id": f.rule_id,
            "rule_version": f.rule_version,
            "category": f.category,
            "severity": f.severity,
            "title": f.title,
            "rationale": f.rationale,
        }
        for f in findings
    ]
    why_suspicious = (
        "; ".join(f.rationale for f in findings)
        if findings
        else "No deterministic risk rules triggered at this evaluation stage."
    )
    recommendations: list[str] = []
    rule_ids = {f.rule_id for f in findings}
    if "CP-001" in rule_ids or "CP-002" in rule_ids or "CP-003" in rule_ids:
        recommendations.append("Verify beneficiary/counterparty identity and relationship with account holder.")
    if "FM-001" in rule_ids or "FM-002" in rule_ids:
        recommendations.append("Inspect 24h inflow provenance and downstream money trail in ARTHA TRACE.")
    if "TIME-001" in rule_ids or "VEL-001" in rule_ids or "VEL-002" in rule_ids:
        recommendations.append("Review authentication, device, and IP session logs in ARTHA GUARD.")
    if not recommendations:
        recommendations.append("Retain transaction in monitoring baseline; re-evaluate if subsequent burst activity arrives.")

    return {
        "what_happened": f"{txn.direction.upper()} of {txn.amount_minor} paise ({txn.transaction_type or 'UNKNOWN'}) involving counterparty '{txn.counterparty or 'unknown'}'",
        "when_occurred_utc": occurred_utc.isoformat(),
        "when_occurred_ist": occurred_ist.strftime("%Y-%m-%dT%H:%M:%S+05:30"),
        "assessment_stage": stage,
        "is_retrospective": stage == "retrospective",
        "evaluation_as_of": (
            (evaluation_as_of.astimezone(UTC) if evaluation_as_of.tzinfo else evaluation_as_of.replace(tzinfo=UTC)).isoformat()
            if evaluation_as_of is not None
            else None
        ),
        "parent_immediate_assessment_id": str(parent_assessment_id) if parent_assessment_id else None,
        "heuristic_index": str(score),
        "risk_level": risk_level,
        "rules_triggered": rules_triggered,
        "contributing_transaction_ids": contributing_ids,
        "why_suspicious": why_suspicious,
        "recommended_additional_evidence": recommendations,
    }


def assess_transaction(
    db: Session,
    *,
    user: User,
    transaction_id: uuid.UUID,
    stage: str = "immediate",
    evaluation_as_of: datetime | None = None,
) -> RiskAssessment:
    """Run explainable hybrid risk assessment on an authorized transaction."""
    if stage not in {"immediate", "evolving", "retrospective"}:
        raise ArthaError(
            code="INVALID_ASSESSMENT_STAGE",
            message=f"Unsupported temporal assessment stage '{stage}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    row = db.execute(
        select(Transaction, BankAccount, FinancialConnection)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(Transaction.id == transaction_id)
    ).first()

    if row is None:
        raise ArthaError(
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    txn, account, conn = row
    enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))

    parent_assessment_id: uuid.UUID | None = None
    if stage in {"evolving", "retrospective"}:
        prior_immediate = db.scalar(
            select(RiskAssessment)
            .where(RiskAssessment.transaction_id == txn.id)
            .order_by(RiskAssessment.assessed_at.asc())
        )
        if prior_immediate is not None:
            parent_assessment_id = prior_immediate.id

    stmt = select(Transaction).where(Transaction.account_id == account.id)
    if stage == "immediate":
        stmt = stmt.where(Transaction.occurred_at <= txn.occurred_at)
    elif evaluation_as_of is not None:
        stmt = stmt.where(Transaction.occurred_at <= evaluation_as_of)

    history_rows = list(
        db.scalars(
            stmt.order_by(Transaction.occurred_at.asc(), Transaction.id.asc())
        ).all()
    )

    target_rec = TxnRecord(
        id=txn.id,
        amount_minor=txn.amount_minor,
        direction=txn.direction,
        transaction_type=txn.transaction_type,
        counterparty=txn.counterparty,
        occurred_at=txn.occurred_at,
    )
    history_recs = [
        TxnRecord(
            id=h.id,
            amount_minor=h.amount_minor,
            direction=h.direction,
            transaction_type=h.transaction_type,
            counterparty=h.counterparty,
            occurred_at=h.occurred_at,
        )
        for h in history_rows
    ]

    features = compute_temporal_stage_features(
        target_rec,
        history_recs,
        stage=stage,
        evaluation_as_of=evaluation_as_of,
    )
    findings = evaluate_deterministic_rules(target_rec, features)

    rule_score = _aggregate_rule_score(findings)

    limitations = list(features.data_quality_notes)
    limitations.append(
        "Risk score is an uncalibrated heuristic index (0-100), not a fraud probability."
    )
    if conn.status != "active":
        limitations.append(f"Source connection status is '{conn.status}'.")
    if conn.freshness_status != "current":
        limitations.append(f"Source connection freshness is '{conn.freshness_status}'.")

    active_model = get_active_ml_model(db)
    ml_score: Decimal | None = None
    model_version_used = "none"
    detection_method = "deterministic_rules"

    if active_model is not None and active_model.artifact_path:
        artifact_path = Path(active_model.artifact_path).resolve()
        trusted_root = _ARTIFACTS_DIR.resolve()
        if not artifact_path.is_relative_to(trusted_root):
            limitations.append("Registered ML artifact path is outside trusted storage; skipped.")
        elif artifact_path.is_file():
            try:
                ml_score, model_version_used = score_with_isolation_forest(
                    artifact_path.read_bytes(),
                    active_model.artifact_sha256,
                    features,
                )
                detection_method = "hybrid_rules_iforest"
                limitations.append(active_model.limitations)
            except ValueError as exc:
                limitations.append(f"Baseline ML model skipped: {exc}")
        else:
            limitations.append("Registered ML artifact file was unavailable; used deterministic rules only.")
    else:
        limitations.append("No active ML anomaly model registered; used deterministic rules only.")

    if ml_score is not None:
        combined = min(
            Decimal("100.00"),
            (rule_score * Decimal("0.70") + ml_score * Decimal("0.30")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
    else:
        combined = rule_score

    risk_level = _risk_level_from_score(combined)
    explanation = _build_explanation(combined, risk_level, len(findings), ml_score is not None, stage=stage)
    explanation_details = _build_explanation_details(
        txn=txn,
        stage=stage,
        evaluation_as_of=evaluation_as_of,
        score=combined,
        risk_level=risk_level,
        findings=findings,
        parent_assessment_id=parent_assessment_id,
    )
    snapshot_dict = features.to_dict()
    snapshot_dict["temporal_context"] = {
        "assessment_stage": stage,
        "is_retrospective": stage == "retrospective",
        "parent_assessment_id": str(parent_assessment_id) if parent_assessment_id else None,
        "evaluation_as_of": explanation_details["evaluation_as_of"],
    }
    snapshot_dict["explanation_details"] = explanation_details

    reasons_payload: list[dict[str, object]] = [
        {
            "code": f.rule_id,
            "version": f.rule_version,
            "category": f.category,
            "severity": f.severity,
            "description": f.rationale,
        }
        for f in findings
    ]
    if ml_score is not None:
        reasons_payload.append(
            {
                "code": "ML_ANOMALY_INDEX",
                "version": model_version_used,
                "category": "anomaly_detection",
                "severity": "advisory",
                "description": f"Isolation Forest heuristic anomaly index: {ml_score}/100.",
            }
        )

    _sync_rule_catalog(db)

    assessment = RiskAssessment(
        user_id=conn.user_id,
        account_id=account.id,
        transaction_id=txn.id,
        score=combined,
        risk_level=risk_level,
        score_type="heuristic_index",
        detection_method=detection_method,
        engine_version=ENGINE_VERSION,
        feature_version=FEATURE_SCHEMA_VERSION,
        model_version=model_version_used,
        rule_version=RULE_SET_VERSION,
        reasons=reasons_payload,
        explanation=explanation,
        limitations=limitations,
        features_snapshot=snapshot_dict,
    )
    db.add(assessment)
    db.flush()

    seen_evidence_keys: set[tuple[uuid.UUID | None, uuid.UUID, str]] = set()
    for f in findings:
        finding_rec = DetectionFinding(
            assessment_id=assessment.id,
            rule_id=f.rule_id,
            rule_version=f.rule_version,
            category=f.category,
            severity=f.severity,
            score_contribution=f.score_contribution,
            title=f.title,
            rationale=f.rationale,
            details_json=f.details,
        )
        db.add(finding_rec)
        db.flush()

        for ev_txn_id, role in f.evidence_refs:
            key = (finding_rec.id, ev_txn_id, role)
            if key not in seen_evidence_keys:
                seen_evidence_keys.add(key)
                db.add(
                    AssessmentEvidenceRef(
                        assessment_id=assessment.id,
                        finding_id=finding_rec.id,
                        transaction_id=ev_txn_id,
                        role_in_evidence=role,
                    )
                )

    # Always preserve reference to the assessed target transaction
    if not findings:
        db.add(
            AssessmentEvidenceRef(
                assessment_id=assessment.id,
                finding_id=None,
                transaction_id=txn.id,
                role_in_evidence="target_transaction",
            )
        )

    audit_action = (
        "sentinel.retrospective_assessed"
        if stage == "retrospective"
        else ("sentinel.evolving_assessed" if stage == "evolving" else "sentinel.risk_assessed")
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action=audit_action,
        resource_type="risk_assessment",
        resource_id=str(assessment.id),
        metadata={
            "transaction_id": str(txn.id),
            "risk_level": risk_level,
            "score": str(combined),
            "assessment_stage": stage,
            "engine_version": ENGINE_VERSION,
        },
    )
    db.commit()
    db.refresh(assessment)
    return assessment


def list_assessments_for_user(
    db: Session, *, user: User, limit: int = 50, offset: int = 0
) -> list[RiskAssessment]:
    stmt = (
        select(RiskAssessment)
        .where(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())


def get_assessment_for_user(
    db: Session, *, user: User, assessment_id: uuid.UUID
) -> tuple[RiskAssessment, list[DetectionFinding], list[AssessmentEvidenceRef]]:
    assessment = db.get(RiskAssessment, assessment_id)
    if assessment is None or assessment.user_id is None:
        raise ArthaError(
            code="ASSESSMENT_NOT_FOUND",
            message="Risk assessment not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(assessment.user_id, user, allow_roles=("analyst", "admin"))

    findings = list(
        db.scalars(
            select(DetectionFinding)
            .where(DetectionFinding.assessment_id == assessment.id)
            .order_by(DetectionFinding.score_contribution.desc())
        ).all()
    )
    evidence_refs = list(
        db.scalars(
            select(AssessmentEvidenceRef).where(
                AssessmentEvidenceRef.assessment_id == assessment.id
            )
        ).all()
    )
    return assessment, findings, evidence_refs
