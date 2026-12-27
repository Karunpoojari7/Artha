"""Application service for Model 2 — Transaction Anomaly Detection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from intelligence.features import TxnRecord, _as_utc
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import (
    BankAccount,
    Consent,
    FinancialConnection,
    Transaction,
    TransactionAnomalyAnalysis,
    TransactionAnomalyFeedback,
    TransactionAnomalyIndicator,
    User,
    UserTransactionBaseline,
)
from app.modules.artha_anomaly_detection.baseline_service import (
    BASELINE_VERSION,
    DEFAULT_WINDOW_DAYS,
    compute_baseline_snapshot,
    get_user_baseline_record,
    upsert_user_baseline,
)
from app.modules.artha_anomaly_detection.detector import detect_transaction_anomalies
from app.modules.artha_anomaly_detection.explainer import build_anomaly_summary
from app.modules.artha_anomaly_detection.feature_extractor import extract_anomaly_features
from app.modules.artha_anomaly_detection.schemas import (
    AnomalyAnalysisResponse,
    AnomalyFeedbackRequest,
    AnomalyIndicatorResponse,
)
from app.modules.artha_connect.service import verify_active_consent
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership

_MAX_HISTORY_ROWS = 5000


def _to_txn_record(txn: Transaction) -> TxnRecord:
    return TxnRecord(
        id=txn.id,
        amount_minor=txn.amount_minor,
        direction=txn.direction,
        transaction_type=txn.transaction_type,
        counterparty=txn.counterparty,
        occurred_at=txn.occurred_at,
    )


def _enforce_connection_consent(
    db: Session,
    *,
    owner_user: User,
    connection: FinancialConnection,
) -> None:
    """Verify the connection has an active, unrevoked, unexpired consent for analysis."""
    consent = db.scalar(
        select(Consent)
        .where(
            Consent.user_id == owner_user.id,
            Consent.connection_id == connection.id,
        )
        .order_by(Consent.created_at.desc())
    )
    if consent is None:
        raise ArthaError(
            code="CONSENT_REQUIRED",
            message="An active financial data consent is required to analyze transactions.",
            status_code=403,
        )
    verify_active_consent(
        db,
        user=owner_user,
        consent_id=consent.id,
        connection=connection,
        required_operation="analyze",
    )


def _load_causal_user_transactions(
    db: Session,
    *,
    user_id: uuid.UUID,
    account_id: uuid.UUID | None,
    as_of: datetime,
) -> list[TxnRecord]:
    """Load strictly user-isolated transactions from eligible accounts at or before `as_of`."""
    stmt = (
        select(Transaction)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(
            FinancialConnection.user_id == user_id,
            FinancialConnection.status == "active",
            Transaction.occurred_at <= _as_utc(as_of),
        )
    )
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    rows = list(
        db.scalars(
            stmt.order_by(Transaction.occurred_at.desc(), Transaction.id.desc()).limit(
                _MAX_HISTORY_ROWS
            )
        ).all()
    )
    rows.reverse()
    return [_to_txn_record(r) for r in rows]


def _serialize_analysis(
    db: Session, analysis: TransactionAnomalyAnalysis
) -> AnomalyAnalysisResponse:
    indicators = list(
        db.scalars(
            select(TransactionAnomalyIndicator)
            .where(TransactionAnomalyIndicator.analysis_id == analysis.id)
            .order_by(TransactionAnomalyIndicator.weight.desc())
        ).all()
    )
    return AnomalyAnalysisResponse(
        id=analysis.id,
        user_id=analysis.user_id,
        account_id=analysis.account_id,
        transaction_id=analysis.transaction_id,
        baseline_id=analysis.baseline_id,
        status=analysis.status,  # type: ignore[arg-type]
        anomaly_score=analysis.anomaly_score,
        confidence_level=analysis.confidence_level,
        baseline_quality=analysis.baseline_quality,  # type: ignore[arg-type]
        detection_method=analysis.detection_method,
        model_version=analysis.model_version,
        baseline_version=analysis.baseline_version,
        summary_explanation=analysis.summary_explanation,
        limitations=list(analysis.limitations or []),
        indicators=[AnomalyIndicatorResponse.model_validate(i) for i in indicators],
        created_at=analysis.created_at,
    )


def analyze_transaction_anomaly(
    db: Session,
    *,
    user: User,
    transaction_id: uuid.UUID,
    scope: str = "account",
    refresh_baseline: bool = True,
) -> AnomalyAnalysisResponse:
    """Run Model 2 behavioral anomaly detection on a canonical CONNECT transaction."""
    row = db.execute(
        select(Transaction, BankAccount, FinancialConnection, User)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .join(User, FinancialConnection.user_id == User.id)
        .where(Transaction.id == transaction_id)
    ).first()
    if row is None:
        raise ArthaError(
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
            status_code=404,
        )

    txn, account, conn, owner_user = row
    enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))
    _enforce_connection_consent(db, owner_user=owner_user, connection=conn)

    scope_account_id = account.id if scope == "account" else None
    target_rec = _to_txn_record(txn)
    prior_records = _load_causal_user_transactions(
        db,
        user_id=owner_user.id,
        account_id=scope_account_id,
        as_of=txn.occurred_at,
    )

    snapshot = compute_baseline_snapshot(
        prior_records,
        as_of=txn.occurred_at,
        exclude_transaction_id=txn.id,
        window_days=DEFAULT_WINDOW_DAYS,
    )

    baseline_record: UserTransactionBaseline | None = None
    if refresh_baseline:
        baseline_record = upsert_user_baseline(
            db,
            user_id=owner_user.id,
            scope_account_id=scope_account_id,
            snapshot=snapshot,
            computed_at=txn.occurred_at,
        )
    else:
        baseline_record = get_user_baseline_record(
            db, user_id=owner_user.id, scope_account_id=scope_account_id
        )

    ctx = extract_anomaly_features(target_rec, prior_records, snapshot)
    result = detect_transaction_anomalies(target_rec, ctx)
    summary = build_anomaly_summary(result)

    analysis = TransactionAnomalyAnalysis(
        user_id=owner_user.id,
        account_id=account.id,
        transaction_id=txn.id,
        baseline_id=baseline_record.id if baseline_record else None,
        status=result.status,
        anomaly_score=result.anomaly_score,
        confidence_level=result.confidence_level,
        baseline_quality=result.baseline_quality,
        detection_method=result.detection_method,
        model_version=result.model_version,
        baseline_version=BASELINE_VERSION,
        summary_explanation=summary,
        limitations=result.limitations,
        feature_snapshot=ctx.to_snapshot_dict(),
    )
    db.add(analysis)
    db.flush()

    for ind in result.indicators:
        db.add(
            TransactionAnomalyIndicator(
                analysis_id=analysis.id,
                indicator_code=ind.indicator_code,
                category=ind.category,
                severity=ind.severity,
                title=ind.title,
                explanation=ind.explanation,
                evidence_json=ind.evidence_json,
                weight=ind.weight,
            )
        )

    record_audit_event(
        db,
        actor_id=user.id,
        action="anomaly.analyzed",
        resource_type="transaction_anomaly_analysis",
        resource_id=str(analysis.id),
        metadata={"status": analysis.status, "baseline_quality": analysis.baseline_quality},
    )
    db.commit()
    db.refresh(analysis)
    return _serialize_analysis(db, analysis)


def refresh_user_baseline(
    db: Session,
    *,
    user: User,
    account_id: uuid.UUID | None = None,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> UserTransactionBaseline:
    """Recompute and persist the user-wide or account-specific behavioral baseline."""
    if account_id is not None:
        acc_row = db.execute(
            select(BankAccount, FinancialConnection)
            .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
            .where(BankAccount.id == account_id)
        ).first()
        if acc_row is None:
            raise ArthaError(
                code="ACCOUNT_NOT_FOUND",
                message="Bank account not found.",
                status_code=404,
            )
        _, conn = acc_row
        enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))
        target_user_id = conn.user_id
    else:
        target_user_id = user.id

    now = datetime.now(UTC)
    prior_records = _load_causal_user_transactions(
        db,
        user_id=target_user_id,
        account_id=account_id,
        as_of=now,
    )
    snapshot = compute_baseline_snapshot(
        prior_records,
        as_of=now,
        window_days=window_days,
    )
    baseline = upsert_user_baseline(
        db,
        user_id=target_user_id,
        scope_account_id=account_id,
        snapshot=snapshot,
        computed_at=now,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action="anomaly.baseline_refreshed",
        resource_type="user_transaction_baseline",
        resource_id=str(baseline.id),
        metadata={"baseline_status": baseline.baseline_status, "sample_count": baseline.sample_count},
    )
    db.commit()
    db.refresh(baseline)
    return baseline


def get_or_build_user_baseline(
    db: Session,
    *,
    user: User,
    account_id: uuid.UUID | None = None,
) -> UserTransactionBaseline:
    if account_id is not None:
        acc_row = db.execute(
            select(BankAccount, FinancialConnection)
            .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
            .where(BankAccount.id == account_id)
        ).first()
        if acc_row is None:
            raise ArthaError(
                code="ACCOUNT_NOT_FOUND",
                message="Bank account not found.",
                status_code=404,
            )
        _, conn = acc_row
        enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))
        target_user_id = conn.user_id
    else:
        target_user_id = user.id

    existing = get_user_baseline_record(
        db, user_id=target_user_id, scope_account_id=account_id
    )
    if existing is not None:
        return existing
    return refresh_user_baseline(db, user=user, account_id=account_id)


def list_anomaly_history(
    db: Session,
    *,
    user: User,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AnomalyAnalysisResponse], int]:
    stmt = select(TransactionAnomalyAnalysis)
    count_stmt = select(func.count(TransactionAnomalyAnalysis.id))
    if user.role.lower() not in {"analyst", "admin"}:
        stmt = stmt.where(TransactionAnomalyAnalysis.user_id == user.id)
        count_stmt = count_stmt.where(TransactionAnomalyAnalysis.user_id == user.id)

    total = int(db.scalar(count_stmt) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(TransactionAnomalyAnalysis.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return [_serialize_analysis(db, row) for row in rows], total


def get_anomaly_detail(
    db: Session,
    *,
    user: User,
    analysis_id: uuid.UUID,
) -> AnomalyAnalysisResponse:
    analysis = db.get(TransactionAnomalyAnalysis, analysis_id)
    if analysis is None:
        raise ArthaError(
            code="ANOMALY_ANALYSIS_NOT_FOUND",
            message="Transaction anomaly analysis not found.",
            status_code=404,
        )
    enforce_ownership(analysis.user_id, user, allow_roles=("analyst", "admin"))
    return _serialize_analysis(db, analysis)


def submit_anomaly_feedback(
    db: Session,
    *,
    user: User,
    analysis_id: uuid.UUID,
    payload: AnomalyFeedbackRequest,
) -> TransactionAnomalyFeedback:
    analysis = db.get(TransactionAnomalyAnalysis, analysis_id)
    if analysis is None:
        raise ArthaError(
            code="ANOMALY_ANALYSIS_NOT_FOUND",
            message="Transaction anomaly analysis not found.",
            status_code=404,
        )
    enforce_ownership(analysis.user_id, user, allow_roles=("analyst", "admin"))

    fb = TransactionAnomalyFeedback(
        analysis_id=analysis.id,
        user_id=user.id,
        verdict=payload.verdict,
        notes_redacted=payload.notes.strip() if payload.notes else None,
    )
    db.add(fb)
    record_audit_event(
        db,
        actor_id=user.id,
        action="anomaly.feedback_submitted",
        resource_type="transaction_anomaly_analysis",
        resource_id=str(analysis.id),
        metadata={"verdict": payload.verdict},
    )
    db.commit()
    db.refresh(fb)
    return fb
