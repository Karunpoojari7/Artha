"""Service layer for ARTHA ALERT: generation, correlation, lifecycle, assignment, escalation, notifications, and metrics."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import (
    Alert,
    AlertAssignment,
    AlertComment,
    AlertEscalation,
    AlertLifecycleEvent,
    AlertPolicy,
    AlertSourceReference,
    NotificationRecord,
    RiskAssessment,
    TraceRelationship,
    Transaction,
    User,
)
from app.modules.artha_alert.engine import (
    CORRELATION_VERSION,
    OPEN_ALERT_STATUSES,
    compute_operational_priority,
    is_valid_transition,
    max_severity,
    severity_from_sentinel,
)
from app.modules.artha_alert.notifications import dispatch_in_app_notification
from app.modules.artha_alert.schemas import (
    AlertAssignRequest,
    AlertCommentRequest,
    AlertEscalateRequest,
    AlertMetadataUpdateRequest,
    AlertPolicyUpdateRequest,
)
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


DEFAULT_CORRELATION_WINDOW_HOURS = 24


def _get_correlation_window_hours(db: Session) -> int:
    policy = db.scalar(select(AlertPolicy).where(AlertPolicy.policy_key == "POL-CORR-WINDOW"))
    if policy and isinstance(policy.config_json.get("window_hours"), int):
        return max(1, int(policy.config_json["window_hours"]))
    return DEFAULT_CORRELATION_WINDOW_HOURS


def _find_correlatable_open_alert(
    db: Session,
    *,
    user_id: uuid.UUID,
    account_id: uuid.UUID | None,
    transaction_ids: list[uuid.UUID],
) -> Alert | None:
    """Find an open alert within the correlation window sharing at least one transaction."""
    if not transaction_ids:
        return None
    window_cutoff = datetime.now(UTC) - timedelta(hours=_get_correlation_window_hours(db))
    stmt = (
        select(Alert)
        .join(AlertSourceReference, Alert.id == AlertSourceReference.alert_id)
        .where(
            Alert.user_id == user_id,
            Alert.status.in_(OPEN_ALERT_STATUSES),
            Alert.created_at >= window_cutoff,
            AlertSourceReference.transaction_id.in_(transaction_ids),
        )
        .order_by(Alert.created_at.desc())
    )
    if account_id is not None:
        stmt = stmt.where(Alert.account_id == account_id)
    return db.scalar(stmt)


def _apply_critical_auto_escalation(
    db: Session, *, alert: Alert, actor_id: uuid.UUID
) -> None:
    if alert.severity != "CRITICAL" or alert.status == "ESCALATED":
        return
    prev = alert.status
    alert.status = "ESCALATED"
    db.add(
        AlertEscalation(
            alert_id=alert.id,
            policy_id="POL-ESC-CRITICAL",
            escalated_by=actor_id,
            escalated_to_role="admin",
            reason="Automatic escalation triggered by CRITICAL alert severity policy.",
        )
    )
    db.add(
        AlertLifecycleEvent(
            alert_id=alert.id,
            from_status=prev,
            to_status="ESCALATED",
            actor_id=actor_id,
            reason="Automatic escalation under CRITICAL severity policy.",
            metadata_json={"policy_id": "POL-ESC-CRITICAL"},
        )
    )
    record_audit_event(
        db,
        actor_id=actor_id,
        action="alert.auto_escalated",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"policy_id": "POL-ESC-CRITICAL"},
    )


def ingest_sentinel_alert(
    db: Session, *, actor: User, assessment_id: uuid.UUID
) -> tuple[Alert, bool]:
    """Create or correlate an alert from an authorized ARTHA SENTINEL risk assessment."""
    assessment = db.get(RiskAssessment, assessment_id)
    if assessment is None or assessment.user_id is None:
        raise ArthaError(
            code="ASSESSMENT_NOT_FOUND",
            message="Risk assessment not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(assessment.user_id, actor, allow_roles=("analyst", "admin"))

    # Deduplicate by unique source reference
    existing_ref = db.scalar(
        select(AlertSourceReference).where(
            AlertSourceReference.source_module == "ARTHA_SENTINEL",
            AlertSourceReference.source_type == "risk_assessment",
            AlertSourceReference.source_ref_id == str(assessment.id),
        )
    )
    if existing_ref is not None:
        existing_alert = db.get(Alert, existing_ref.alert_id)
        assert existing_alert is not None
        return existing_alert, False

    txn = db.get(Transaction, assessment.transaction_id)
    if txn is None:
        raise ArthaError(
            code="TRANSACTION_NOT_FOUND",
            message="Referenced transaction not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    sev = severity_from_sentinel(assessment.score)
    exposure = txn.amount_minor
    corr_key = f"{assessment.user_id}:{assessment.account_id}:{txn.id}"

    try:
        alert = _find_correlatable_open_alert(
            db,
            user_id=assessment.user_id,
            account_id=assessment.account_id,
            transaction_ids=[txn.id],
        )
        created = False
        if alert is None:
            prio_score, prio_level = compute_operational_priority(
                sev, finding_count=max(1, len(assessment.reasons)), exposure_minor=exposure
            )
            alert = Alert(
                user_id=assessment.user_id,
                account_id=assessment.account_id,
                assessment_id=assessment.id,
                alert_type="sentinel_risk_alert",
                source_module="ARTHA_SENTINEL",
                correlation_key=corr_key,
                correlation_version=CORRELATION_VERSION,
                status="NEW",
                severity=sev,
                priority_score=prio_score,
                priority_level=prio_level,
                sentinel_score=assessment.score,
                title=f"{sev.title()} advisory alert from ARTHA SENTINEL",
                explanation=assessment.explanation,
                financial_exposure_minor=exposure,
                source_event_at=txn.occurred_at,
            )
            db.add(alert)
            db.flush()
            db.add(
                AlertLifecycleEvent(
                    alert_id=alert.id,
                    from_status=None,
                    to_status="NEW",
                    actor_id=actor.id,
                    reason="Alert created from ARTHA SENTINEL risk assessment.",
                    metadata_json={"assessment_id": str(assessment.id)},
                )
            )
            created = True
        else:
            alert.severity = max_severity(alert.severity, sev)
            alert.sentinel_score = (
                max(alert.sentinel_score, assessment.score)
                if alert.sentinel_score is not None
                else assessment.score
            )
            alert.financial_exposure_minor = max(alert.financial_exposure_minor, exposure)
            alert.updated_at = datetime.now(UTC)

        db.add(
            AlertSourceReference(
                alert_id=alert.id,
                source_module="ARTHA_SENTINEL",
                source_type="risk_assessment",
                source_ref_id=str(assessment.id),
                transaction_id=txn.id,
                assessment_id=assessment.id,
                rule_version=assessment.rule_version,
                model_version=assessment.model_version,
                engine_version=assessment.engine_version,
                details_json={"score": str(assessment.score), "risk_level": assessment.risk_level},
            )
        )
        db.flush()

        ref_count = len(
            db.scalars(
                select(AlertSourceReference.id).where(AlertSourceReference.alert_id == alert.id)
            ).all()
        )
        prio_score, prio_level = compute_operational_priority(
            alert.severity,
            finding_count=ref_count,
            exposure_minor=alert.financial_exposure_minor,
        )
        alert.priority_score = prio_score
        alert.priority_level = prio_level

        if not created:
            db.add(
                AlertLifecycleEvent(
                    alert_id=alert.id,
                    from_status=alert.status,
                    to_status=alert.status,
                    actor_id=actor.id,
                    reason="Correlated additional SENTINEL assessment evidence into existing alert.",
                    metadata_json={"assessment_id": str(assessment.id)},
                )
            )

        _apply_critical_auto_escalation(db, alert=alert, actor_id=actor.id)

        if created:
            dispatch_in_app_notification(
                db,
                recipient_id=alert.user_id,
                alert_id=alert.id,
                notification_type="alert_created",
                title=f"New {alert.severity} advisory alert",
                message=(
                    "ARTHA generated an advisory security alert for your review. "
                    "Please inspect the alert details in the app."
                ),
            )

        record_audit_event(
            db,
            actor_id=actor.id,
            action="alert.sentinel_ingested",
            resource_type="alert",
            resource_id=str(alert.id),
            metadata={"created": created, "severity": alert.severity},
        )
        db.commit()
        db.refresh(alert)
        return alert, created
    except IntegrityError:
        db.rollback()
        existing_ref = db.scalar(
            select(AlertSourceReference).where(
                AlertSourceReference.source_module == "ARTHA_SENTINEL",
                AlertSourceReference.source_type == "risk_assessment",
                AlertSourceReference.source_ref_id == str(assessment.id),
            )
        )
        if existing_ref is not None:
            existing_alert = db.get(Alert, existing_ref.alert_id)
            assert existing_alert is not None
            return existing_alert, False
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ArthaError(
            code="ALERT_INGEST_FAILED",
            message="Failed to create alert due to a database error.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def ingest_trace_alert(
    db: Session, *, actor: User, relationship_id: uuid.UUID
) -> tuple[Alert, bool]:
    """Create or correlate an alert from an authorized ARTHA TRACE relationship."""
    rel = db.get(TraceRelationship, relationship_id)
    if rel is None:
        raise ArthaError(
            code="RELATIONSHIP_NOT_FOUND",
            message="Trace relationship not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(rel.user_id, actor, allow_roles=("analyst", "admin"))

    existing_ref = db.scalar(
        select(AlertSourceReference).where(
            AlertSourceReference.source_module == "ARTHA_TRACE",
            AlertSourceReference.source_type == "trace_relationship",
            AlertSourceReference.source_ref_id == str(rel.id),
        )
    )
    if existing_ref is not None:
        existing_alert = db.get(Alert, existing_ref.alert_id)
        assert existing_alert is not None
        return existing_alert, False

    supporting_uuids = [uuid.UUID(tid) for tid in rel.supporting_transaction_ids]
    if not supporting_uuids:
        raise ArthaError(
            code="MISSING_EVIDENCE",
            message="Cannot create an alert without supporting transaction evidence.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    first_txn = db.get(Transaction, supporting_uuids[0])
    account_id = first_txn.account_id if first_txn else None
    sev = "HIGH" if rel.assessment_refs or rel.total_amount_minor >= 5_000_000 else "MEDIUM"
    corr_key = f"{rel.user_id}:{account_id}:{rel.relationship_type}"

    try:
        alert = _find_correlatable_open_alert(
            db,
            user_id=rel.user_id,
            account_id=account_id,
            transaction_ids=supporting_uuids,
        )
        created = False
        if alert is None:
            prio_score, prio_level = compute_operational_priority(
                sev, finding_count=1, exposure_minor=rel.total_amount_minor
            )
            alert = Alert(
                user_id=rel.user_id,
                account_id=account_id,
                alert_type="trace_network_lead",
                source_module="ARTHA_TRACE",
                correlation_key=corr_key,
                correlation_version=CORRELATION_VERSION,
                status="NEW",
                severity=sev,
                priority_score=prio_score,
                priority_level=prio_level,
                title=f"Relationship investigative lead ({rel.relationship_type})",
                explanation=(
                    f"ARTHA TRACE observed {rel.transaction_count} transaction(s) along "
                    f"relationship '{rel.relationship_type}'. This is an investigative lead only."
                ),
                financial_exposure_minor=rel.total_amount_minor,
                source_event_at=rel.last_observed_at,
            )
            db.add(alert)
            db.flush()
            db.add(
                AlertLifecycleEvent(
                    alert_id=alert.id,
                    from_status=None,
                    to_status="NEW",
                    actor_id=actor.id,
                    reason="Alert created from ARTHA TRACE relationship evidence.",
                    metadata_json={"relationship_id": str(rel.id)},
                )
            )
            created = True
        else:
            alert.severity = max_severity(alert.severity, sev)
            alert.financial_exposure_minor = max(
                alert.financial_exposure_minor, rel.total_amount_minor
            )
            alert.updated_at = datetime.now(UTC)

        db.add(
            AlertSourceReference(
                alert_id=alert.id,
                source_module="ARTHA_TRACE",
                source_type="trace_relationship",
                source_ref_id=str(rel.id),
                transaction_id=supporting_uuids[0],
                details_json={
                    "relationship_type": rel.relationship_type,
                    "transaction_count": rel.transaction_count,
                },
            )
        )
        db.flush()

        ref_count = len(
            db.scalars(
                select(AlertSourceReference.id).where(AlertSourceReference.alert_id == alert.id)
            ).all()
        )
        prio_score, prio_level = compute_operational_priority(
            alert.severity,
            finding_count=ref_count,
            exposure_minor=alert.financial_exposure_minor,
        )
        alert.priority_score = prio_score
        alert.priority_level = prio_level

        if not created:
            db.add(
                AlertLifecycleEvent(
                    alert_id=alert.id,
                    from_status=alert.status,
                    to_status=alert.status,
                    actor_id=actor.id,
                    reason="Correlated ARTHA TRACE relationship evidence into existing alert.",
                    metadata_json={"relationship_id": str(rel.id)},
                )
            )

        record_audit_event(
            db,
            actor_id=actor.id,
            action="alert.trace_ingested",
            resource_type="alert",
            resource_id=str(alert.id),
            metadata={"created": created, "severity": alert.severity},
        )
        db.commit()
        db.refresh(alert)
        return alert, created
    except IntegrityError:
        db.rollback()
        existing_ref = db.scalar(
            select(AlertSourceReference).where(
                AlertSourceReference.source_module == "ARTHA_TRACE",
                AlertSourceReference.source_type == "trace_relationship",
                AlertSourceReference.source_ref_id == str(rel.id),
            )
        )
        if existing_ref is not None:
            existing_alert = db.get(Alert, existing_ref.alert_id)
            assert existing_alert is not None
            return existing_alert, False
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ArthaError(
            code="ALERT_INGEST_FAILED",
            message="Failed to create alert from trace relationship.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def list_alerts_for_actor(
    db: Session,
    *,
    actor: User,
    status_filter: str | None = None,
    severity_filter: str | None = None,
    assigned_to_me: bool = False,
    unassigned_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Alert]:
    stmt = select(Alert)
    if actor.role not in {"analyst", "admin"}:
        stmt = stmt.where(Alert.user_id == actor.id)
    if status_filter:
        stmt = stmt.where(Alert.status == status_filter)
    if severity_filter:
        stmt = stmt.where(Alert.severity == severity_filter)
    if assigned_to_me:
        stmt = stmt.where(Alert.assigned_analyst_id == actor.id)
    if unassigned_only:
        stmt = stmt.where(Alert.assigned_analyst_id.is_(None))
    stmt = stmt.order_by(Alert.priority_score.desc(), Alert.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def get_alert_for_actor(db: Session, *, actor: User, alert_id: uuid.UUID) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise ArthaError(
            code="ALERT_NOT_FOUND",
            message="Alert not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(alert.user_id, actor, allow_roles=("analyst", "admin"))
    return alert


def get_alert_detail(
    db: Session, *, actor: User, alert_id: uuid.UUID
) -> dict[str, object]:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    refs = list(
        db.scalars(
            select(AlertSourceReference).where(AlertSourceReference.alert_id == alert.id)
        ).all()
    )
    history = list(
        db.scalars(
            select(AlertLifecycleEvent)
            .where(AlertLifecycleEvent.alert_id == alert.id)
            .order_by(AlertLifecycleEvent.created_at.asc())
        ).all()
    )
    assignments = list(
        db.scalars(
            select(AlertAssignment)
            .where(AlertAssignment.alert_id == alert.id)
            .order_by(AlertAssignment.created_at.asc())
        ).all()
    )
    escalations = list(
        db.scalars(
            select(AlertEscalation)
            .where(AlertEscalation.alert_id == alert.id)
            .order_by(AlertEscalation.created_at.asc())
        ).all()
    )
    return {
        "alert": alert,
        "source_references": refs,
        "lifecycle_history": history,
        "assignments": assignments,
        "escalations": escalations,
    }


def update_alert_metadata(
    db: Session, *, actor: User, alert_id: uuid.UUID, payload: AlertMetadataUpdateRequest
) -> Alert:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    if payload.title is not None:
        alert.title = payload.title.strip()
        alert.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        actor_id=actor.id,
        action="alert.metadata_updated",
        resource_type="alert",
        resource_id=str(alert.id),
    )
    db.commit()
    db.refresh(alert)
    return alert


def transition_alert_status(
    db: Session,
    *,
    actor: User,
    alert_id: uuid.UUID,
    to_status: str,
    reason: str,
) -> Alert:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    if not is_valid_transition(alert.status, to_status):
        raise ArthaError(
            code="INVALID_STATUS_TRANSITION",
            message=f"Transition from '{alert.status}' to '{to_status}' is not permitted.",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = datetime.now(UTC)
    prev_status = alert.status
    new_ack = now if (to_status == "ACKNOWLEDGED" and alert.acknowledged_at is None) else alert.acknowledged_at
    if to_status in {"RESOLVED", "DISMISSED"}:
        new_resolved = now
    elif to_status == "IN_REVIEW" and prev_status in {"RESOLVED", "DISMISSED"}:
        new_resolved = None
    else:
        new_resolved = alert.resolved_at

    # Atomic compare-and-swap prevents concurrent transitions from bypassing the state machine
    res = db.execute(
        update(Alert)
        .where(Alert.id == alert.id, Alert.status == prev_status)
        .values(
            status=to_status,
            updated_at=now,
            acknowledged_at=new_ack,
            resolved_at=new_resolved,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise ArthaError(
            code="CONCURRENT_STATUS_CONFLICT",
            message="Alert status was modified concurrently; please retry.",
            status_code=status.HTTP_409_CONFLICT,
        )

    db.add(
        AlertLifecycleEvent(
            alert_id=alert.id,
            from_status=prev_status,
            to_status=to_status,
            actor_id=actor.id,
            reason=reason.strip(),
            metadata_json={},
        )
    )
    dispatch_in_app_notification(
        db,
        recipient_id=alert.user_id,
        alert_id=alert.id,
        notification_type="alert_status_changed",
        title=f"Alert status updated to {to_status}",
        message=f"Alert status changed from {prev_status} to {to_status}.",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="alert.status_changed",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"from": prev_status, "to": to_status},
    )
    db.commit()
    db.refresh(alert)
    return alert


def assign_alert(
    db: Session, *, actor: User, alert_id: uuid.UUID, payload: AlertAssignRequest
) -> Alert:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    prev_assignee = alert.assigned_analyst_id
    if prev_assignee == payload.analyst_id:
        return alert

    if payload.analyst_id is not None:
        target_user = db.get(User, payload.analyst_id)
        if (
            target_user is None
            or target_user.status != "active"
            or target_user.role not in {"analyst", "admin"}
        ):
            raise ArthaError(
                code="INVALID_ASSIGNEE",
                message="Target user must be an active analyst or admin.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        action = "reassigned" if prev_assignee is not None else "assigned"
        alert.assigned_analyst_id = target_user.id
        notif_type = "alert_reassigned" if prev_assignee is not None else "alert_assigned"
        dispatch_in_app_notification(
            db,
            recipient_id=target_user.id,
            alert_id=alert.id,
            notification_type=notif_type,
            title=f"Alert {action} to you",
            message=f"A {alert.severity} alert ({alert.priority_level}) has been {action} to you.",
        )
    else:
        action = "unassigned"
        alert.assigned_analyst_id = None

    alert.updated_at = datetime.now(UTC)
    db.add(
        AlertAssignment(
            alert_id=alert.id,
            assigned_to=payload.analyst_id,
            assigned_by=actor.id,
            action=action,
            reason=payload.reason,
        )
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action=f"alert.{action}",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"assigned_to": str(payload.analyst_id) if payload.analyst_id else None},
    )
    db.commit()
    db.refresh(alert)
    return alert


def add_alert_comment(
    db: Session, *, actor: User, alert_id: uuid.UUID, payload: AlertCommentRequest
) -> AlertComment:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    if payload.is_internal and actor.role not in {"analyst", "admin"}:
        raise ArthaError(
            code="FORBIDDEN",
            message="Only analysts or admins can create internal investigation notes.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    comment = AlertComment(
        alert_id=alert.id,
        author_id=actor.id,
        is_internal=payload.is_internal,
        body=payload.body.strip(),
    )
    db.add(comment)
    if not payload.is_internal and actor.id != alert.user_id:
        dispatch_in_app_notification(
            db,
            recipient_id=alert.user_id,
            alert_id=alert.id,
            notification_type="new_comment",
            title="New comment on your alert",
            message="An analyst added a comment to your alert.",
        )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="alert.comment_added",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"is_internal": payload.is_internal},
    )
    db.commit()
    db.refresh(comment)
    return comment


def list_alert_comments(
    db: Session, *, actor: User, alert_id: uuid.UUID
) -> list[AlertComment]:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    stmt = select(AlertComment).where(AlertComment.alert_id == alert.id)
    if actor.role not in {"analyst", "admin"}:
        stmt = stmt.where(AlertComment.is_internal.is_(False))
    return list(db.scalars(stmt.order_by(AlertComment.created_at.asc())).all())


def escalate_alert(
    db: Session, *, actor: User, alert_id: uuid.UUID, payload: AlertEscalateRequest
) -> AlertEscalation:
    alert = get_alert_for_actor(db, actor=actor, alert_id=alert_id)
    if alert.status == "ESCALATED":
        raise ArthaError(
            code="ALREADY_ESCALATED",
            message="Alert is already in ESCALATED state.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not is_valid_transition(alert.status, "ESCALATED"):
        raise ArthaError(
            code="INVALID_STATUS_TRANSITION",
            message=f"Cannot escalate alert from status '{alert.status}'.",
            status_code=status.HTTP_409_CONFLICT,
        )
    now = datetime.now(UTC)
    prev = alert.status
    res = db.execute(
        update(Alert)
        .where(Alert.id == alert.id, Alert.status == prev)
        .values(status="ESCALATED", updated_at=now)
    )
    if res.rowcount != 1:
        db.rollback()
        raise ArthaError(
            code="CONCURRENT_STATUS_CONFLICT",
            message="Alert status was modified concurrently; please retry.",
            status_code=status.HTTP_409_CONFLICT,
        )

    esc = AlertEscalation(
        alert_id=alert.id,
        policy_id=payload.policy_id,
        escalated_by=actor.id,
        escalated_to_role=payload.escalated_to_role,
        reason=payload.reason.strip(),
    )
    db.add(esc)
    db.add(
        AlertLifecycleEvent(
            alert_id=alert.id,
            from_status=prev,
            to_status="ESCALATED",
            actor_id=actor.id,
            reason=payload.reason.strip(),
            metadata_json={"policy_id": payload.policy_id},
        )
    )
    dispatch_in_app_notification(
        db,
        recipient_id=alert.user_id,
        alert_id=alert.id,
        notification_type="alert_escalated",
        title="Alert escalated for priority review",
        message="Your alert has been escalated for specialist review.",
    )
    record_audit_event(
        db,
        actor_id=actor.id,
        action="alert.escalated",
        resource_type="alert",
        resource_id=str(alert.id),
        metadata={"policy_id": payload.policy_id, "to_role": payload.escalated_to_role},
    )
    db.commit()
    db.refresh(esc)
    return esc


def list_notifications_for_user(
    db: Session, *, user: User, unread_only: bool = False, limit: int = 50, offset: int = 0
) -> list[NotificationRecord]:
    stmt = select(NotificationRecord).where(NotificationRecord.recipient_id == user.id)
    if unread_only:
        stmt = stmt.where(NotificationRecord.is_read.is_(False))
    return list(
        db.scalars(
            stmt.order_by(NotificationRecord.created_at.desc()).limit(limit).offset(offset)
        ).all()
    )


def mark_notification_read(
    db: Session, *, user: User, notification_id: uuid.UUID
) -> NotificationRecord:
    notif = db.get(NotificationRecord, notification_id)
    if notif is None:
        raise ArthaError(
            code="NOTIFICATION_NOT_FOUND",
            message="Notification not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(notif.recipient_id, user)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(UTC)
        db.commit()
        db.refresh(notif)
    return notif


def bulk_mark_notifications_read(
    db: Session, *, user: User, notification_ids: list[uuid.UUID]
) -> int:
    now = datetime.now(UTC)
    records = list(
        db.scalars(
            select(NotificationRecord).where(
                NotificationRecord.id.in_(notification_ids),
                NotificationRecord.recipient_id == user.id,
                NotificationRecord.is_read.is_(False),
            )
        ).all()
    )
    for rec in records:
        rec.is_read = True
        rec.read_at = now
    db.commit()
    return len(records)


def get_dashboard_metrics(db: Session, *, actor: User) -> dict[str, object]:
    """Compute operational metrics using SQL aggregations scoped to actor permissions."""
    base_filter = True if actor.role in {"analyst", "admin"} else (Alert.user_id == actor.id)

    total = db.scalar(select(func.count(Alert.id)).where(base_filter)) or 0
    new_cnt = (
        db.scalar(select(func.count(Alert.id)).where(base_filter, Alert.status == "NEW")) or 0
    )
    crit_high = (
        db.scalar(
            select(func.count(Alert.id)).where(
                base_filter, Alert.severity.in_(["CRITICAL", "HIGH"])
            )
        )
        or 0
    )
    escalated_cnt = (
        db.scalar(select(func.count(Alert.id)).where(base_filter, Alert.status == "ESCALATED"))
        or 0
    )
    assigned_cnt = (
        db.scalar(
            select(func.count(Alert.id)).where(
                base_filter, Alert.assigned_analyst_id.is_not(None)
            )
        )
        or 0
    )
    unassigned_cnt = int(total) - int(assigned_cnt)

    status_rows = db.execute(
        select(Alert.status, func.count(Alert.id)).where(base_filter).group_by(Alert.status)
    ).all()
    by_status = {str(s): int(c) for s, c in status_rows}

    src_rows = db.execute(
        select(Alert.source_module, func.count(Alert.id))
        .where(base_filter)
        .group_by(Alert.source_module)
    ).all()
    by_source = {str(m): int(c) for m, c in src_rows}

    # Compute average acknowledgement & resolution durations from timestamps
    ack_pairs = db.execute(
        select(Alert.created_at, Alert.acknowledged_at).where(
            base_filter, Alert.acknowledged_at.is_not(None)
        )
    ).all()
    avg_ack = (
        sum((_as_utc(a) - _as_utc(c)).total_seconds() for c, a in ack_pairs) / len(ack_pairs)
        if ack_pairs
        else None
    )

    res_pairs = db.execute(
        select(Alert.created_at, Alert.resolved_at).where(
            base_filter, Alert.resolved_at.is_not(None)
        )
    ).all()
    avg_res = (
        sum((_as_utc(r) - _as_utc(c)).total_seconds() for c, r in res_pairs) / len(res_pairs)
        if res_pairs
        else None
    )

    return {
        "timezone": "UTC",
        "total_alerts": int(total),
        "new_alerts": int(new_cnt),
        "critical_and_high_alerts": int(crit_high),
        "escalated_alerts": int(escalated_cnt),
        "assigned_alerts": int(assigned_cnt),
        "unassigned_alerts": int(unassigned_cnt),
        "by_status": by_status,
        "by_source_module": by_source,
        "avg_acknowledgement_seconds": round(avg_ack, 2) if avg_ack is not None else None,
        "avg_resolution_seconds": round(avg_res, 2) if avg_res is not None else None,
    }


def get_alert_trends(
    db: Session, *, actor: User, days: int = 7
) -> list[dict[str, object]]:
    """Return daily alert counts over the trailing N days in UTC."""
    cutoff = datetime.now(UTC) - timedelta(days=days)
    base_filter = True if actor.role in {"analyst", "admin"} else (Alert.user_id == actor.id)
    timestamps = list(
        db.scalars(
            select(Alert.created_at).where(base_filter, Alert.created_at >= cutoff)
        ).all()
    )
    buckets: dict[str, int] = {}
    for ts in timestamps:
        day_key = _as_utc(ts).strftime("%Y-%m-%d")
        buckets[day_key] = buckets.get(day_key, 0) + 1
    return [{"date": day, "count": cnt} for day, cnt in sorted(buckets.items())]


def upsert_alert_policy(
    db: Session, *, actor: User, policy_key: str, payload: AlertPolicyUpdateRequest
) -> AlertPolicy:
    policy = db.scalar(select(AlertPolicy).where(AlertPolicy.policy_key == policy_key))
    if policy is None:
        policy = AlertPolicy(
            policy_key=policy_key,
            version="1.0",
            config_json=payload.config_json,
            updated_by=actor.id,
        )
        db.add(policy)
    else:
        policy.config_json = payload.config_json
        policy.updated_by = actor.id
        policy.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        actor_id=actor.id,
        action="alert.policy_updated",
        resource_type="alert_policy",
        resource_id=policy_key,
    )
    db.commit()
    db.refresh(policy)
    return policy
