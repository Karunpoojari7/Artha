"""FastAPI routers for ARTHA ALERT (/v1/alerts/* and /v1/notifications/*)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.modules.artha_alert.schemas import (
    AlertAssignmentResponse,
    AlertAssignRequest,
    AlertCommentRequest,
    AlertCommentResponse,
    AlertDashboardMetricsResponse,
    AlertDetailResponse,
    AlertEscalateRequest,
    AlertEscalationResponse,
    AlertLifecycleEventResponse,
    AlertMetadataUpdateRequest,
    AlertPolicyResponse,
    AlertPolicyUpdateRequest,
    AlertResolveOrDismissRequest,
    AlertResponse,
    AlertSourceRefResponse,
    AlertTransitionRequest,
    BulkNotificationReadRequest,
    IngestSentinelAlertRequest,
    IngestTraceAlertRequest,
    NotificationResponse,
)
from app.modules.artha_alert.service import (
    add_alert_comment,
    assign_alert,
    bulk_mark_notifications_read,
    escalate_alert,
    get_alert_detail,
    get_alert_trends,
    get_dashboard_metrics,
    ingest_sentinel_alert,
    ingest_trace_alert,
    list_alert_comments,
    list_alerts_for_actor,
    list_notifications_for_user,
    mark_notification_read,
    transition_alert_status,
    update_alert_metadata,
    upsert_alert_policy,
)
from app.modules.artha_guard.dependencies import get_current_user, require_roles

alerts_router = APIRouter(prefix="/alerts", tags=["ARTHA ALERT - Alert Management"])
notifications_router = APIRouter(
    prefix="/notifications", tags=["ARTHA ALERT - Notifications"]
)


@alerts_router.post(
    "/ingest/sentinel",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
)
def ingest_from_sentinel(
    payload: IngestSentinelAlertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    alert, _ = ingest_sentinel_alert(db, actor=current_user, assessment_id=payload.assessment_id)
    return AlertResponse.model_validate(alert)


@alerts_router.post(
    "/ingest/trace",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
)
def ingest_from_trace(
    payload: IngestTraceAlertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    alert, _ = ingest_trace_alert(db, actor=current_user, relationship_id=payload.relationship_id)
    return AlertResponse.model_validate(alert)


@alerts_router.get("/dashboard/metrics", response_model=AlertDashboardMetricsResponse)
def dashboard_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertDashboardMetricsResponse:
    return AlertDashboardMetricsResponse(**get_dashboard_metrics(db, actor=current_user))


@alerts_router.get("/dashboard/trends")
def dashboard_trends(
    days: int = Query(default=7, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    return get_alert_trends(db, actor=current_user, days=days)


@alerts_router.put("/policies/{policy_key}", response_model=AlertPolicyResponse)
def update_policy(
    policy_key: str,
    payload: AlertPolicyUpdateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AlertPolicyResponse:
    policy = upsert_alert_policy(
        db, actor=current_user, policy_key=policy_key, payload=payload
    )
    return AlertPolicyResponse.model_validate(policy)


@alerts_router.get("", response_model=list[AlertResponse])
def list_alerts(
    status_filter: Literal[
        "NEW", "ACKNOWLEDGED", "IN_REVIEW", "ESCALATED", "RESOLVED", "DISMISSED"
    ]
    | None = Query(default=None, alias="status"),
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"] | None = None,
    assigned_to_me: bool = False,
    unassigned_only: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertResponse]:
    items = list_alerts_for_actor(
        db,
        actor=current_user,
        status_filter=status_filter,
        severity_filter=severity,
        assigned_to_me=assigned_to_me,
        unassigned_only=unassigned_only,
        limit=limit,
        offset=offset,
    )
    return [AlertResponse.model_validate(a) for a in items]


@alerts_router.get("/{alert_id}", response_model=AlertDetailResponse)
def get_alert(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertDetailResponse:
    detail = get_alert_detail(db, actor=current_user, alert_id=alert_id)
    return AlertDetailResponse(
        **AlertResponse.model_validate(detail["alert"]).model_dump(),
        source_references=[
            AlertSourceRefResponse.model_validate(r)
            for r in detail["source_references"]  # type: ignore[attr-defined]
        ],
        lifecycle_history=[
            AlertLifecycleEventResponse.model_validate(h)
            for h in detail["lifecycle_history"]  # type: ignore[attr-defined]
        ],
        assignments=[
            AlertAssignmentResponse.model_validate(a)
            for a in detail["assignments"]  # type: ignore[attr-defined]
        ],
        escalations=[
            AlertEscalationResponse.model_validate(e)
            for e in detail["escalations"]  # type: ignore[attr-defined]
        ],
    )


@alerts_router.get("/{alert_id}/evidence", response_model=list[AlertSourceRefResponse])
def get_alert_evidence(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertSourceRefResponse]:
    detail = get_alert_detail(db, actor=current_user, alert_id=alert_id)
    return [
        AlertSourceRefResponse.model_validate(r)
        for r in detail["source_references"]  # type: ignore[attr-defined]
    ]


@alerts_router.get("/{alert_id}/history", response_model=list[AlertLifecycleEventResponse])
def get_alert_history(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertLifecycleEventResponse]:
    detail = get_alert_detail(db, actor=current_user, alert_id=alert_id)
    return [
        AlertLifecycleEventResponse.model_validate(h)
        for h in detail["lifecycle_history"]  # type: ignore[attr-defined]
    ]


@alerts_router.patch("/{alert_id}", response_model=AlertResponse)
def patch_alert_metadata(
    alert_id: uuid.UUID,
    payload: AlertMetadataUpdateRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        update_alert_metadata(db, actor=current_user, alert_id=alert_id, payload=payload)
    )


@alerts_router.post("/{alert_id}/acknowledge", response_model=AlertResponse)
def acknowledge_alert(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        transition_alert_status(
            db,
            actor=current_user,
            alert_id=alert_id,
            to_status="ACKNOWLEDGED",
            reason="Alert acknowledged by authorized user.",
        )
    )


@alerts_router.post("/{alert_id}/status", response_model=AlertResponse)
def change_alert_status(
    alert_id: uuid.UUID,
    payload: AlertTransitionRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        transition_alert_status(
            db,
            actor=current_user,
            alert_id=alert_id,
            to_status=payload.to_status,
            reason=payload.reason,
        )
    )


@alerts_router.post("/{alert_id}/resolve", response_model=AlertResponse)
def resolve_alert(
    alert_id: uuid.UUID,
    payload: AlertResolveOrDismissRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        transition_alert_status(
            db,
            actor=current_user,
            alert_id=alert_id,
            to_status="RESOLVED",
            reason=payload.reason,
        )
    )


@alerts_router.post("/{alert_id}/dismiss", response_model=AlertResponse)
def dismiss_alert(
    alert_id: uuid.UUID,
    payload: AlertResolveOrDismissRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        transition_alert_status(
            db,
            actor=current_user,
            alert_id=alert_id,
            to_status="DISMISSED",
            reason=payload.reason,
        )
    )


@alerts_router.post("/{alert_id}/escalate", response_model=AlertEscalationResponse)
def escalate_alert_endpoint(
    alert_id: uuid.UUID,
    payload: AlertEscalateRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertEscalationResponse:
    return AlertEscalationResponse.model_validate(
        escalate_alert(db, actor=current_user, alert_id=alert_id, payload=payload)
    )


@alerts_router.post("/{alert_id}/assign", response_model=AlertResponse)
def assign_alert_endpoint(
    alert_id: uuid.UUID,
    payload: AlertAssignRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return AlertResponse.model_validate(
        assign_alert(db, actor=current_user, alert_id=alert_id, payload=payload)
    )


@alerts_router.get("/{alert_id}/assignments", response_model=list[AlertAssignmentResponse])
def get_alert_assignments(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertAssignmentResponse]:
    detail = get_alert_detail(db, actor=current_user, alert_id=alert_id)
    return [
        AlertAssignmentResponse.model_validate(a)
        for a in detail["assignments"]  # type: ignore[attr-defined]
    ]


@alerts_router.post(
    "/{alert_id}/comments",
    response_model=AlertCommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    alert_id: uuid.UUID,
    payload: AlertCommentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertCommentResponse:
    return AlertCommentResponse.model_validate(
        add_alert_comment(db, actor=current_user, alert_id=alert_id, payload=payload)
    )


@alerts_router.get("/{alert_id}/comments", response_model=list[AlertCommentResponse])
def get_comments(
    alert_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertCommentResponse]:
    return [
        AlertCommentResponse.model_validate(c)
        for c in list_alert_comments(db, actor=current_user, alert_id=alert_id)
    ]


@notifications_router.get("", response_model=list[NotificationResponse])
def list_my_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    return [
        NotificationResponse.model_validate(n)
        for n in list_notifications_for_user(
            db, user=current_user, unread_only=unread_only, limit=limit, offset=offset
        )
    ]


@notifications_router.post("/{notification_id}/read", response_model=NotificationResponse)
def read_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return NotificationResponse.model_validate(
        mark_notification_read(db, user=current_user, notification_id=notification_id)
    )


@notifications_router.post("/read-bulk")
def read_notifications_bulk(
    payload: BulkNotificationReadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    updated = bulk_mark_notifications_read(
        db, user=current_user, notification_ids=payload.notification_ids
    )
    return {"marked_read": updated}
