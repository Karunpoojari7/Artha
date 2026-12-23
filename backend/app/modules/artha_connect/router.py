"""FastAPI routers for ARTHA CONNECT (/v1/connections, /v1/consents, /v1/transactions)."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.modules.artha_connect.schemas import (
    ConnectionCreateRequest,
    ConnectionResponse,
    ConnectionUpdateRequest,
    ConsentCreateRequest,
    ConsentEventResponse,
    ConsentResponse,
    CsvImportResponse,
    ImportBatchResponse,
    ProviderInfo,
    SyntheticGenerateRequest,
    TransactionCreateRequest,
    TransactionListResponse,
    TransactionResponse,
    TransactionSummaryResponse,
)
from app.modules.artha_connect.service import (
    create_connection,
    create_consent,
    create_single_transaction,
    disconnect_connection,
    generate_synthetic_for_connection,
    get_connection_for_user,
    get_consent_for_user,
    get_import_batch_for_user,
    get_transaction_for_user,
    get_transaction_summary_for_user,
    import_csv_statement,
    list_connections,
    list_consent_events,
    list_consents,
    list_supported_providers,
    list_transactions_for_user,
    revoke_consent,
    update_connection,
)
from app.modules.artha_guard.dependencies import get_current_user

connections_router = APIRouter(prefix="/connections", tags=["ARTHA CONNECT - Connections"])
consents_router = APIRouter(prefix="/consents", tags=["ARTHA CONNECT - Consents"])
transactions_router = APIRouter(prefix="/transactions", tags=["ARTHA CONNECT - Transactions"])


@connections_router.get("/providers", response_model=list[ProviderInfo])
def get_providers(_: User = Depends(get_current_user)) -> list[ProviderInfo]:
    return list_supported_providers()


@connections_router.post(
    "", response_model=ConnectionResponse, status_code=status.HTTP_201_CREATED
)
def create_user_connection(
    payload: ConnectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectionResponse:
    conn = create_connection(db, current_user, payload)
    return ConnectionResponse.model_validate(conn)


@connections_router.get("", response_model=list[ConnectionResponse])
def list_user_connections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConnectionResponse]:
    return [ConnectionResponse.model_validate(c) for c in list_connections(db, current_user)]


@connections_router.get("/{connection_id}", response_model=ConnectionResponse)
def get_user_connection(
    connection_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectionResponse:
    return ConnectionResponse.model_validate(
        get_connection_for_user(db, current_user, connection_id)
    )


@connections_router.patch("/{connection_id}", response_model=ConnectionResponse)
def patch_user_connection(
    connection_id: uuid.UUID,
    payload: ConnectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectionResponse:
    return ConnectionResponse.model_validate(
        update_connection(db, current_user, connection_id, payload)
    )


@connections_router.delete("/{connection_id}", response_model=ConnectionResponse)
def delete_user_connection(
    connection_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectionResponse:
    return ConnectionResponse.model_validate(
        disconnect_connection(db, current_user, connection_id)
    )


@consents_router.post("", response_model=ConsentResponse, status_code=status.HTTP_201_CREATED)
def create_user_consent(
    payload: ConsentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentResponse:
    return ConsentResponse.model_validate(create_consent(db, current_user, payload))


@consents_router.get("", response_model=list[ConsentResponse])
def list_user_consents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConsentResponse]:
    return [ConsentResponse.model_validate(c) for c in list_consents(db, current_user)]


@consents_router.get("/{consent_id}", response_model=ConsentResponse)
def get_user_consent(
    consent_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentResponse:
    return ConsentResponse.model_validate(get_consent_for_user(db, current_user, consent_id))


@consents_router.post("/{consent_id}/revoke", response_model=ConsentResponse)
def revoke_user_consent(
    consent_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentResponse:
    return ConsentResponse.model_validate(revoke_consent(db, current_user, consent_id))


@consents_router.get("/{consent_id}/history", response_model=list[ConsentEventResponse])
def get_consent_history(
    consent_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConsentEventResponse]:
    return [
        ConsentEventResponse.model_validate(ev)
        for ev in list_consent_events(db, current_user, consent_id)
    ]


@transactions_router.post(
    "", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED
)
def ingest_transaction(
    payload: TransactionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    return TransactionResponse.model_validate(
        create_single_transaction(db, current_user, payload)
    )


@transactions_router.get("", response_model=TransactionListResponse)
def list_user_transactions(
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    account_id: uuid.UUID | None = None,
    direction: Literal["debit", "credit"] | None = None,
    transaction_type: str | None = None,
    min_amount: int | None = Query(default=None, ge=0),
    max_amount: int | None = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionListResponse:
    items, total = list_transactions_for_user(
        db,
        user=current_user,
        from_ts=from_ts,
        to_ts=to_ts,
        account_id=account_id,
        direction=direction,
        transaction_type=transaction_type,
        min_amount=min_amount,
        max_amount=max_amount,
        limit=limit,
        offset=offset,
    )
    return TransactionListResponse(
        items=[TransactionResponse.model_validate(t) for t in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@transactions_router.get("/summary", response_model=TransactionSummaryResponse)
def get_transactions_summary(
    from_ts: datetime | None = Query(default=None, alias="from"),
    to_ts: datetime | None = Query(default=None, alias="to"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionSummaryResponse:
    summary = get_transaction_summary_for_user(
        db, user=current_user, from_ts=from_ts, to_ts=to_ts
    )
    return TransactionSummaryResponse(**summary)


@transactions_router.post("/import", response_model=CsvImportResponse)
async def upload_csv_statement(
    connection_id: uuid.UUID = Form(...),
    consent_id: uuid.UUID = Form(...),
    commit: bool = Form(default=True),
    header_mapping: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CsvImportResponse:
    content = await file.read()
    batch, preview_rows = import_csv_statement(
        db,
        user=current_user,
        connection_id=connection_id,
        consent_id=consent_id,
        filename=file.filename,
        content=content,
        commit_import=commit,
        header_mapping_json=header_mapping,
    )
    return CsvImportResponse(
        batch=ImportBatchResponse.model_validate(batch),
        preview_rows=preview_rows,
    )


@transactions_router.get("/imports/{batch_id}", response_model=ImportBatchResponse)
def get_import_status(
    batch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportBatchResponse:
    return ImportBatchResponse.model_validate(
        get_import_batch_for_user(db, current_user, batch_id)
    )


@transactions_router.post(
    "/synthetic", response_model=ImportBatchResponse, status_code=status.HTTP_201_CREATED
)
def generate_synthetic(
    payload: SyntheticGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportBatchResponse:
    batch = generate_synthetic_for_connection(db, current_user, payload)
    return ImportBatchResponse.model_validate(batch)


@transactions_router.get("/{txn_id}", response_model=TransactionResponse)
def get_transaction_detail(
    txn_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    return TransactionResponse.model_validate(
        get_transaction_for_user(db, current_user, txn_id)
    )
