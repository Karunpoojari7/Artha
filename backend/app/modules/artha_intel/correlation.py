"""Cross-module intelligence correlation engine for ARTHA INTEL."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import (
    Alert,
    AlertSourceReference,
    CaseAlertLink,
    RiskAssessment,
    TraceRelationship,
    Transaction,
)


@dataclass(frozen=True)
class CorrelatedSignal:
    source_module: str
    source_type: str
    source_id: str
    reason: str


def correlate_with_platform_modules(
    db: Session,
    *,
    owner_user_id: uuid.UUID,
    transaction_ids: list[str],
    tx_map: dict[str, Transaction],
) -> tuple[list[CorrelatedSignal], int]:
    """
    Correlate pattern transaction references with SENTINEL, TRACE, ALERT, and RESPONSE
    within the owner's authorization scope. Returns deduplicated signals and
    deduplicated financial exposure in integer paise.
    """
    unique_tx_ids = sorted(set(transaction_ids))
    dedup_exposure = sum(
        tx_map[tid].amount_minor for tid in unique_tx_ids if tid in tx_map
    )
    if not unique_tx_ids:
        return [], 0

    tx_uuids = [uuid.UUID(tid) for tid in unique_tx_ids]
    signals: dict[tuple[str, str], CorrelatedSignal] = {}

    # 1. SENTINEL risk assessments
    assessments = db.scalars(
        select(RiskAssessment).where(
            RiskAssessment.user_id == owner_user_id,
            RiskAssessment.transaction_id.in_(tx_uuids),
        )
    ).all()
    for a in assessments:
        key = ("SENTINEL", str(a.id))
        signals[key] = CorrelatedSignal(
            source_module="SENTINEL",
            source_type="RISK_ASSESSMENT",
            source_id=str(a.id),
            reason=f"Transaction {str(a.transaction_id)[:8]}... assessed as {a.risk_level} (score={a.score}).",
        )

    # 2. ALERT records via RiskAssessment or AlertSourceReference
    alert_ids: list[uuid.UUID] = []
    if assessments:
        assess_uuids = [a.id for a in assessments]
        alerts = db.scalars(
            select(Alert).where(
                Alert.user_id == owner_user_id,
                Alert.assessment_id.in_(assess_uuids),
            )
        ).all()
        alert_ids = [a.id for a in alerts]
        for a in alerts:
            key = ("ALERT", str(a.id))
            signals[key] = CorrelatedSignal(
                source_module="ALERT",
                source_type="ALERT_RECORD",
                source_id=str(a.id),
                reason=f"Linked alert '{a.title}' ({a.severity}/{a.status}).",
            )

    if assessments:
        assess_ids = [str(a.id) for a in assessments]
        refs = db.scalars(
            select(AlertSourceReference).where(
                AlertSourceReference.owner_user_id == owner_user_id,
                AlertSourceReference.source_id.in_(assess_ids),
            )
        ).all()
        for r in refs:
            alert_ids.append(r.alert_id)
            key = ("ALERT", str(r.alert_id))
            if key not in signals:
                signals[key] = CorrelatedSignal(
                    source_module="ALERT",
                    source_type="ALERT_SOURCE_REF",
                    source_id=str(r.alert_id),
                    reason=f"Alert references SENTINEL assessment {r.source_id[:8]}...",
                )

    # 3. RESPONSE investigation cases linked to those alerts
    if alert_ids:
        case_links = db.scalars(
            select(CaseAlertLink).where(CaseAlertLink.alert_id.in_(list(set(alert_ids))))
        ).all()
        for cl in case_links:
            key = ("RESPONSE", str(cl.case_id))
            signals[key] = CorrelatedSignal(
                source_module="RESPONSE",
                source_type="INVESTIGATION_CASE",
                source_id=str(cl.case_id),
                reason=f"Alert {str(cl.alert_id)[:8]}... linked to investigation case.",
            )

    # 4. TRACE relationships for owner
    rels = db.scalars(
        select(TraceRelationship)
        .where(TraceRelationship.user_id == owner_user_id)
        .limit(200)
    ).all()
    tx_set = set(unique_tx_ids)
    for rel in rels:
        supporting = set(rel.supporting_tx_ids or [])
        if supporting & tx_set:
            key = ("TRACE", str(rel.id))
            signals[key] = CorrelatedSignal(
                source_module="TRACE",
                source_type=rel.relationship_type,
                source_id=str(rel.id),
                reason=f"TRACE {rel.relationship_type} edge shares supporting transaction(s).",
            )

    return list(signals.values()), dedup_exposure
