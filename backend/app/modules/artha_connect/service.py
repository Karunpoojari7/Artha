"""Service layer for ARTHA CONNECT: connections, consents, ingestion, CSV import, and synthetic data."""

import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import (
    BankAccount,
    Consent,
    ConsentEvent,
    FinancialConnection,
    ImportBatch,
    RawTransactionRecord,
    Transaction,
    User,
)
from app.modules.artha_connect.normalizer import (
    NORMALISATION_VERSION,
    compute_transaction_fingerprint,
    hash_raw_payload,
    parse_csv_statement,
)
from app.modules.artha_connect.schemas import (
    ConnectionCreateRequest,
    ConnectionUpdateRequest,
    ConsentCreateRequest,
    CsvPreviewRow,
    ProviderInfo,
    SyntheticGenerateRequest,
    TransactionCreateRequest,
)
from app.modules.artha_connect.synthetic import generate_synthetic_transactions
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def list_supported_providers() -> list[ProviderInfo]:
    """Return supported non-live providers with honest capability disclosures."""
    return [
        ProviderInfo(
            provider_id="demo_synthetic",
            display_name="ARTHA Synthetic Demo Provider",
            source_type="synthetic",
            is_live_bank=False,
            limitations="Generates synthetic Indian payment data for testing and evaluation only.",
        ),
        ProviderInfo(
            provider_id="csv_statement",
            display_name="Customer CSV Statement Import",
            source_type="csv_import",
            is_live_bank=False,
            limitations="Manual CSV upload; does not provide real-time bank monitoring.",
        ),
    ]


def create_connection(
    db: Session, user: User, payload: ConnectionCreateRequest
) -> FinancialConnection:
    source_type = "synthetic" if payload.provider_id == "demo_synthetic" else "csv_import"
    conn = FinancialConnection(
        user_id=user.id,
        provider_id=payload.provider_id,
        display_name=payload.display_name or payload.provider_id,
        source_type=source_type,
        status="active",
        freshness_status="awaiting_data",
        metadata_json={"is_live_bank": False},
    )
    db.add(conn)
    db.flush()

    account = BankAccount(
        connection_id=conn.id,
        institution_id=payload.institution_id,
        account_token=payload.account_label,
        currency="INR",
        status="active",
    )
    db.add(account)

    record_audit_event(
        db,
        actor_id=user.id,
        action="connection.created",
        resource_type="financial_connection",
        resource_id=str(conn.id),
        metadata={"provider_id": conn.provider_id, "source_type": source_type},
    )
    db.commit()
    db.refresh(conn)
    return conn


def list_connections(db: Session, user: User) -> list[FinancialConnection]:
    stmt = (
        select(FinancialConnection)
        .where(FinancialConnection.user_id == user.id)
        .order_by(FinancialConnection.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_connection_for_user(
    db: Session, user: User, connection_id: uuid.UUID
) -> FinancialConnection:
    conn = db.get(FinancialConnection, connection_id)
    if conn is None:
        raise ArthaError(
            code="CONNECTION_NOT_FOUND",
            message="Financial connection was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))
    return conn


def update_connection(
    db: Session, user: User, connection_id: uuid.UUID, payload: ConnectionUpdateRequest
) -> FinancialConnection:
    conn = get_connection_for_user(db, user, connection_id)
    if payload.display_name is not None:
        conn.display_name = payload.display_name.strip()
    if payload.metadata_json is not None:
        conn.metadata_json = {**conn.metadata_json, **payload.metadata_json, "is_live_bank": False}

    record_audit_event(
        db,
        actor_id=user.id,
        action="connection.updated",
        resource_type="financial_connection",
        resource_id=str(conn.id),
    )
    db.commit()
    db.refresh(conn)
    return conn


def disconnect_connection(
    db: Session, user: User, connection_id: uuid.UUID
) -> FinancialConnection:
    conn = get_connection_for_user(db, user, connection_id)
    now = datetime.now(UTC)
    conn.status = "disconnected"
    conn.freshness_status = "disconnected"
    conn.disconnected_at = now

    # Revoke any active consents tied to this connection
    db.execute(
        update(Consent)
        .where(Consent.connection_id == conn.id, Consent.status == "active")
        .values(status="revoked", revoked_at=now)
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="connection.disconnected",
        resource_type="financial_connection",
        resource_id=str(conn.id),
    )
    db.commit()
    db.refresh(conn)
    return conn


def create_consent(db: Session, user: User, payload: ConsentCreateRequest) -> Consent:
    if payload.connection_id is not None:
        get_connection_for_user(db, user, payload.connection_id)

    now = datetime.now(UTC)
    consent = Consent(
        user_id=user.id,
        connection_id=payload.connection_id,
        provider_id=payload.provider_id,
        purpose=payload.purpose.strip(),
        scope=payload.scope,
        status="active",
        expires_at=now + timedelta(days=payload.expires_in_days),
    )
    db.add(consent)
    db.flush()

    db.add(
        ConsentEvent(
            consent_id=consent.id,
            event_type="consent.created",
            actor_id=user.id,
            metadata_json={"purpose": consent.purpose, "scope": consent.scope},
        )
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="consent.created",
        resource_type="consent",
        resource_id=str(consent.id),
        metadata={"provider_id": consent.provider_id},
    )
    db.commit()
    db.refresh(consent)
    return consent


def list_consents(db: Session, user: User) -> list[Consent]:
    stmt = select(Consent).where(Consent.user_id == user.id).order_by(Consent.created_at.desc())
    return list(db.scalars(stmt).all())


def get_consent_for_user(db: Session, user: User, consent_id: uuid.UUID) -> Consent:
    consent = db.get(Consent, consent_id)
    if consent is None:
        raise ArthaError(
            code="CONSENT_NOT_FOUND",
            message="Consent record was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(consent.user_id, user, allow_roles=("analyst", "admin"))
    return consent


def revoke_consent(db: Session, user: User, consent_id: uuid.UUID) -> Consent:
    consent = get_consent_for_user(db, user, consent_id)
    if consent.status != "revoked":
        now = datetime.now(UTC)
        consent.status = "revoked"
        consent.revoked_at = now
        db.add(
            ConsentEvent(
                consent_id=consent.id,
                event_type="consent.revoked",
                actor_id=user.id,
                metadata_json={},
            )
        )
        record_audit_event(
            db,
            actor_id=user.id,
            action="consent.revoked",
            resource_type="consent",
            resource_id=str(consent.id),
        )
        db.commit()
        db.refresh(consent)
    return consent


def list_consent_events(
    db: Session, user: User, consent_id: uuid.UUID
) -> list[ConsentEvent]:
    consent = get_consent_for_user(db, user, consent_id)
    stmt = (
        select(ConsentEvent)
        .where(ConsentEvent.consent_id == consent.id)
        .order_by(ConsentEvent.created_at.asc())
    )
    return list(db.scalars(stmt).all())


def verify_active_consent(
    db: Session,
    *,
    user: User,
    consent_id: uuid.UUID,
    connection: FinancialConnection | None = None,
    required_operation: str = "ingest",
) -> Consent:
    """Verify consent is active, unrevoked, unexpired, and permits the requested operation."""
    consent = get_consent_for_user(db, user, consent_id)
    now = datetime.now(UTC)

    if consent.status == "revoked":
        raise ArthaError(
            code="CONSENT_REVOKED",
            message="This financial data consent has been revoked.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if consent.expires_at is not None and _as_utc(consent.expires_at) <= now:
        if consent.status != "expired":
            consent.status = "expired"
            db.add(
                ConsentEvent(
                    consent_id=consent.id,
                    event_type="consent.expired",
                    actor_id=user.id,
                    metadata_json={},
                )
            )
            record_audit_event(
                db,
                actor_id=user.id,
                action="consent.expired",
                resource_type="consent",
                resource_id=str(consent.id),
            )
            db.commit()
        raise ArthaError(
            code="CONSENT_EXPIRED",
            message="This financial data consent has expired.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if consent.status != "active":
        raise ArthaError(
            code="CONSENT_REQUIRED",
            message="An active financial data consent is required.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if connection is not None:
        if consent.connection_id is not None and consent.connection_id != connection.id:
            raise ArthaError(
                code="CONSENT_MISMATCH",
                message="Consent does not apply to the target financial connection.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if consent.provider_id != connection.provider_id:
            raise ArthaError(
                code="CONSENT_PROVIDER_MISMATCH",
                message="Consent provider does not match the target connection provider.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
    txn_scope = consent.scope.get("transactions")
    allowed_scopes = (
        {"ingest", "write"} if required_operation == "ingest" else {"read", "ingest", "write"}
    )
    if isinstance(txn_scope, bool) or txn_scope not in allowed_scopes:
        raise ArthaError(
            code="CONSENT_SCOPE_DENIED",
            message=(
                f"Consent scope does not authorize '{required_operation}' "
                "on financial transactions."
            ),
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return consent


def _get_primary_account_for_connection(
    db: Session, connection_id: uuid.UUID
) -> BankAccount:
    account = db.scalar(
        select(BankAccount).where(BankAccount.connection_id == connection_id)
    )
    if account is None:
        raise ArthaError(
            code="ACCOUNT_NOT_FOUND",
            message="No bank account is linked to this connection.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return account


def _update_connection_coverage(
    db: Session,
    conn: FinancialConnection,
    timestamps: list[datetime],
) -> None:
    if not timestamps:
        return
    min_ts = min(_as_utc(t) for t in timestamps)
    max_ts = max(_as_utc(t) for t in timestamps)
    conn.coverage_start = (
        min_ts if conn.coverage_start is None else min(_as_utc(conn.coverage_start), min_ts)
    )
    conn.coverage_end = (
        max_ts if conn.coverage_end is None else max(_as_utc(conn.coverage_end), max_ts)
    )
    conn.last_synced_at = datetime.now(UTC)
    conn.freshness_status = "current"


def _is_duplicate_transaction(
    db: Session,
    *,
    account_id: uuid.UUID,
    provider_transaction_id: str | None,
    fingerprint: str | None,
) -> bool:
    checks = []
    if provider_transaction_id:
        checks.append(Transaction.provider_transaction_id == provider_transaction_id)
    if fingerprint:
        checks.append(Transaction.fingerprint == fingerprint)
    if not checks:
        return False
    existing = db.scalar(
        select(Transaction.id).where(
            Transaction.account_id == account_id,
            or_(*checks),
        )
    )
    return existing is not None


def create_single_transaction(
    db: Session, user: User, payload: TransactionCreateRequest
) -> Transaction:
    account = db.get(BankAccount, payload.account_id)
    if account is None:
        raise ArthaError(
            code="ACCOUNT_NOT_FOUND",
            message="Bank account not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    conn = get_connection_for_user(db, user, account.connection_id)
    if conn.status != "active":
        raise ArthaError(
            code="CONNECTION_INACTIVE",
            message="Financial connection is not active.",
            status_code=status.HTTP_409_CONFLICT,
        )
    verify_active_consent(db, user=user, consent_id=payload.consent_id, connection=conn)

    occurred_utc = _as_utc(payload.occurred_at)
    fingerprint = compute_transaction_fingerprint(
        account_id=account.id,
        occurred_at=occurred_utc,
        amount_minor=payload.amount_minor,
        direction=payload.direction,
        provider_transaction_id=payload.provider_transaction_id,
        upi_reference=payload.upi_reference,
        counterparty=payload.counterparty,
        merchant_name=payload.merchant_name,
        description=payload.description,
    )
    if _is_duplicate_transaction(
        db,
        account_id=account.id,
        provider_transaction_id=payload.provider_transaction_id,
        fingerprint=fingerprint,
    ):
        raise ArthaError(
            code="DUPLICATE_TRANSACTION",
            message="A matching transaction already exists for this account.",
            status_code=status.HTTP_409_CONFLICT,
        )

    raw_dict = payload.model_dump(mode="json")
    raw_rec = RawTransactionRecord(
        account_id=account.id,
        source_provider=conn.provider_id,
        raw_payload=raw_dict,
        record_hash=hash_raw_payload(raw_dict),
    )
    db.add(raw_rec)
    db.flush()

    txn = Transaction(
        account_id=account.id,
        raw_record_id=raw_rec.id,
        provider_transaction_id=payload.provider_transaction_id,
        fingerprint=fingerprint,
        amount_minor=payload.amount_minor,
        currency=payload.currency.upper(),
        direction=payload.direction,
        transaction_type=payload.transaction_type.upper(),
        beneficiary_token=payload.counterparty,
        counterparty=payload.counterparty,
        upi_reference=payload.upi_reference,
        merchant_name=payload.merchant_name,
        merchant_category=payload.merchant_category,
        description=payload.description,
        occurred_at=occurred_utc,
        source=conn.provider_id,
        normalisation_version=NORMALISATION_VERSION,
    )
    db.add(txn)
    _update_connection_coverage(db, conn, [occurred_utc])
    record_audit_event(
        db,
        actor_id=user.id,
        action="transaction.created",
        resource_type="transaction",
        resource_id=str(txn.id),
    )
    db.commit()
    db.refresh(txn)
    return txn


def import_csv_statement(
    db: Session,
    *,
    user: User,
    connection_id: uuid.UUID,
    consent_id: uuid.UUID,
    filename: str | None,
    content: bytes,
    commit_import: bool,
    header_mapping_json: str | None = None,
) -> tuple[ImportBatch, list[CsvPreviewRow]]:
    conn = get_connection_for_user(db, user, connection_id)
    if conn.status != "active":
        raise ArthaError(
            code="CONNECTION_INACTIVE",
            message="Financial connection is not active.",
            status_code=status.HTTP_409_CONFLICT,
        )
    verify_active_consent(db, user=user, consent_id=consent_id, connection=conn)
    account = _get_primary_account_for_connection(db, conn.id)

    header_mapping: dict[str, str] | None = None
    if header_mapping_json:
        try:
            parsed_map = json.loads(header_mapping_json)
            if not isinstance(parsed_map, dict):
                raise TypeError("Header mapping must be a JSON object.")
            header_mapping = {str(k): str(v) for k, v in parsed_map.items()}
        except (json.JSONDecodeError, TypeError) as exc:
            raise ArthaError(
                code="INVALID_HEADER_MAPPING",
                message=str(exc),
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc

    try:
        parse_result = parse_csv_statement(
            content,
            account_id=account.id,
            header_mapping=header_mapping,
        )
    except ValueError as exc:
        raise ArthaError(
            code="INVALID_CSV_FILE",
            message=str(exc),
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    preview_rows = [
        CsvPreviewRow(
            row_number=r.row_number,
            occurred_at=r.occurred_at,
            amount_minor=r.amount_minor,
            direction=r.direction,
            transaction_type=r.transaction_type,
            counterparty=r.counterparty,
            upi_reference=r.upi_reference,
            merchant_name=r.merchant_name,
            provider_transaction_id=r.provider_transaction_id,
        )
        for r in parse_result.valid_rows[:50]
    ]

    cov_start = min((r.occurred_at for r in parse_result.valid_rows), default=None)
    cov_end = max((r.occurred_at for r in parse_result.valid_rows), default=None)

    batch = ImportBatch(
        user_id=user.id,
        connection_id=conn.id,
        consent_id=consent_id,
        source_type="csv_import",
        filename=(filename or "statement.csv")[:255],
        file_sha256=parse_result.file_sha256,
        status="preview",
        total_rows=parse_result.total_rows,
        invalid_count=len(parse_result.errors),
        coverage_start=cov_start,
        coverage_end=cov_end,
        errors_json=parse_result.errors,
    )
    db.add(batch)
    db.flush()

    if not commit_import:
        record_audit_event(
            db,
            actor_id=user.id,
            action="import.csv_previewed",
            resource_type="import_batch",
            resource_id=str(batch.id),
            metadata={"total_rows": batch.total_rows, "invalid_count": batch.invalid_count},
        )
        db.commit()
        db.refresh(batch)
        return batch, preview_rows

    if parse_result.errors:
        batch.status = "failed"
        batch.completed_at = datetime.now(UTC)
        record_audit_event(
            db,
            actor_id=user.id,
            action="import.csv_rejected",
            resource_type="import_batch",
            resource_id=str(batch.id),
            metadata={"invalid_count": batch.invalid_count},
        )
        db.commit()
        db.refresh(batch)
        raise ArthaError(
            code="CSV_VALIDATION_FAILED",
            message=(
                f"CSV import rejected: {len(parse_result.errors)} invalid row(s) detected. "
                "Fix invalid records before committing."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    imported = 0
    duplicates = 0
    imported_timestamps: list[datetime] = []

    try:
        for row in parse_result.valid_rows:
            if _is_duplicate_transaction(
                db,
                account_id=account.id,
                provider_transaction_id=row.provider_transaction_id,
                fingerprint=row.fingerprint,
            ):
                duplicates += 1
                continue

            try:
                with db.begin_nested():
                    raw_rec = RawTransactionRecord(
                        import_batch_id=batch.id,
                        account_id=account.id,
                        source_provider=conn.provider_id,
                        raw_payload=row.raw_payload,
                        record_hash=hash_raw_payload(row.raw_payload),
                    )
                    db.add(raw_rec)
                    db.flush()

                    txn = Transaction(
                        account_id=account.id,
                        import_batch_id=batch.id,
                        raw_record_id=raw_rec.id,
                        provider_transaction_id=row.provider_transaction_id,
                        fingerprint=row.fingerprint,
                        amount_minor=row.amount_minor,
                        currency="INR",
                        direction=row.direction,
                        transaction_type=row.transaction_type,
                        beneficiary_token=row.counterparty,
                        counterparty=row.counterparty,
                        upi_reference=row.upi_reference,
                        merchant_name=row.merchant_name,
                        merchant_category=row.merchant_category,
                        description=row.description,
                        occurred_at=row.occurred_at,
                        source=conn.provider_id,
                        normalisation_version=NORMALISATION_VERSION,
                    )
                    db.add(txn)
                    db.flush()
            except IntegrityError:
                duplicates += 1
                continue

            imported += 1
            imported_timestamps.append(row.occurred_at)

        batch.imported_count = imported
        batch.duplicate_count = duplicates
        batch.status = "completed"
        batch.completed_at = datetime.now(UTC)

        _update_connection_coverage(db, conn, imported_timestamps)
        record_audit_event(
            db,
            actor_id=user.id,
            action="import.csv_completed",
            resource_type="import_batch",
            resource_id=str(batch.id),
            metadata={"imported": imported, "duplicates": duplicates},
        )
        db.commit()
        db.refresh(batch)
        return batch, preview_rows
    except SQLAlchemyError as exc:
        db.rollback()
        raise ArthaError(
            code="IMPORT_FAILED",
            message="CSV import failed due to a database error; all changes were rolled back.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def generate_synthetic_for_connection(
    db: Session, user: User, payload: SyntheticGenerateRequest
) -> ImportBatch:
    conn = get_connection_for_user(db, user, payload.connection_id)
    if conn.status != "active":
        raise ArthaError(
            code="CONNECTION_INACTIVE",
            message="Financial connection is not active.",
            status_code=status.HTTP_409_CONFLICT,
        )
    verify_active_consent(db, user=user, consent_id=payload.consent_id, connection=conn)
    account = _get_primary_account_for_connection(db, conn.id)

    specs = generate_synthetic_transactions(
        count=payload.count,
        include_suspicious_patterns=payload.include_suspicious_patterns,
        seed=payload.seed,
    )

    batch = ImportBatch(
        user_id=user.id,
        connection_id=conn.id,
        consent_id=payload.consent_id,
        source_type="synthetic",
        status="processing",
        total_rows=len(specs),
        coverage_start=specs[0].occurred_at if specs else None,
        coverage_end=specs[-1].occurred_at if specs else None,
    )
    db.add(batch)
    db.flush()

    imported = 0
    duplicates = 0
    imported_timestamps: list[datetime] = []

    for spec in specs:
        fp = compute_transaction_fingerprint(
            account_id=account.id,
            occurred_at=spec.occurred_at,
            amount_minor=spec.amount_minor,
            direction=spec.direction,
            provider_transaction_id=spec.provider_transaction_id,
            upi_reference=spec.upi_reference,
            counterparty=spec.counterparty,
            merchant_name=spec.merchant_name,
            description=spec.description,
        )
        if _is_duplicate_transaction(
            db,
            account_id=account.id,
            provider_transaction_id=spec.provider_transaction_id,
            fingerprint=fp,
        ):
            duplicates += 1
            continue

        raw_rec = RawTransactionRecord(
            import_batch_id=batch.id,
            account_id=account.id,
            source_provider="demo_synthetic",
            raw_payload=spec.raw_payload,
            record_hash=hash_raw_payload(spec.raw_payload),
        )
        db.add(raw_rec)
        db.flush()

        txn = Transaction(
            account_id=account.id,
            import_batch_id=batch.id,
            raw_record_id=raw_rec.id,
            provider_transaction_id=spec.provider_transaction_id,
            fingerprint=fp,
            amount_minor=spec.amount_minor,
            currency="INR",
            direction=spec.direction,
            transaction_type=spec.transaction_type,
            beneficiary_token=spec.counterparty,
            counterparty=spec.counterparty,
            upi_reference=spec.upi_reference,
            merchant_name=spec.merchant_name,
            merchant_category=spec.merchant_category,
            description=spec.description,
            occurred_at=spec.occurred_at,
            source="demo_synthetic",
            normalisation_version=NORMALISATION_VERSION,
        )
        db.add(txn)
        imported += 1
        imported_timestamps.append(spec.occurred_at)

    batch.imported_count = imported
    batch.duplicate_count = duplicates
    batch.status = "completed"
    batch.completed_at = datetime.now(UTC)

    _update_connection_coverage(db, conn, imported_timestamps)
    record_audit_event(
        db,
        actor_id=user.id,
        action="import.synthetic_completed",
        resource_type="import_batch",
        resource_id=str(batch.id),
        metadata={"imported": imported, "duplicates": duplicates, "seed": payload.seed},
    )
    db.commit()
    db.refresh(batch)
    return batch


def get_import_batch_for_user(db: Session, user: User, batch_id: uuid.UUID) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise ArthaError(
            code="IMPORT_BATCH_NOT_FOUND",
            message="Import batch not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(batch.user_id, user, allow_roles=("analyst", "admin"))
    return batch


def _user_account_ids_subquery(user_id: uuid.UUID):
    return (
        select(BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(FinancialConnection.user_id == user_id)
    )


def list_transactions_for_user(
    db: Session,
    *,
    user: User,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    account_id: uuid.UUID | None = None,
    direction: str | None = None,
    transaction_type: str | None = None,
    min_amount: int | None = None,
    max_amount: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Transaction], int]:
    conditions = [Transaction.account_id.in_(_user_account_ids_subquery(user.id))]
    if from_ts is not None:
        conditions.append(Transaction.occurred_at >= _as_utc(from_ts))
    if to_ts is not None:
        conditions.append(Transaction.occurred_at <= _as_utc(to_ts))
    if account_id is not None:
        conditions.append(Transaction.account_id == account_id)
    if direction is not None:
        conditions.append(Transaction.direction == direction)
    if transaction_type is not None:
        conditions.append(Transaction.transaction_type == transaction_type.upper())
    if min_amount is not None:
        conditions.append(Transaction.amount_minor >= min_amount)
    if max_amount is not None:
        conditions.append(Transaction.amount_minor <= max_amount)

    where_clause = and_(*conditions)
    total = db.scalar(select(func.count(Transaction.id)).where(where_clause)) or 0
    items = list(
        db.scalars(
            select(Transaction)
            .where(where_clause)
            .order_by(Transaction.occurred_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, int(total)


def get_transaction_for_user(db: Session, user: User, txn_id: uuid.UUID) -> Transaction:
    row = db.execute(
        select(Transaction, FinancialConnection.user_id)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(Transaction.id == txn_id)
    ).first()
    if row is None:
        raise ArthaError(
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    txn, owner_id = row
    enforce_ownership(owner_id, user, allow_roles=("analyst", "admin"))
    return txn


def get_transaction_summary_for_user(
    db: Session,
    *,
    user: User,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
) -> dict[str, object]:
    conditions = [Transaction.account_id.in_(_user_account_ids_subquery(user.id))]
    if from_ts is not None:
        conditions.append(Transaction.occurred_at >= _as_utc(from_ts))
    if to_ts is not None:
        conditions.append(Transaction.occurred_at <= _as_utc(to_ts))
    where_clause = and_(*conditions)

    rows = db.execute(
        select(
            Transaction.direction,
            func.count(Transaction.id),
            func.coalesce(func.sum(Transaction.amount_minor), 0),
        )
        .where(where_clause)
        .group_by(Transaction.direction)
    ).all()

    debit_count = 0
    credit_count = 0
    total_debit_minor = 0
    total_credit_minor = 0
    for direction, cnt, amt in rows:
        if direction == "debit":
            debit_count = int(cnt)
            total_debit_minor = int(amt)
        elif direction == "credit":
            credit_count = int(cnt)
            total_credit_minor = int(amt)

    cov = db.execute(
        select(func.min(Transaction.occurred_at), func.max(Transaction.occurred_at)).where(
            where_clause
        )
    ).first()

    return {
        "total_count": debit_count + credit_count,
        "debit_count": debit_count,
        "credit_count": credit_count,
        "total_debit_minor": total_debit_minor,
        "total_credit_minor": total_credit_minor,
        "currency": "INR",
        "coverage_start": cov[0] if cov else None,
        "coverage_end": cov[1] if cov else None,
    }
