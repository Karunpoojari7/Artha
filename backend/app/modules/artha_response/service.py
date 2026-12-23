"""Service layer for ARTHA RESPONSE: case management, evidence vault, chain of custody, timeline, and reporting."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.core.logging import correlation_id_ctx
from app.models import (
    Alert,
    BankAccount,
    CaseAlertLink,
    CaseAssignment,
    CaseEvidence,
    CaseFinding,
    CaseNote,
    CaseTask,
    CaseTimelineEvent,
    EvidenceCustodyEvent,
    FinancialConnection,
    ImportBatch,
    InvestigationCase,
    RiskAssessment,
    TraceRelationship,
    Transaction,
    User,
)
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership
from app.modules.artha_response.evidence_store import (
    delete_evidence_file,
    validate_and_store_evidence_file,
    verify_and_read_evidence_file,
)
from app.modules.artha_response.lifecycle import (
    OFFICIAL_INDIA_REPORTING_GUIDANCE,
    is_valid_case_transition,
)
from app.modules.artha_response.schemas import (
    CaseAssignRequest,
    CaseCreateRequest,
    CaseFindingRequest,
    CaseNoteRequest,
    CaseReferenceEvidenceRequest,
    CaseTaskRequest,
    CaseTransitionRequest,
    CustodyEventRequest,
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _add_timeline(
    db: Session,
    *,
    case_id: uuid.UUID,
    event_type: str,
    event_origin: str,
    actor_id: uuid.UUID,
    summary: str,
    source_ref: str | None = None,
    metadata: dict[str, object] | None = None,
) -> CaseTimelineEvent:
    ev = CaseTimelineEvent(
        case_id=case_id,
        event_type=event_type,
        event_origin=event_origin,
        actor_id=actor_id,
        summary=summary,
        source_ref=source_ref,
        metadata_json=metadata or {},
    )
    db.add(ev)
    return ev


def _add_custody(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    event_type: str,
    actor_id: uuid.UUID,
    reason: str,
    integrity_hash: str | None = None,
    previous_custodian_id: uuid.UUID | None = None,
    new_custodian_id: uuid.UUID | None = None,
) -> EvidenceCustodyEvent:
    ev = EvidenceCustodyEvent(
        evidence_id=evidence_id,
        event_type=event_type,
        actor_id=actor_id,
        previous_custodian_id=previous_custodian_id,
        new_custodian_id=new_custodian_id,
        reason=reason,
        integrity_hash=integrity_hash,
        correlation_id=correlation_id_ctx.get() or None,
    )
    db.add(ev)
    return ev


def create_case(
    db: Session, *, actor: User, payload: CaseCreateRequest
) -> InvestigationCase:
    """Create an investigation case, optionally linking authorized alerts."""
    owner_id = actor.id
    linked_alerts: list[Alert] = []
    for aid in payload.alert_ids:
        alert = db.get(Alert, aid)
        if alert is None:
            raise ArthaError(
                code="ALERT_NOT_FOUND",
                message="Referenced alert was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))
        linked_alerts.append(alert)

    if linked_alerts:
        owner_ids = {a.user_id for a in linked_alerts}
        if len(owner_ids) > 1:
            raise ArthaError(
                code="CROSS_USER_ALERT_LINK_FORBIDDEN",
                message="Cannot combine alerts from different users into a single case.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        owner_id = linked_alerts[0].user_id

    case_num = f"CASE-{datetime.now(UTC).year}-{uuid.uuid4().hex[:8].upper()}"
    case = InvestigationCase(
        case_number=case_num,
        owner_user_id=owner_id,
        created_by=actor.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        scope_json=payload.scope_json,
        status="OPEN",
        severity=payload.severity,
        priority_level=payload.priority_level,
        bank_complaint_ref=payload.bank_complaint_ref,
    )
    db.add(case)
    db.flush()

    _add_timeline(
        db,
        case_id=case.id,
        event_type="case.created",
        event_origin="system",
        actor_id=actor.id,
        summary=f"Investigation case {case.case_number} created.",
    )

    for alert in linked_alerts:
        db.add(CaseAlertLink(case_id=case.id, alert_id=alert.id, linked_by=actor.id))
        _add_timeline(
            db,
            case_id=case.id,
            event_type="alert.linked",
            event_origin="system",
            actor_id=actor.id,
            summary="Linked alert to investigation case.",
            source_ref=f"alert:{alert.id}",
        )

    record_audit_event(
        db,
        actor_id=actor.id,
        action="response.case_created",
        resource_type="investigation_case",
        resource_id=str(case.id),
        metadata={"case_number": case.case_number, "linked_alerts": len(linked_alerts)},
    )
    db.commit()
    db.refresh(case)
    return case


def list_cases_for_actor(
    db: Session, *, actor: User, status_filter: str | None = None, limit: int = 50, offset: int = 0
) -> list[InvestigationCase]:
    stmt = select(InvestigationCase)
    if actor.role not in {"analyst", "admin"}:
        stmt = stmt.where(InvestigationCase.owner_user_id == actor.id)
    if status_filter:
        stmt = stmt.where(InvestigationCase.status == status_filter)
    stmt = stmt.order_by(InvestigationCase.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def get_case_for_actor(
    db: Session, *, actor: User, case_id: uuid.UUID
) -> InvestigationCase:
    case = db.get(InvestigationCase, case_id)
    if case is None:
        raise ArthaError(
            code="CASE_NOT_FOUND",
            message="Investigation case not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(case.owner_user_id, actor, allow_roles=("analyst", "admin"))
    return case


def link_alert_to_case(
    db: Session, *, actor: User, case_id: uuid.UUID, alert_id: uuid.UUID
) -> CaseAlertLink:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ArthaError(
            code="ALERT_NOT_FOUND",
            message="Alert not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))
    if alert.user_id != case.owner_user_id:
        raise ArthaError(
            code="CROSS_USER_ALERT_LINK_FORBIDDEN",
            message="Alert does not belong to the case owner.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    existing = db.scalar(
        select(CaseAlertLink).where(
            CaseAlertLink.case_id == case.id, CaseAlertLink.alert_id == alert.id
        )
    )
    if existing is not None:
        raise ArthaError(
            code="ALERT_ALREADY_LINKED",
            message="Alert is already linked to this case.",
            status_code=status.HTTP_409_CONFLICT,
        )

    link = CaseAlertLink(case_id=case.id, alert_id=alert.id, linked_by=actor.id)
    db.add(link)
    _add_timeline(
        db,
        case_id=case.id,
        event_type="alert.linked",
        event_origin="system",
        actor_id=actor.id,
        summary="Alert linked to case.",
        source_ref=f"alert:{alert.id}",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="response.alert_linked",
        resource_type="investigation_case",
        resource_id=str(case.id),
        metadata={"alert_id": str(alert.id)},
    )
    db.commit()
    db.refresh(link)
    return link


def _require_investigator_role(actor: User) -> None:
    if actor.role not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="Investigator (analyst or admin) privileges are required.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def assign_case(
    db: Session, *, actor: User, case_id: uuid.UUID, payload: CaseAssignRequest
) -> InvestigationCase:
    _require_investigator_role(actor)
    case = get_case_for_actor(db, actor=actor, case_id=case_id)

    def _validate_staff(uid: uuid.UUID | None) -> uuid.UUID | None:
        if uid is None:
            return None
        target = db.get(User, uid)
        if target is None or target.status != "active" or target.role not in {"analyst", "admin"}:
            raise ArthaError(
                code="INVALID_ASSIGNEE",
                message="Target user must be an active analyst or admin.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return target.id

    inv_id = _validate_staff(payload.investigator_id)
    sup_id = _validate_staff(payload.supervisor_id)
    prev_inv = case.assigned_investigator_id

    if payload.investigator_id is not None:
        action = "reassigned" if prev_inv is not None else "assigned"
    elif payload.supervisor_id is not None:
        action = "supervisor_assigned"
    else:
        action = "unassigned"

    now = datetime.now(UTC)
    new_status = "ASSIGNED" if (case.status == "OPEN" and inv_id is not None) else case.status
    case.assigned_investigator_id = inv_id
    if sup_id is not None:
        case.supervisor_id = sup_id
    case.status = new_status
    case.updated_at = now

    db.add(
        CaseAssignment(
            case_id=case.id,
            assigned_to=inv_id,
            supervisor_id=sup_id,
            assigned_by=actor.id,
            action=action,
            reason=payload.reason,
        )
    )
    _add_timeline(
        db,
        case_id=case.id,
        event_type=f"case.{action}",
        event_origin="system",
        actor_id=actor.id,
        summary=f"Case assignment updated ({action}).",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action=f"response.case_{action}",
        resource_type="investigation_case",
        resource_id=str(case.id),
    )
    db.commit()
    db.refresh(case)
    return case


def transition_case_status(
    db: Session, *, actor: User, case_id: uuid.UUID, payload: CaseTransitionRequest
) -> InvestigationCase:
    _require_investigator_role(actor)
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    if not is_valid_case_transition(case.status, payload.to_status):
        raise ArthaError(
            code="INVALID_CASE_TRANSITION",
            message=f"Transition from '{case.status}' to '{payload.to_status}' is not permitted.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.to_status == "CLOSED" and (
        not payload.conclusion_category or not payload.conclusion_summary
    ):
        raise ArthaError(
            code="CONCLUSION_REQUIRED",
            message="Closing a case requires both conclusion_category and conclusion_summary.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    now = datetime.now(UTC)
    prev_status = case.status
    closed_at = now if payload.to_status == "CLOSED" else (None if payload.to_status == "REOPENED" else case.closed_at)
    conc_cat = payload.conclusion_category or case.conclusion_category
    conc_sum = payload.conclusion_summary or case.conclusion_summary

    res = db.execute(
        update(InvestigationCase)
        .where(InvestigationCase.id == case.id, InvestigationCase.status == prev_status)
        .values(
            status=payload.to_status,
            updated_at=now,
            closed_at=closed_at,
            conclusion_category=conc_cat,
            conclusion_summary=conc_sum,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise ArthaError(
            code="CONCURRENT_CASE_CONFLICT",
            message="Case status was modified concurrently; please retry.",
            status_code=status.HTTP_409_CONFLICT,
        )

    _add_timeline(
        db,
        case_id=case.id,
        event_type="case.status_changed",
        event_origin="system",
        actor_id=actor.id,
        summary=f"Case status changed from {prev_status} to {payload.to_status}: {payload.reason}",
        metadata={"from": prev_status, "to": payload.to_status},
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="response.case_status_changed",
        resource_type="investigation_case",
        resource_id=str(case.id),
        metadata={"from": prev_status, "to": payload.to_status},
    )
    db.commit()
    db.expire_all()
    refreshed = db.get(InvestigationCase, case.id)
    assert refreshed is not None
    return refreshed


def upload_case_evidence_file(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    category: str,
    title: str,
    description: str,
    access_classification: str,
    filename: str | None,
    content_type: str | None,
    content: bytes,
    storage_root: Path | None = None,
) -> CaseEvidence:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    try:
        orig_name, stored_name, mime, size_bytes, sha256_hex = validate_and_store_evidence_file(
            case_id=case.id,
            original_filename=filename,
            content_type=content_type,
            content=content,
            storage_root=storage_root,
        )
    except ValueError as exc:
        raise ArthaError(
            code="INVALID_EVIDENCE_FILE",
            message=str(exc),
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    try:
        ev = CaseEvidence(
            case_id=case.id,
            category=category,
            title=title.strip(),
            description=description.strip(),
            source_module="ARTHA_RESPONSE",
            collected_by=actor.id,
            original_filename=orig_name,
            stored_filename=stored_name,
            mime_type=mime,
            file_size_bytes=size_bytes,
            sha256_hash=sha256_hex,
            preservation_metadata={"hash_algorithm": "SHA-256"},
            status="collected",
            access_classification=access_classification,
        )
        db.add(ev)
        db.flush()

        _add_custody(
            db,
            evidence_id=ev.id,
            event_type="collected",
            actor_id=actor.id,
            new_custodian_id=actor.id,
            reason="Evidence file collected and SHA-256 digest recorded.",
            integrity_hash=sha256_hex,
        )
        _add_custody(
            db,
            evidence_id=ev.id,
            event_type="registered",
            actor_id=actor.id,
            new_custodian_id=actor.id,
            reason="Evidence registered in case vault.",
            integrity_hash=sha256_hex,
        )
        _add_timeline(
            db,
            case_id=case.id,
            event_type="evidence.collected",
            event_origin="system",
            actor_id=actor.id,
            summary=f"Uploaded evidence '{ev.title}' ({ev.category}).",
            source_ref=f"evidence:{ev.id}",
        )
        record_audit_event(
            db,
            actor_id=actor.id,
            action="response.evidence_uploaded",
            resource_type="case_evidence",
            resource_id=str(ev.id),
            metadata={"case_id": str(case.id), "sha256": sha256_hex},
        )
        db.commit()
        db.refresh(ev)
        return ev
    except SQLAlchemyError as exc:
        db.rollback()
        delete_evidence_file(
            case_id=case.id, stored_filename=stored_name, storage_root=storage_root
        )
        raise ArthaError(
            code="EVIDENCE_PERSIST_FAILED",
            message="Failed to register evidence in database; uploaded file cleaned up.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def add_referenced_evidence(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    payload: CaseReferenceEvidenceRequest,
) -> CaseEvidence:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    ref_owner: uuid.UUID | None = None

    if payload.source_module == "ARTHA_CONNECT":
        if payload.category == "csv_import":
            batch = db.get(ImportBatch, payload.source_ref_id)
            if batch is not None:
                ref_owner = batch.user_id
        else:
            row = db.execute(
                select(FinancialConnection.user_id)
                .join(BankAccount, FinancialConnection.id == BankAccount.connection_id)
                .join(Transaction, BankAccount.id == Transaction.account_id)
                .where(Transaction.id == payload.source_ref_id)
            ).first()
            if row is not None:
                ref_owner = row[0]
    elif payload.source_module == "ARTHA_SENTINEL":
        ass = db.get(RiskAssessment, payload.source_ref_id)
        if ass is not None:
            ref_owner = ass.user_id
    elif payload.source_module == "ARTHA_TRACE":
        rel = db.get(TraceRelationship, payload.source_ref_id)
        if rel is not None:
            ref_owner = rel.user_id
    elif payload.source_module == "ARTHA_ALERT":
        al = db.get(Alert, payload.source_ref_id)
        if al is not None:
            ref_owner = al.user_id

    if ref_owner is None:
        raise ArthaError(
            code="EVIDENCE_SOURCE_NOT_FOUND",
            message="Referenced source record was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if ref_owner != case.owner_user_id:
        raise ArthaError(
            code="CROSS_USER_EVIDENCE_FORBIDDEN",
            message="Referenced source record does not belong to the case owner.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    ev = CaseEvidence(
        case_id=case.id,
        category=payload.category,
        title=payload.title.strip(),
        description=payload.description.strip(),
        source_module=payload.source_module,
        source_ref_id=str(payload.source_ref_id),
        collected_by=actor.id,
        status="collected",
        access_classification=payload.access_classification,
    )
    db.add(ev)
    db.flush()
    _add_custody(
        db,
        evidence_id=ev.id,
        event_type="registered",
        actor_id=actor.id,
        new_custodian_id=actor.id,
        reason=f"Referenced {payload.source_module} evidence registered.",
    )
    _add_timeline(
        db,
        case_id=case.id,
        event_type="evidence.referenced",
        event_origin="system",
        actor_id=actor.id,
        summary=f"Referenced {payload.source_module} evidence '{ev.title}'.",
        source_ref=f"{payload.source_module}:{payload.source_ref_id}",
    )
    db.commit()
    db.refresh(ev)
    return ev


def download_and_verify_evidence(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    storage_root: Path | None = None,
) -> tuple[CaseEvidence, bytes]:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    ev = db.get(CaseEvidence, evidence_id)
    if ev is None or ev.case_id != case.id:
        raise ArthaError(
            code="EVIDENCE_NOT_FOUND",
            message="Case evidence not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if ev.access_classification == "internal" and actor.role not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="Internal evidence cannot be downloaded by non-investigator accounts.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not ev.stored_filename or not ev.sha256_hash:
        raise ArthaError(
            code="NO_FILE_CONTENT",
            message="This evidence item is a metadata reference with no downloadable file.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    ok, data, actual_sha = verify_and_read_evidence_file(
        case_id=case.id,
        stored_filename=ev.stored_filename,
        expected_sha256=ev.sha256_hash,
        storage_root=storage_root,
    )
    if not ok or data is None:
        ev.status = "corrupted"
        _add_custody(
            db,
            evidence_id=ev.id,
            event_type="integrity_failed",
            actor_id=actor.id,
            reason="SHA-256 verification failed during evidence retrieval.",
            integrity_hash=actual_sha,
        )
        db.commit()
        raise ArthaError(
            code="EVIDENCE_INTEGRITY_FAILED",
            message="Evidence file integrity verification failed; file may be corrupted or missing.",
            status_code=status.HTTP_409_CONFLICT,
        )

    ev.status = "verified"
    _add_custody(
        db,
        evidence_id=ev.id,
        event_type="integrity_verified",
        actor_id=actor.id,
        reason="SHA-256 digest verified on retrieval.",
        integrity_hash=actual_sha,
    )
    _add_custody(
        db,
        evidence_id=ev.id,
        event_type="accessed",
        actor_id=actor.id,
        reason="Authorized evidence download.",
        integrity_hash=actual_sha,
    )
    db.commit()
    return ev, data


def record_custody_event(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    payload: CustodyEventRequest,
) -> EvidenceCustodyEvent:
    _require_investigator_role(actor)
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    ev = db.get(CaseEvidence, evidence_id)
    if ev is None or ev.case_id != case.id:
        raise ArthaError(
            code="EVIDENCE_NOT_FOUND",
            message="Case evidence not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    prev_custodian: uuid.UUID | None = None
    if payload.event_type == "transferred":
        if payload.new_custodian_id is None:
            raise ArthaError(
                code="CUSTODIAN_REQUIRED",
                message="Custody transfer requires a valid new_custodian_id.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        target_custodian = db.get(User, payload.new_custodian_id)
        if (
            target_custodian is None
            or target_custodian.status != "active"
            or target_custodian.role not in {"analyst", "admin"}
        ):
            raise ArthaError(
                code="INVALID_CUSTODIAN",
                message="Target custodian must be an active analyst or admin.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        last_custody = db.scalar(
            select(EvidenceCustodyEvent)
            .where(
                EvidenceCustodyEvent.evidence_id == ev.id,
                EvidenceCustodyEvent.new_custodian_id.is_not(None),
            )
            .order_by(EvidenceCustodyEvent.created_at.desc())
        )
        prev_custodian = last_custody.new_custodian_id if last_custody else ev.collected_by

    if payload.event_type == "legal_hold":
        ev.status = "legal_hold"
    elif payload.event_type == "released":
        ev.status = "released"

    custody = _add_custody(
        db,
        evidence_id=ev.id,
        event_type=payload.event_type,
        actor_id=actor.id,
        previous_custodian_id=prev_custodian,
        new_custodian_id=payload.new_custodian_id,
        reason=payload.reason.strip(),
        integrity_hash=ev.sha256_hash,
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action=f"response.custody_{payload.event_type}",
        resource_type="case_evidence",
        resource_id=str(ev.id),
    )
    db.commit()
    db.refresh(custody)
    return custody


def list_custody_events(
    db: Session, *, actor: User, case_id: uuid.UUID, evidence_id: uuid.UUID
) -> list[EvidenceCustodyEvent]:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    ev = db.get(CaseEvidence, evidence_id)
    if ev is None or ev.case_id != case.id:
        raise ArthaError(
            code="EVIDENCE_NOT_FOUND",
            message="Case evidence not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return list(
        db.scalars(
            select(EvidenceCustodyEvent)
            .where(EvidenceCustodyEvent.evidence_id == ev.id)
            .order_by(EvidenceCustodyEvent.created_at.asc())
        ).all()
    )


def list_case_timeline(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[CaseTimelineEvent]:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    stmt = select(CaseTimelineEvent).where(CaseTimelineEvent.case_id == case.id)
    if from_ts:
        stmt = stmt.where(CaseTimelineEvent.created_at >= _as_utc(from_ts))
    if to_ts:
        stmt = stmt.where(CaseTimelineEvent.created_at <= _as_utc(to_ts))
    return list(
        db.scalars(
            stmt.order_by(CaseTimelineEvent.created_at.asc()).limit(limit).offset(offset)
        ).all()
    )


def add_case_note(
    db: Session, *, actor: User, case_id: uuid.UUID, payload: CaseNoteRequest
) -> CaseNote:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    if payload.is_internal and actor.role not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="Only investigators/analysts can author internal case notes.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if payload.evidence_id is not None:
        ev = db.get(CaseEvidence, payload.evidence_id)
        if ev is None or ev.case_id != case.id:
            raise ArthaError(
                code="EVIDENCE_NOT_FOUND",
                message="Annotated evidence does not belong to this case.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    note = CaseNote(
        case_id=case.id,
        author_id=actor.id,
        note_type=payload.note_type,
        is_internal=payload.is_internal,
        evidence_id=payload.evidence_id,
        body=payload.body.strip(),
    )
    db.add(note)
    _add_timeline(
        db,
        case_id=case.id,
        event_type=f"note.{payload.note_type}",
        event_origin="investigator",
        actor_id=actor.id,
        summary=f"Investigator note added ({payload.note_type}).",
    )
    db.commit()
    db.refresh(note)
    return note


def list_case_notes(
    db: Session, *, actor: User, case_id: uuid.UUID
) -> list[CaseNote]:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    stmt = select(CaseNote).where(CaseNote.case_id == case.id)
    if actor.role not in {"analyst", "admin"}:
        stmt = stmt.where(CaseNote.is_internal.is_(False))
    return list(db.scalars(stmt.order_by(CaseNote.created_at.asc())).all())


def add_case_task(
    db: Session, *, actor: User, case_id: uuid.UUID, payload: CaseTaskRequest
) -> CaseTask:
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    task = CaseTask(
        case_id=case.id,
        title=payload.title.strip(),
        assigned_to=payload.assigned_to,
        created_by=actor.id,
        status="open",
        due_at=payload.due_at,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def add_case_finding(
    db: Session, *, actor: User, case_id: uuid.UUID, payload: CaseFindingRequest
) -> CaseFinding:
    _require_investigator_role(actor)
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    case_ev_ids = set(
        db.scalars(select(CaseEvidence.id).where(CaseEvidence.case_id == case.id)).all()
    )
    for eid in payload.supporting_evidence_ids:
        if eid not in case_ev_ids:
            raise ArthaError(
                code="INVALID_EVIDENCE_REFERENCE",
                message="Every finding must reference valid evidence belonging to this case.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    finding = CaseFinding(
        case_id=case.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        evidential_strength=payload.evidential_strength,
        supporting_evidence_ids=[str(e) for e in payload.supporting_evidence_ids],
        transaction_refs=[str(t) for t in payload.transaction_refs],
        investigator_id=actor.id,
        review_status="draft",
    )
    db.add(finding)
    _add_timeline(
        db,
        case_id=case.id,
        event_type="finding.recorded",
        event_origin="investigator",
        actor_id=actor.id,
        summary=f"Investigation finding recorded: '{finding.title}' ({finding.evidential_strength}).",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="response.finding_recorded",
        resource_type="case_finding",
        resource_id=str(case.id),
    )
    db.commit()
    db.refresh(finding)
    return finding


def generate_case_report(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    storage_root: Path | None = None,
) -> dict[str, object]:
    """Generate a reviewable investigation report verifying evidence hashes and custody chain."""
    case = get_case_for_actor(db, actor=actor, case_id=case_id)
    evidence_items = list(
        db.scalars(select(CaseEvidence).where(CaseEvidence.case_id == case.id)).all()
    )
    findings = list(
        db.scalars(select(CaseFinding).where(CaseFinding.case_id == case.id)).all()
    )
    timeline = list(
        db.scalars(
            select(CaseTimelineEvent)
            .where(CaseTimelineEvent.case_id == case.id)
            .order_by(CaseTimelineEvent.created_at.asc())
        ).all()
    )

    custody_issues: list[str] = []
    evidence_summary: list[dict[str, object]] = []
    for ev in evidence_items:
        custody_events = list(
            db.scalars(
                select(EvidenceCustodyEvent)
                .where(EvidenceCustodyEvent.evidence_id == ev.id)
                .order_by(EvidenceCustodyEvent.created_at.asc())
            ).all()
        )
        integrity_status = "reference_only"
        if ev.stored_filename and ev.sha256_hash:
            ok, _, _ = verify_and_read_evidence_file(
                case_id=case.id,
                stored_filename=ev.stored_filename,
                expected_sha256=ev.sha256_hash,
                storage_root=storage_root,
            )
            integrity_status = "verified" if ok else "corrupted_or_missing"
            if not ok:
                custody_issues.append(f"Evidence {ev.id} failed SHA-256 verification.")

        if not custody_events:
            custody_issues.append(f"Evidence {ev.id} has an incomplete custody chain.")

        evidence_summary.append(
            {
                "evidence_id": str(ev.id),
                "category": ev.category,
                "title": ev.title,
                "source_module": ev.source_module,
                "source_ref_id": ev.source_ref_id,
                "sha256_hash": ev.sha256_hash,
                "integrity_status": integrity_status,
                "custody_event_count": len(custody_events),
            }
        )

    record_audit_event(
        db,
        actor_id=actor.id,
        action="response.report_generated",
        resource_type="investigation_case",
        resource_id=str(case.id),
    )
    db.commit()

    return {
        "case_id": str(case.id),
        "case_number": case.case_number,
        "title": case.title,
        "status": case.status,
        "severity": case.severity,
        "conclusion_category": case.conclusion_category,
        "conclusion_summary": case.conclusion_summary,
        "bank_complaint_ref": case.bank_complaint_ref,
        "custody_chain_complete": len(custody_issues) == 0,
        "custody_issues": custody_issues,
        "evidence_summary": evidence_summary,
        "findings": [
            {
                "finding_id": str(f.id),
                "title": f.title,
                "category": f.category,
                "evidential_strength": f.evidential_strength,
                "supporting_evidence_ids": f.supporting_evidence_ids,
            }
            for f in findings
        ],
        "timeline_event_count": len(timeline),
        "official_reporting_guidance": OFFICIAL_INDIA_REPORTING_GUIDANCE,
        "disclaimer": (
            "This investigation report summarizes recorded evidence and observations. "
            "It does not constitute a legal determination of guilt or a bank-confirmed finding."
        ),
    }
