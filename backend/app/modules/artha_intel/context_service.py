"""ARTHA INTEL Milestone 14/14.1 context service: keyed HMAC, AEAD, evidence-backed lifecycle, and integrations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import desc, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models.base import (
    Alert,
    AuditEvent,
    CaseEvidence,
    IntelContextRelationship,
    IntelIndicator,
    IntelIndicatorEvent,
    InvestigationCase,
    RiskAssessment,
    Transaction,
    User,
)
from app.modules.artha_guard.dependencies import enforce_ownership
from app.modules.artha_intel.crypto import (
    SENSITIVE_INDICATOR_TYPES,
    all_candidate_fingerprints,
    compute_keyed_fingerprint,
    encrypt_sensitive_indicator_value,
    get_intel_keyring,
)
from app.modules.artha_intel.provider import (
    SyntheticInfrastructureIntelProvider,
    mask_sensitive_indicator,
    validate_safe_indicator_value,
)
from app.modules.artha_intel.schemas import (
    IntelContextRelationshipCreateRequest,
    IntelIndicatorCreateRequest,
    IntelIndicatorLifecycleRequest,
)

_ALLOWED_LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"UNDER_REVIEW", "VERIFIED", "REJECTED", "EXPIRED"},
    "UNDER_REVIEW": {"VERIFIED", "REJECTED", "EXPIRED"},
    "VERIFIED": {"UNDER_REVIEW", "EXPIRED", "REJECTED"},
    "REJECTED": {"UNDER_REVIEW", "EXPIRED"},
    "EXPIRED": {"UNDER_REVIEW"},
}

_PROVIDER = SyntheticInfrastructureIntelProvider()


def _is_privileged(user: User) -> bool:
    return user.role.lower() in {"analyst", "admin"}


def _record_audit(
    db: Session,
    *,
    actor_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: str,
    metadata: dict[str, object] | None = None,
) -> None:
    db.add(
        AuditEvent(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata or {},
        )
    )


def create_indicator(
    db: Session,
    *,
    actor: User,
    payload: IntelIndicatorCreateRequest,
) -> IntelIndicator:
    safe_value = validate_safe_indicator_value(payload.indicator_type, payload.indicator_value)
    kr = get_intel_keyring()
    candidates = all_candidate_fingerprints(payload.indicator_type, safe_value, keyring=kr)

    existing = db.scalar(
        select(IntelIndicator).where(
            IntelIndicator.owner_user_id == actor.id,
            IntelIndicator.fingerprint.in_(candidates),
        )
    )
    if existing is not None:
        raise ArthaError(
            code="DUPLICATE_INDICATOR",
            message=(
                f"An intelligence indicator for {payload.indicator_type} "
                f"'{mask_sensitive_indicator(payload.indicator_type, safe_value)}' already exists."
            ),
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.linked_alert_id is not None:
        alert = db.get(Alert, payload.linked_alert_id)
        if alert is None:
            raise ArthaError(code="ALERT_NOT_FOUND", message="Alert not found.", status_code=404)
        enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))

    if payload.linked_case_id is not None:
        case = db.get(InvestigationCase, payload.linked_case_id)
        if case is None:
            raise ArthaError(code="CASE_NOT_FOUND", message="Case not found.", status_code=404)
        enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))

    if payload.linked_evidence_id is not None:
        ev = db.get(CaseEvidence, payload.linked_evidence_id)
        if ev is None:
            raise ArthaError(code="EVIDENCE_NOT_FOUND", message="Evidence item not found.", status_code=404)

    now = datetime.now(UTC)
    protected = mask_sensitive_indicator(payload.indicator_type, safe_value)
    fp = compute_keyed_fingerprint(payload.indicator_type, safe_value, keyring=kr)
    aad = f"{actor.id}:{payload.indicator_type}"
    stored_value = encrypt_sensitive_indicator_value(
        payload.indicator_type, safe_value, aad=aad, keyring=kr
    )

    prov = dict(payload.provenance_json)
    prov["origin_immutable"] = {
        "source_type": payload.source_type,
        "source_name": payload.source_name,
        "collected_at": now.isoformat(),
    }
    prov["crypto_meta"] = {
        "fingerprint_scheme": "hmac-sha256",
        "hmac_key_id": kr.active_hmac_kid,
        "value_encrypted_at_rest": payload.indicator_type in SENSITIVE_INDICATOR_TYPES,
        "aead_key_id": kr.active_aead_kid if payload.indicator_type in SENSITIVE_INDICATOR_TYPES else None,
    }

    ind = IntelIndicator(
        owner_user_id=actor.id,
        created_by=actor.id,
        indicator_type=payload.indicator_type,
        indicator_value=stored_value,
        protected_value=protected,
        fingerprint=fp,
        source_type=payload.source_type,
        source_name=payload.source_name,
        provenance_json=prov,
        epistemic_class=payload.epistemic_class,
        confidence_level=payload.confidence_level,
        verification_status="NEW",
        collected_at=now,
        first_observed_at=payload.first_observed_at or now,
        last_observed_at=payload.last_observed_at or now,
        expires_at=payload.expires_at,
        analyst_notes=payload.analyst_notes,
        linked_alert_id=payload.linked_alert_id,
        linked_case_id=payload.linked_case_id,
        linked_evidence_id=payload.linked_evidence_id,
    )
    db.add(ind)
    db.flush()

    db.add(
        IntelIndicatorEvent(
            indicator_id=ind.id,
            actor_id=actor.id,
            action="indicator_created",
            previous_status=None,
            new_status="NEW",
            notes=payload.analyst_notes,
        )
    )
    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.indicator_created",
        resource_type="intel_indicator",
        resource_id=str(ind.id),
        metadata={
            "indicator_type": ind.indicator_type,
            "source_type": ind.source_type,
            "epistemic_class": ind.epistemic_class,
            "encrypted_at_rest": ind.indicator_type in SENSITIVE_INDICATOR_TYPES,
        },
    )
    db.commit()
    db.refresh(ind)
    return ind


def list_indicators(
    db: Session,
    *,
    actor: User,
    q: str | None = None,
    indicator_type: str | None = None,
    verification_status: str | None = None,
    limit: int = 50,
) -> list[IntelIndicator]:
    stmt = select(IntelIndicator)
    if not _is_privileged(actor):
        stmt = stmt.where(IntelIndicator.owner_user_id == actor.id)
    if indicator_type:
        stmt = stmt.where(IntelIndicator.indicator_type == indicator_type)
    if verification_status:
        stmt = stmt.where(IntelIndicator.verification_status == verification_status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                IntelIndicator.protected_value.ilike(like),
                IntelIndicator.source_name.ilike(like),
                IntelIndicator.analyst_notes.ilike(like),
            )
        )
    return list(db.scalars(stmt.order_by(desc(IntelIndicator.updated_at)).limit(limit)).all())


def get_indicator_detail(
    db: Session, *, actor: User, indicator_id: uuid.UUID
) -> tuple[IntelIndicator, list[IntelIndicatorEvent]]:
    ind = db.get(IntelIndicator, indicator_id)
    if ind is None:
        raise ArthaError(code="INDICATOR_NOT_FOUND", message="Indicator not found.", status_code=404)
    enforce_ownership(ind.owner_user_id, actor, allow_roles=("analyst", "admin"))
    events = list(
        db.scalars(
            select(IntelIndicatorEvent)
            .where(IntelIndicatorEvent.indicator_id == ind.id)
            .order_by(IntelIndicatorEvent.created_at.asc())
        ).all()
    )
    return ind, events


def transition_indicator_lifecycle(
    db: Session,
    *,
    actor: User,
    indicator_id: uuid.UUID,
    payload: IntelIndicatorLifecycleRequest,
) -> IntelIndicator:
    if payload.new_status in {"VERIFIED", "REJECTED", "EXPIRED"} and not _is_privileged(actor):
        raise ArthaError(
            code="FORBIDDEN",
            message="Only authorized analysts or administrators may verify, reject, or expire indicators.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    ind = db.get(IntelIndicator, indicator_id)
    if ind is None:
        raise ArthaError(code="INDICATOR_NOT_FOUND", message="Indicator not found.", status_code=404)
    enforce_ownership(ind.owner_user_id, actor, allow_roles=("analyst", "admin"))

    prev = ind.verification_status
    if payload.expected_current_status is not None and prev != payload.expected_current_status:
        raise ArthaError(
            code="CONCURRENT_LIFECYCLE_CONFLICT",
            message=f"Expected status '{payload.expected_current_status}', found '{prev}'.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if payload.new_status == prev or payload.new_status not in _ALLOWED_LIFECYCLE_TRANSITIONS.get(prev, set()):
        raise ArthaError(
            code="INVALID_LIFECYCLE_TRANSITION",
            message=f"Cannot transition indicator from '{prev}' to '{payload.new_status}'.",
            status_code=status.HTTP_409_CONFLICT,
        )

    reason_text = (payload.reason or payload.notes or "").strip()
    if payload.new_status in {"VERIFIED", "REJECTED", "EXPIRED"} and len(reason_text) < 5:
        raise ArthaError(
            code="VERIFICATION_REASON_REQUIRED",
            message=f"A documented reason (at least 5 characters) is required for '{payload.new_status}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    # Validate supporting evidence items if provided
    validated_ev_ids: list[str] = []
    for ev_id in payload.supporting_evidence_ids:
        ev = db.get(CaseEvidence, ev_id)
        if ev is None:
            raise ArthaError(
                code="EVIDENCE_NOT_FOUND",
                message=f"Supporting evidence '{ev_id}' was not found.",
                status_code=404,
            )
        case = db.get(InvestigationCase, ev.case_id)
        if case is not None:
            enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))
        validated_ev_ids.append(str(ev_id))

    if payload.new_status == "VERIFIED":
        has_context_basis = bool(
            validated_ev_ids
            or ind.linked_evidence_id is not None
            or ind.linked_case_id is not None
            or ind.linked_alert_id is not None
            or payload.basis in {"evidence_backed_review", "analyst_corroboration"}
        )
        if not has_context_basis:
            raise ArthaError(
                code="VERIFICATION_BASIS_REQUIRED",
                message=(
                    "Verifying an indicator requires supporting evidence, a linked alert/case, "
                    "or an explicit corroboration basis."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    now = datetime.now(UTC)
    new_epistemic = "analyst_confirmed" if payload.new_status == "VERIFIED" else ind.epistemic_class
    new_notes = payload.notes or payload.reason or ind.analyst_notes

    prov = dict(ind.provenance_json or {})
    history = list(prov.get("verification_history") or [])
    history.append(
        {
            "reviewer_id": str(actor.id),
            "reviewer_email": actor.email,
            "reviewed_at": now.isoformat(),
            "previous_status": prev,
            "new_status": payload.new_status,
            "reason": reason_text,
            "basis": payload.basis or "analyst_review",
            "supporting_evidence_ids": validated_ev_ids,
        }
    )
    prov["verification_history"] = history
    prov["latest_verification"] = history[-1]

    # Atomic concurrency-safe conditional update
    res = db.execute(
        update(IntelIndicator)
        .where(
            IntelIndicator.id == ind.id,
            IntelIndicator.verification_status == prev,
        )
        .values(
            verification_status=payload.new_status,
            epistemic_class=new_epistemic,
            analyst_notes=new_notes,
            provenance_json=prov,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise ArthaError(
            code="CONCURRENT_LIFECYCLE_CONFLICT",
            message="Indicator was modified concurrently; refresh and retry.",
            status_code=status.HTTP_409_CONFLICT,
        )

    db.add(
        IntelIndicatorEvent(
            indicator_id=ind.id,
            actor_id=actor.id,
            action=f"lifecycle_{payload.new_status.lower()}",
            previous_status=prev,
            new_status=payload.new_status,
            notes=reason_text or None,
        )
    )
    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.indicator_lifecycle_changed",
        resource_type="intel_indicator",
        resource_id=str(ind.id),
        metadata={
            "previous_status": prev,
            "new_status": payload.new_status,
            "basis": payload.basis or "analyst_review",
            "supporting_evidence_count": len(validated_ev_ids),
        },
    )
    db.commit()
    db.expire_all()
    refreshed = db.get(IntelIndicator, ind.id)
    assert refreshed is not None
    return refreshed


def lookup_infrastructure_context(
    db: Session, *, actor: User, indicator_type: str, indicator_value: str
) -> dict[str, object]:
    result = _PROVIDER.lookup(indicator_type, indicator_value)
    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.provider_lookup",
        resource_type="intel_provider",
        resource_id=result.provider_name,
        metadata={"indicator_type": result.indicator_type, "indicator_value": result.indicator_value},
    )
    db.commit()
    return {
        "provider_name": result.provider_name,
        "indicator_type": result.indicator_type,
        "indicator_value": result.indicator_value,
        "source_type": result.source_type,
        "epistemic_class": result.epistemic_class,
        "confidence_level": result.confidence_level,
        "summary": result.summary,
        "attributes": result.attributes,
        "caveat": result.caveat,
    }


def create_context_relationship(
    db: Session, *, actor: User, payload: IntelContextRelationshipCreateRequest
) -> IntelContextRelationship:
    src = db.get(IntelIndicator, payload.source_indicator_id)
    tgt = db.get(IntelIndicator, payload.target_indicator_id)
    if src is None or tgt is None:
        raise ArthaError(code="INDICATOR_NOT_FOUND", message="Source or target indicator not found.", status_code=404)
    enforce_ownership(src.owner_user_id, actor, allow_roles=("analyst", "admin"))
    enforce_ownership(tgt.owner_user_id, actor, allow_roles=("analyst", "admin"))

    if src.verification_status in {"EXPIRED", "REJECTED"} or tgt.verification_status in {"EXPIRED", "REJECTED"}:
        raise ArthaError(
            code="STALE_OR_REJECTED_INDICATOR",
            message="Cannot establish contextual relationships using EXPIRED or REJECTED indicators.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.linked_case_id is not None:
        case = db.get(InvestigationCase, payload.linked_case_id)
        if case is None:
            raise ArthaError(code="CASE_NOT_FOUND", message="Case not found.", status_code=404)
        enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))

    if payload.linked_alert_id is not None:
        alert = db.get(Alert, payload.linked_alert_id)
        if alert is None:
            raise ArthaError(code="ALERT_NOT_FOUND", message="Alert not found.", status_code=404)
        enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))

    rel = IntelContextRelationship(
        owner_user_id=src.owner_user_id,
        source_indicator_id=src.id,
        target_indicator_id=tgt.id,
        relationship_type=payload.relationship_type,
        classification=payload.classification,
        source_name=payload.source_name,
        provenance_ref=payload.provenance_ref,
        verification_status="NEW",
        linked_transaction_id=payload.linked_transaction_id,
        linked_alert_id=payload.linked_alert_id,
        linked_case_id=payload.linked_case_id,
    )
    db.add(rel)
    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.context_relationship_created",
        resource_type="intel_context_relationship",
        resource_id=f"{src.id}->{tgt.id}",
        metadata={"relationship_type": payload.relationship_type, "classification": payload.classification},
    )
    db.commit()
    db.refresh(rel)
    return rel


def get_trace_context_relationships(
    db: Session, *, actor: User, limit: int = 50
) -> dict[str, object]:
    stmt = select(IntelContextRelationship)
    if not _is_privileged(actor):
        stmt = stmt.where(IntelContextRelationship.owner_user_id == actor.id)
    rels = list(db.scalars(stmt.order_by(desc(IntelContextRelationship.created_at)).limit(limit)).all())

    # Detect contradictory relationships between the same source/target pair
    pair_map: dict[tuple[uuid.UUID, uuid.UUID], list[IntelContextRelationship]] = {}
    for r in rels:
        pair_map.setdefault((r.source_indicator_id, r.target_indicator_id), []).append(r)

    items = []
    for r in rels:
        siblings = pair_map.get((r.source_indicator_id, r.target_indicator_id), [])
        contradictions = [
            str(s.id)
            for s in siblings
            if s.id != r.id and (s.classification != r.classification or s.relationship_type != r.relationship_type)
        ]
        items.append(
            {
                "id": str(r.id),
                "source_indicator_id": str(r.source_indicator_id),
                "target_indicator_id": str(r.target_indicator_id),
                "relationship_type": r.relationship_type,
                "classification": r.classification,
                "source_name": r.source_name,
                "provenance_ref": r.provenance_ref,
                "verification_status": r.verification_status,
                "contradiction_detected": bool(contradictions),
                "contradicts_relationship_ids": contradictions,
                "observed_at": r.observed_at.isoformat(),
            }
        )

    return {
        "relationship_category": "contextual_intelligence",
        "caveat": (
            "Contextual intelligence relationships are distinct from observed financial transactions; "
            "shared IP, domain, or hosting infrastructure does not prove common ownership or criminal activity."
        ),
        "items": items,
    }


def get_sentinel_assessment_context(
    db: Session, *, actor: User, assessment_id: uuid.UUID
) -> dict[str, object]:
    assessment = db.get(RiskAssessment, assessment_id)
    if assessment is None or assessment.user_id is None:
        raise ArthaError(code="ASSESSMENT_NOT_FOUND", message="Risk assessment not found.", status_code=404)
    enforce_ownership(assessment.user_id, actor, allow_roles=("analyst", "admin"))

    txn = db.get(Transaction, assessment.transaction_id)
    matched: list[IntelIndicator] = []
    if txn is not None and txn.counterparty:
        kr = get_intel_keyring()
        cp_fps = all_candidate_fingerprints("counterparty", txn.counterparty, keyring=kr)
        stmt = select(IntelIndicator).where(IntelIndicator.fingerprint.in_(cp_fps))
        if not _is_privileged(actor):
            stmt = stmt.where(IntelIndicator.owner_user_id == actor.id)
        matched = list(db.scalars(stmt).all())

    return {
        "assessment_id": str(assessment.id),
        "rule_output": {
            "score": str(assessment.score),
            "score_type": assessment.score_type,
            "risk_level": assessment.risk_level,
            "score_modified_by_intel": False,
        },
        "intelligence_context": [
            {
                "indicator_id": str(m.id),
                "indicator_type": m.indicator_type,
                "protected_value": m.protected_value,
                "epistemic_class": m.epistemic_class,
                "verification_status": m.verification_status,
                "source_name": m.source_name,
            }
            for m in matched
        ],
        "combined_explanation": (
            f"SENTINEL heuristic index {assessment.score}/100 ({assessment.risk_level}) is preserved unmodified; "
            f"{len(matched)} contextual intelligence indicator(s) matched for investigator review."
        ),
    }


def get_alert_intel_context(
    db: Session, *, actor: User, alert_id: uuid.UUID
) -> dict[str, object]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ArthaError(code="ALERT_NOT_FOUND", message="Alert not found.", status_code=404)
    enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))

    indicators = list(
        db.scalars(
            select(IntelIndicator).where(IntelIndicator.linked_alert_id == alert.id)
        ).all()
    )
    historical_alerts = list(
        db.scalars(
            select(Alert)
            .where(Alert.user_id == alert.user_id, Alert.id != alert.id)
            .order_by(desc(Alert.created_at))
            .limit(10)
        ).all()
    )
    return {
        "alert_id": str(alert.id),
        "alert_status": alert.status,
        "auto_escalation_performed": False,
        "linked_indicators": [
            {
                "id": str(i.id),
                "indicator_type": i.indicator_type,
                "protected_value": i.protected_value,
                "epistemic_class": i.epistemic_class,
                "verification_status": i.verification_status,
                "source_name": i.source_name,
            }
            for i in indicators
        ],
        "related_historical_alerts": [
            {"id": str(a.id), "title": a.title, "severity": a.severity, "status": a.status}
            for a in historical_alerts
        ],
    }


def acknowledge_alert_intel_context(
    db: Session, *, actor: User, alert_id: uuid.UUID, notes: str | None
) -> dict[str, object]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ArthaError(code="ALERT_NOT_FOUND", message="Alert not found.", status_code=404)
    enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))

    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.alert_context_acknowledged",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"notes": notes or "", "alert_status_preserved": alert.status},
    )
    db.commit()
    return {
        "alert_id": str(alert.id),
        "acknowledged_by": str(actor.id),
        "alert_status": alert.status,
    }


def link_indicator_to_case(
    db: Session,
    *,
    actor: User,
    indicator_id: uuid.UUID,
    case_id: uuid.UUID,
    notes: str | None = None,
) -> IntelIndicator:
    ind = db.get(IntelIndicator, indicator_id)
    if ind is None:
        raise ArthaError(code="INDICATOR_NOT_FOUND", message="Indicator not found.", status_code=404)
    enforce_ownership(ind.owner_user_id, actor, allow_roles=("analyst", "admin"))

    case = db.get(InvestigationCase, case_id)
    if case is None:
        raise ArthaError(code="CASE_NOT_FOUND", message="Case not found.", status_code=404)
    enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))

    ind.linked_case_id = case.id
    if notes:
        ind.analyst_notes = notes

    db.add(
        IntelIndicatorEvent(
            indicator_id=ind.id,
            actor_id=actor.id,
            action="linked_to_case",
            previous_status=ind.verification_status,
            new_status=ind.verification_status,
            notes=notes or f"Linked to case {case.case_number}",
        )
    )
    _record_audit(
        db,
        actor_id=actor.id,
        action="intel.indicator_linked_to_case",
        resource_type="investigation_case",
        resource_id=str(case.id),
        metadata={"indicator_id": str(ind.id)},
    )
    db.commit()
    db.refresh(ind)
    return ind


def list_case_indicators(
    db: Session, *, actor: User, case_id: uuid.UUID
) -> list[IntelIndicator]:
    case = db.get(InvestigationCase, case_id)
    if case is None:
        raise ArthaError(code="CASE_NOT_FOUND", message="Case not found.", status_code=404)
    enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))
    return list(
        db.scalars(
            select(IntelIndicator)
            .where(IntelIndicator.linked_case_id == case.id)
            .order_by(desc(IntelIndicator.updated_at))
        ).all()
    )
