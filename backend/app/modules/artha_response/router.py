"""FastAPI router for ARTHA RESPONSE (/v1/cases/*)."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user, require_roles
from app.modules.artha_response.evidence_store import (
    MAX_EVIDENCE_BYTES,
    sanitize_download_filename,
)
from app.modules.artha_response.schemas import (
    CaseAssignRequest,
    CaseCreateRequest,
    CaseEvidenceResponse,
    CaseFindingRequest,
    CaseFindingResponse,
    CaseLinkAlertRequest,
    CaseNoteRequest,
    CaseNoteResponse,
    CaseReferenceEvidenceRequest,
    CaseResponse,
    CaseTaskRequest,
    CaseTaskResponse,
    CaseTransitionRequest,
    CustodyEventRequest,
    CustodyEventResponse,
    TimelineEventResponse,
)
from app.modules.artha_response.service import (
    add_case_finding,
    add_case_note,
    add_case_task,
    add_referenced_evidence,
    assign_case,
    create_case,
    download_and_verify_evidence,
    generate_case_report,
    get_case_for_actor,
    link_alert_to_case,
    list_case_notes,
    list_case_timeline,
    list_cases_for_actor,
    list_custody_events,
    record_custody_event,
    transition_case_status,
    upload_case_evidence_file,
)

cases_router = APIRouter(prefix="/cases", tags=["ARTHA RESPONSE - Investigation & Case Management"])


@cases_router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
def create_investigation_case(
    payload: CaseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    return CaseResponse.model_validate(create_case(db, actor=current_user, payload=payload))


@cases_router.get("", response_model=list[CaseResponse])
def list_cases(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CaseResponse]:
    return [
        CaseResponse.model_validate(c)
        for c in list_cases_for_actor(
            db, actor=current_user, status_filter=status_filter, limit=limit, offset=offset
        )
    ]


@cases_router.get("/{case_id}", response_model=CaseResponse)
def get_case(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    return CaseResponse.model_validate(
        get_case_for_actor(db, actor=current_user, case_id=case_id)
    )


@cases_router.post("/{case_id}/alerts", status_code=status.HTTP_201_CREATED)
def link_alert(
    case_id: uuid.UUID,
    payload: CaseLinkAlertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    link = link_alert_to_case(db, actor=current_user, case_id=case_id, alert_id=payload.alert_id)
    return {"case_id": str(link.case_id), "alert_id": str(link.alert_id)}


@cases_router.post("/{case_id}/assign", response_model=CaseResponse)
def assign_case_endpoint(
    case_id: uuid.UUID,
    payload: CaseAssignRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> CaseResponse:
    return CaseResponse.model_validate(
        assign_case(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.post("/{case_id}/status", response_model=CaseResponse)
def transition_case(
    case_id: uuid.UUID,
    payload: CaseTransitionRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> CaseResponse:
    return CaseResponse.model_validate(
        transition_case_status(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.post(
    "/{case_id}/evidence/upload",
    response_model=CaseEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    case_id: uuid.UUID,
    category: Literal[
        "bank_statement", "csv_import", "document", "screenshot", "note"
    ] = Form(...),
    title: str = Form(..., min_length=3, max_length=160),
    description: str = Form(..., min_length=3, max_length=2000),
    access_classification: Literal["restricted", "internal", "customer_shareable"] = Form(
        default="restricted"
    ),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseEvidenceResponse:
    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_EVIDENCE_BYTES:
            from app.core.errors import ArthaError

            raise ArthaError(
                code="INVALID_EVIDENCE_FILE",
                message="Uploaded evidence file exceeds maximum size of 10 MB.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    ev = upload_case_evidence_file(
        db,
        actor=current_user,
        case_id=case_id,
        category=category,
        title=title,
        description=description,
        access_classification=access_classification,
        filename=file.filename,
        content_type=file.content_type,
        content=content,
    )
    return CaseEvidenceResponse.model_validate(ev)


@cases_router.post(
    "/{case_id}/evidence/reference",
    response_model=CaseEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
def reference_evidence(
    case_id: uuid.UUID,
    payload: CaseReferenceEvidenceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseEvidenceResponse:
    return CaseEvidenceResponse.model_validate(
        add_referenced_evidence(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.get("/{case_id}/evidence/{evidence_id}/download")
def download_evidence(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ev, data = download_and_verify_evidence(
        db, actor=current_user, case_id=case_id, evidence_id=evidence_id
    )
    safe_name = sanitize_download_filename(ev.original_filename)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@cases_router.post(
    "/{case_id}/evidence/{evidence_id}/custody",
    response_model=CustodyEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_custody_record(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    payload: CustodyEventRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> CustodyEventResponse:
    return CustodyEventResponse.model_validate(
        record_custody_event(
            db, actor=current_user, case_id=case_id, evidence_id=evidence_id, payload=payload
        )
    )


@cases_router.get(
    "/{case_id}/evidence/{evidence_id}/custody", response_model=list[CustodyEventResponse]
)
def get_custody_chain(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CustodyEventResponse]:
    return [
        CustodyEventResponse.model_validate(c)
        for c in list_custody_events(
            db, actor=current_user, case_id=case_id, evidence_id=evidence_id
        )
    ]


@cases_router.get("/{case_id}/timeline", response_model=list[TimelineEventResponse])
def get_timeline(
    case_id: uuid.UUID,
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TimelineEventResponse]:
    return [
        TimelineEventResponse.model_validate(ev)
        for ev in list_case_timeline(
            db,
            actor=current_user,
            case_id=case_id,
            from_ts=from_ts,
            to_ts=to_ts,
            limit=limit,
            offset=offset,
        )
    ]


@cases_router.post(
    "/{case_id}/notes", response_model=CaseNoteResponse, status_code=status.HTTP_201_CREATED
)
def create_note(
    case_id: uuid.UUID,
    payload: CaseNoteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseNoteResponse:
    return CaseNoteResponse.model_validate(
        add_case_note(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.get("/{case_id}/notes", response_model=list[CaseNoteResponse])
def get_notes(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CaseNoteResponse]:
    return [
        CaseNoteResponse.model_validate(n)
        for n in list_case_notes(db, actor=current_user, case_id=case_id)
    ]


@cases_router.post(
    "/{case_id}/tasks", response_model=CaseTaskResponse, status_code=status.HTTP_201_CREATED
)
def create_task(
    case_id: uuid.UUID,
    payload: CaseTaskRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> CaseTaskResponse:
    return CaseTaskResponse.model_validate(
        add_case_task(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.post(
    "/{case_id}/findings",
    response_model=CaseFindingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_finding(
    case_id: uuid.UUID,
    payload: CaseFindingRequest,
    current_user: User = Depends(require_roles("analyst", "admin")),
    db: Session = Depends(get_db),
) -> CaseFindingResponse:
    return CaseFindingResponse.model_validate(
        add_case_finding(db, actor=current_user, case_id=case_id, payload=payload)
    )


@cases_router.get("/{case_id}/report")
def get_case_report(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return generate_case_report(db, actor=current_user, case_id=case_id)
