"""Service layer for ARTHA INTEL."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models.base import (
    Alert,
    AuditEvent,
    BankAccount,
    FinancialConnection,
    IntelAnalysis,
    IntelCorrelation,
    IntelFinding,
    IntelRecommendation,
    IntelReviewEvent,
    InvestigationCase,
    TraceEntity,
    Transaction,
    User,
)
from app.modules.artha_intel.correlation import correlate_with_platform_modules
from app.modules.artha_intel.graph_intel import compute_network_intelligence
from app.modules.artha_intel.patterns import FEATURE_VERSION, detect_all_patterns
from app.modules.artha_intel.schemas import IntelAnalyzeRequest, IntelReviewRequest
from app.modules.artha_intel.scoring import SCORING_VERSION, compute_intel_priority_score

ENGINE_VERSION = "intel-v1.0"


def _resolve_target_owner(actor: User, target_user_id: uuid.UUID | None) -> uuid.UUID:
    if target_user_id is None or target_user_id == actor.id:
        return actor.id
    if actor.role.lower() not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="You are not authorized to access another user's intelligence data.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return target_user_id


def run_intel_analysis(
    db: Session,
    *,
    actor: User,
    payload: IntelAnalyzeRequest,
    correlation_id: str | None = None,
) -> tuple[IntelAnalysis, list[IntelFinding]]:
    """Run bounded, deterministic intelligence analysis over authorized transactions."""
    owner_id = _resolve_target_owner(actor, payload.target_user_id)
    now = datetime.now(UTC)
    window_start = now - timedelta(days=payload.window_days)

    txs = db.scalars(
        select(Transaction)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(
            FinancialConnection.user_id == owner_id,
            Transaction.occurred_at >= window_start,
            Transaction.occurred_at <= now,
        )
        .order_by(Transaction.occurred_at.desc())
        .limit(payload.max_transactions)
    ).all()

    tx_map = {str(t.id): t for t in txs}
    candidates = detect_all_patterns(txs)

    all_tx_refs: set[str] = set()
    for c in candidates:
        all_tx_refs.update(c.transaction_refs)
    total_dedup_exposure = sum(
        tx_map[tid].amount_minor for tid in all_tx_refs if tid in tx_map
    )

    analysis = IntelAnalysis(
        owner_user_id=owner_id,
        triggered_by=actor.id,
        window_start=window_start,
        window_end=now,
        engine_version=ENGINE_VERSION,
        feature_version=FEATURE_VERSION,
        scoring_version=SCORING_VERSION,
        transactions_analyzed=len(txs),
        findings_count=len(candidates),
        deduplicated_exposure_minor=total_dedup_exposure,
        summary_json={
            "patterns_triggered": sorted({c.pattern_code for c in candidates}),
            "categories": sorted({c.detection_category for c in candidates}),
            "score_semantics": "investigative_lead_priority_not_fraud_probability",
        },
    )
    db.add(analysis)
    db.flush()

    persisted_findings: list[IntelFinding] = []
    window_key = f"{window_start.date().isoformat()}:{now.date().isoformat()}"

    for cand in candidates:
        ev_digest = hashlib.sha256(
            f"{cand.pattern_code}|{window_key}|{','.join(sorted(cand.transaction_refs))}".encode()
        ).hexdigest()[:40]
        fingerprint = f"{cand.pattern_code}:{ev_digest}"

        existing = db.scalar(
            select(IntelFinding).where(
                IntelFinding.owner_user_id == owner_id,
                IntelFinding.fingerprint == fingerprint,
            )
        )
        if existing is not None:
            persisted_findings.append(existing)
            continue

        corr_signals, finding_exposure = correlate_with_platform_modules(
            db,
            owner_user_id=owner_id,
            transaction_ids=cand.transaction_refs,
            tx_map=tx_map,
        )
        corr_modules = len({s.source_module for s in corr_signals})
        intel_score, breakdown = compute_intel_priority_score(
            base_weight=cand.base_weight,
            unique_transaction_count=len(set(cand.transaction_refs)),
            corroborated_modules_count=corr_modules,
            deduplicated_exposure_minor=finding_exposure,
        )

        finding = IntelFinding(
            analysis_id=analysis.id,
            owner_user_id=owner_id,
            fingerprint=fingerprint,
            pattern_code=cand.pattern_code,
            detection_category=cand.detection_category,
            title=cand.title,
            detection_method=cand.detection_method,
            feature_version=cand.feature_version,
            scoring_version=SCORING_VERSION,
            evidential_strength=cand.evidential_strength,
            confidence_rationale=cand.confidence_rationale,
            intel_score=intel_score,
            score_breakdown_json=breakdown,
            transaction_refs_json=cand.transaction_refs,
            entity_refs_json=cand.entity_refs,
            deduplicated_exposure_minor=finding_exposure,
            window_start=window_start,
            window_end=now,
            explanation=cand.explanation,
            limitations_json=cand.limitations,
            suggested_actions_json=cand.suggested_actions,
            review_status="UNREVIEWED",
        )
        db.add(finding)
        db.flush()

        for sig in corr_signals:
            db.add(
                IntelCorrelation(
                    finding_id=finding.id,
                    owner_user_id=owner_id,
                    source_module=sig.source_module,
                    source_type=sig.source_type,
                    source_id=sig.source_id,
                    correlation_reason=sig.reason,
                )
            )

        for idx, action_text in enumerate(cand.suggested_actions, start=1):
            db.add(
                IntelRecommendation(
                    finding_id=finding.id,
                    owner_user_id=owner_id,
                    priority_rank=idx,
                    action_title=action_text[:200],
                    rationale=cand.confidence_rationale,
                    status="OPEN",
                )
            )

        persisted_findings.append(finding)

    db.add(
        AuditEvent(
            actor_id=actor.id,
            action="INTEL_ANALYSIS_EXECUTED",
            resource_type="intel_analysis",
            resource_id=str(analysis.id),
            correlation_id=correlation_id,
            metadata_json={
                "transactions_analyzed": len(txs),
                "findings_count": len(persisted_findings),
                "engine_version": ENGINE_VERSION,
            },
        )
    )
    db.commit()
    db.refresh(analysis)
    return analysis, persisted_findings


def list_intel_findings(
    db: Session,
    *,
    actor: User,
    pattern_code: str | None = None,
    review_status: str | None = None,
    min_score: int | None = None,
    limit: int = 50,
) -> list[IntelFinding]:
    stmt = select(IntelFinding)
    if actor.role.lower() not in {"analyst", "admin"}:
        stmt = stmt.where(IntelFinding.owner_user_id == actor.id)
    if pattern_code:
        stmt = stmt.where(IntelFinding.pattern_code == pattern_code)
    if review_status:
        stmt = stmt.where(IntelFinding.review_status == review_status)
    if min_score is not None:
        stmt = stmt.where(IntelFinding.intel_score >= min_score)
    return list(db.scalars(stmt.order_by(desc(IntelFinding.intel_score), desc(IntelFinding.detected_at)).limit(limit)).all())


def get_finding_detail(
    db: Session,
    *,
    actor: User,
    finding_id: uuid.UUID,
) -> tuple[IntelFinding, list[IntelCorrelation], list[IntelRecommendation], list[IntelReviewEvent]]:
    finding = db.get(IntelFinding, finding_id)
    if finding is None:
        raise ArthaError(
            code="NOT_FOUND",
            message="Intelligence finding not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if finding.owner_user_id != actor.id and actor.role.lower() not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="You are not authorized to access this intelligence finding.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    corrs = list(
        db.scalars(select(IntelCorrelation).where(IntelCorrelation.finding_id == finding.id)).all()
    )
    recs = list(
        db.scalars(
            select(IntelRecommendation)
            .where(IntelRecommendation.finding_id == finding.id)
            .order_by(IntelRecommendation.priority_rank)
        ).all()
    )
    events = list(
        db.scalars(
            select(IntelReviewEvent)
            .where(IntelReviewEvent.finding_id == finding.id)
            .order_by(IntelReviewEvent.created_at)
        ).all()
    )
    return finding, corrs, recs, events


def review_intel_finding(
    db: Session,
    *,
    actor: User,
    finding_id: uuid.UUID,
    payload: IntelReviewRequest,
    correlation_id: str | None = None,
) -> IntelFinding:
    finding = db.get(IntelFinding, finding_id)
    if finding is None:
        raise ArthaError(
            code="NOT_FOUND",
            message="Intelligence finding not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if actor.role.lower() not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="Only authorized analysts or administrators can review intelligence findings.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if payload.linked_alert_id is not None:
        alert = db.get(Alert, payload.linked_alert_id)
        if alert is None or alert.user_id != finding.owner_user_id:
            raise ArthaError(
                code="INVALID_LINK_TARGET",
                message="Linked alert does not exist within the finding's authorization scope.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        finding.linked_alert_id = alert.id

    if payload.linked_case_id is not None:
        case = db.get(InvestigationCase, payload.linked_case_id)
        if case is None or case.owner_user_id != finding.owner_user_id:
            raise ArthaError(
                code="INVALID_LINK_TARGET",
                message="Linked case does not exist within the finding's authorization scope.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        finding.linked_case_id = case.id

    prev_status = finding.review_status
    finding.review_status = payload.review_status

    db.add(
        IntelReviewEvent(
            finding_id=finding.id,
            actor_id=actor.id,
            action="ANALYST_REVIEW",
            previous_status=prev_status,
            new_status=payload.review_status,
            observation=payload.observation,
        )
    )
    db.add(
        AuditEvent(
            actor_id=actor.id,
            action="INTEL_FINDING_REVIEWED",
            resource_type="intel_finding",
            resource_id=str(finding.id),
            correlation_id=correlation_id,
            metadata_json={"previous_status": prev_status, "new_status": payload.review_status},
        )
    )
    db.commit()
    db.refresh(finding)
    return finding


def get_intel_overview(db: Session, *, actor: User) -> dict[str, object]:
    findings = list_intel_findings(db, actor=actor, limit=200)
    analyses_stmt = select(IntelAnalysis)
    if actor.role.lower() not in {"analyst", "admin"}:
        analyses_stmt = analyses_stmt.where(IntelAnalysis.owner_user_id == actor.id)
    latest_analysis = db.scalar(analyses_stmt.order_by(desc(IntelAnalysis.created_at)).limit(1))

    by_category: dict[str, int] = {}
    unreviewed = 0
    for f in findings:
        by_category[f.detection_category] = by_category.get(f.detection_category, 0) + 1
        if f.review_status == "UNREVIEWED":
            unreviewed += 1

    return {
        "engine_version": ENGINE_VERSION,
        "scoring_version": SCORING_VERSION,
        "total_findings": len(findings),
        "unreviewed_findings": unreviewed,
        "by_category": by_category,
        "latest_analysis": {
            "id": str(latest_analysis.id),
            "transactions_analyzed": latest_analysis.transactions_analyzed,
            "deduplicated_exposure_minor": latest_analysis.deduplicated_exposure_minor,
            "created_at": latest_analysis.created_at.isoformat(),
        }
        if latest_analysis
        else None,
    }


def get_network_intel_for_actor(db: Session, *, actor: User) -> dict[str, object]:
    return compute_network_intelligence(db, owner_user_id=actor.id)


def get_entity_intel(db: Session, *, actor: User, entity_id: uuid.UUID) -> dict[str, object]:
    entity = db.get(TraceEntity, entity_id)
    if entity is None:
        raise ArthaError(
            code="NOT_FOUND",
            message="Entity not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if entity.user_id != actor.id and actor.role.lower() not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="You are not authorized to access this entity's intelligence.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    findings = list_intel_findings(db, actor=actor, limit=100)
    matching = [
        f
        for f in findings
        if str(entity.id) in f.entity_refs_json
        or (entity.normalized_key and f"cp:{entity.normalized_key}" in f.entity_refs_json)
    ]
    return {
        "entity_id": str(entity.id),
        "entity_type": entity.entity_type,
        "label": entity.display_label or entity.normalized_key,
        "resolution_status": entity.resolution_status,
        "related_findings_count": len(matching),
        "related_finding_ids": [str(f.id) for f in matching],
    }


def get_transaction_intel(db: Session, *, actor: User, transaction_id: uuid.UUID) -> dict[str, object]:
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise ArthaError(
            code="NOT_FOUND",
            message="Transaction not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    account = db.get(BankAccount, tx.account_id)
    conn = db.get(FinancialConnection, account.connection_id) if account else None
    if (conn is None or conn.user_id != actor.id) and actor.role.lower() not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="You are not authorized to access this transaction's intelligence.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    findings = list_intel_findings(db, actor=actor, limit=200)
    tx_str = str(tx.id)
    matching = [f for f in findings if tx_str in f.transaction_refs_json]
    return {
        "transaction_id": tx_str,
        "amount_minor": tx.amount_minor,
        "direction": tx.direction,
        "matched_findings_count": len(matching),
        "matched_findings": [
            {
                "id": str(f.id),
                "pattern_code": f.pattern_code,
                "title": f.title,
                "intel_score": f.intel_score,
                "evidential_strength": f.evidential_strength,
            }
            for f in matching
        ],
    }
