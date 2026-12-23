"""Service layer for ARTHA TRACE: entity resolution, graph builds, tracing, and network analysis."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import status
from intelligence.trace_graph import (
    GRAPH_VERSION,
    GraphNode,
    GraphTxnEdge,
    build_networkx_graph,
    classify_counterparty_resolution,
    find_bounded_cycles,
    find_connected_components,
    find_high_connectivity_entities,
    find_potential_pass_through_accounts,
    find_shared_counterparties,
    trace_money_paths,
)
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models import (
    BankAccount,
    FinancialConnection,
    RiskAssessment,
    TraceEntity,
    TraceEntityEvidence,
    TraceGraphBuild,
    TraceRelationship,
    Transaction,
    User,
)
from app.modules.artha_guard.audit import record_audit_event
from app.modules.artha_guard.dependencies import enforce_ownership
from app.modules.artha_trace.schemas import MoneyTraceRequest

MAX_TXNS_PER_BUILD = 10_000


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _upsert_entity(
    db: Session,
    *,
    user_id: uuid.UUID,
    entity_type: str,
    canonical_key: str,
    display_label: str,
    resolution_kind: str,
    confidence: Decimal,
    rationale: str,
    source_ref: str,
    account_id: uuid.UUID | None = None,
    connection_id: uuid.UUID | None = None,
    cache: dict[tuple[str, str], TraceEntity],
) -> TraceEntity:
    key = (entity_type, canonical_key)
    if key in cache:
        return cache[key]

    existing = db.scalar(
        select(TraceEntity).where(
            TraceEntity.user_id == user_id,
            TraceEntity.entity_type == entity_type,
            TraceEntity.canonical_key == canonical_key,
        )
    )
    if existing is not None:
        existing.updated_at = datetime.now(UTC)
        cache[key] = existing
        return existing

    entity = TraceEntity(
        user_id=user_id,
        entity_type=entity_type,
        canonical_key=canonical_key,
        display_label=display_label[:160],
        resolution_kind=resolution_kind,
        confidence=confidence,
        rationale=rationale,
        source_ref=source_ref[:128],
        account_id=account_id,
        connection_id=connection_id,
    )
    db.add(entity)
    db.flush()
    cache[key] = entity
    return entity


def _upsert_entity_evidence(
    db: Session,
    *,
    entity_id: uuid.UUID,
    transaction_id: uuid.UUID,
    evidence_role: str,
    seen: set[tuple[uuid.UUID, uuid.UUID, str]],
) -> None:
    key = (entity_id, transaction_id, evidence_role)
    if key in seen:
        return
    exists = db.scalar(
        select(TraceEntityEvidence.id).where(
            TraceEntityEvidence.entity_id == entity_id,
            TraceEntityEvidence.transaction_id == transaction_id,
            TraceEntityEvidence.evidence_role == evidence_role,
        )
    )
    if exists is None:
        db.add(
            TraceEntityEvidence(
                entity_id=entity_id,
                transaction_id=transaction_id,
                evidence_role=evidence_role,
            )
        )
    seen.add(key)


def _load_authorized_transactions(
    db: Session, *, user_id: uuid.UUID
) -> list[tuple[Transaction, BankAccount, FinancialConnection]]:
    rows = db.execute(
        select(Transaction, BankAccount, FinancialConnection)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(
            FinancialConnection.user_id == user_id,
            FinancialConnection.status == "active",
        )
        .order_by(Transaction.occurred_at.asc())
        .limit(MAX_TXNS_PER_BUILD)
    ).all()
    return [(r[0], r[1], r[2]) for r in rows]


def _load_sentinel_refs_by_txn(
    db: Session, *, user_id: uuid.UUID, txn_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, object]]]:
    if not txn_ids:
        return {}
    rows = list(
        db.scalars(
            select(RiskAssessment)
            .where(
                RiskAssessment.user_id == user_id,
                RiskAssessment.transaction_id.in_(txn_ids),
            )
            .order_by(RiskAssessment.assessed_at.desc())
        ).all()
    )
    by_txn: dict[uuid.UUID, list[dict[str, object]]] = {}
    for a in rows:
        by_txn.setdefault(a.transaction_id, []).append(
            {
                "assessment_id": str(a.id),
                "score": str(a.score),
                "risk_level": a.risk_level,
                "score_type": a.score_type,
                "model_version": a.model_version,
                "rule_version": a.rule_version,
                "engine_version": a.engine_version,
            }
        )
    return by_txn


def build_user_graph(db: Session, *, user: User) -> TraceGraphBuild:
    """Incrementally build or refresh the user-scoped financial relationship graph."""
    try:
        rows = _load_authorized_transactions(db, user_id=user.id)
        txn_ids = [t.id for t, _, _ in rows]
        sentinel_by_txn = _load_sentinel_refs_by_txn(db, user_id=user.id, txn_ids=txn_ids)

        entity_cache: dict[tuple[str, str], TraceEntity] = {}
        evidence_seen: set[tuple[uuid.UUID, uuid.UUID, str]] = set()
        rel_agg: dict[tuple[uuid.UUID, uuid.UUID, str], dict[str, object]] = {}

        for txn, account, conn in rows:
            if txn.direction not in {"debit", "credit"}:
                continue

            acct_entity = _upsert_entity(
                db,
                user_id=user.id,
                entity_type="account",
                canonical_key=f"acct:{account.id}",
                display_label=account.account_token,
                resolution_kind="confirmed",
                confidence=Decimal("1.00"),
                rationale="Confirmed bank account token from authorized connection.",
                source_ref=f"connection:{conn.id}",
                account_id=account.id,
                connection_id=conn.id,
                cache=entity_cache,
            )
            _upsert_entity_evidence(
                db,
                entity_id=acct_entity.id,
                transaction_id=txn.id,
                evidence_role="account_participant",
                seen=evidence_seen,
            )

            # Resolve counterparty / merchant entity
            cp_entity: TraceEntity | None = None
            if txn.merchant_name:
                canon_key, res_kind, conf, rat = classify_counterparty_resolution(txn.merchant_name)
                cp_entity = _upsert_entity(
                    db,
                    user_id=user.id,
                    entity_type="merchant",
                    canonical_key=f"merchant:{canon_key}",
                    display_label=txn.merchant_name,
                    resolution_kind=res_kind,
                    confidence=conf,
                    rationale=rat,
                    source_ref=txn.source,
                    cache=entity_cache,
                )
            elif txn.counterparty:
                canon_key, res_kind, conf, rat = classify_counterparty_resolution(txn.counterparty)
                cp_entity = _upsert_entity(
                    db,
                    user_id=user.id,
                    entity_type="counterparty",
                    canonical_key=f"cp:{canon_key}",
                    display_label=txn.counterparty,
                    resolution_kind=res_kind,
                    confidence=conf,
                    rationale=rat,
                    source_ref=txn.source,
                    cache=entity_cache,
                )

            if cp_entity is not None:
                _upsert_entity_evidence(
                    db,
                    entity_id=cp_entity.id,
                    transaction_id=txn.id,
                    evidence_role="counterparty_participant",
                    seen=evidence_seen,
                )

                if txn.direction == "debit":
                    src_id, tgt_id, rel_type = acct_entity.id, cp_entity.id, "TRANSFERRED_TO"
                else:
                    src_id, tgt_id, rel_type = cp_entity.id, acct_entity.id, "RECEIVED_FROM"

                rkey = (src_id, tgt_id, rel_type)
                ts = _as_utc(txn.occurred_at)
                if rkey not in rel_agg:
                    rel_agg[rkey] = {
                        "count": 0,
                        "amount_minor": 0,
                        "first_ts": ts,
                        "last_ts": ts,
                        "provenance": txn.source,
                        "confidence": cp_entity.confidence,
                        "txn_ids": [],
                        "assessments": [],
                    }
                agg = rel_agg[rkey]
                agg["count"] = int(agg["count"]) + 1
                agg["amount_minor"] = int(agg["amount_minor"]) + txn.amount_minor
                agg["first_ts"] = min(agg["first_ts"], ts)
                agg["last_ts"] = max(agg["last_ts"], ts)
                txn_list: list[str] = agg["txn_ids"]  # type: ignore[assignment]
                if str(txn.id) not in txn_list:
                    txn_list.append(str(txn.id))
                if txn.id in sentinel_by_txn:
                    ass_list: list[dict[str, object]] = agg["assessments"]  # type: ignore[assignment]
                    ass_list.extend(sentinel_by_txn[txn.id])

        # Refresh relationships cleanly for active authorized connections
        db.execute(delete(TraceRelationship).where(TraceRelationship.user_id == user.id))
        db.flush()

        # Remove stale entities & entity evidence from disconnected/deleted connections
        active_entity_ids = [e.id for e in entity_cache.values()]
        stale_entity_ids = list(
            db.scalars(
                select(TraceEntity.id).where(
                    TraceEntity.user_id == user.id,
                    TraceEntity.id.notin_(active_entity_ids)
                    if active_entity_ids
                    else True,
                )
            ).all()
        )
        if stale_entity_ids:
            db.execute(
                delete(TraceEntityEvidence).where(
                    TraceEntityEvidence.entity_id.in_(stale_entity_ids)
                )
            )
            db.execute(delete(TraceEntity).where(TraceEntity.id.in_(stale_entity_ids)))
            db.flush()

        for (src_id, tgt_id, rel_type), agg in rel_agg.items():
            db.add(
                TraceRelationship(
                    user_id=user.id,
                    source_entity_id=src_id,
                    target_entity_id=tgt_id,
                    relationship_type=rel_type,
                    transaction_count=int(agg["count"]),
                    total_amount_minor=int(agg["amount_minor"]),
                    first_observed_at=agg["first_ts"],  # type: ignore[arg-type]
                    last_observed_at=agg["last_ts"],  # type: ignore[arg-type]
                    source_provenance=str(agg["provenance"]),
                    confidence=agg["confidence"],  # type: ignore[arg-type]
                    supporting_transaction_ids=agg["txn_ids"],  # type: ignore[arg-type]
                    assessment_refs=agg["assessments"],  # type: ignore[arg-type]
                )
            )

        node_count = len(entity_cache)
        edge_count = len(rel_agg)
        last_txn_at = max((_as_utc(t.occurred_at) for t, _, _ in rows), default=None)

        build = TraceGraphBuild(
            user_id=user.id,
            graph_version=GRAPH_VERSION,
            status="completed",
            node_count=node_count,
            edge_count=edge_count,
            transaction_count=len(rows),
            last_transaction_at=last_txn_at,
            metadata_json={"incremental": True, "active_connections_only": True},
        )
        db.add(build)
        record_audit_event(
            db,
            actor_id=user.id,
            action="trace.graph_built",
            resource_type="trace_graph_build",
            resource_id=str(build.id),
            metadata={"nodes": node_count, "edges": edge_count, "transactions": len(rows)},
        )
        db.commit()
        db.refresh(build)
        return build
    except SQLAlchemyError as exc:
        db.rollback()
        raise ArthaError(
            code="GRAPH_BUILD_FAILED",
            message="Graph build failed due to a database error; previous graph state preserved.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def _build_runtime_graph(db: Session, *, user_id: uuid.UUID):
    """Build an in-memory NetworkX MultiDiGraph from persisted user entities and active txns."""
    entities = list(db.scalars(select(TraceEntity).where(TraceEntity.user_id == user_id)).all())
    nodes = [
        GraphNode(
            entity_id=str(e.id),
            entity_type=e.entity_type,
            canonical_key=e.canonical_key,
            display_label=e.display_label,
            resolution_kind=e.resolution_kind,
            confidence=e.confidence,
        )
        for e in entities
    ]
    by_key = {(e.entity_type, e.canonical_key): str(e.id) for e in entities}

    rows = _load_authorized_transactions(db, user_id=user_id)
    edges: list[GraphTxnEdge] = []
    for txn, account, _ in rows:
        acct_eid = by_key.get(("account", f"acct:{account.id}"))
        if not acct_eid:
            continue
        cp_eid = None
        if txn.merchant_name:
            canon_key, _, _, _ = classify_counterparty_resolution(txn.merchant_name)
            cp_eid = by_key.get(("merchant", f"merchant:{canon_key}"))
        elif txn.counterparty:
            canon_key, _, _, _ = classify_counterparty_resolution(txn.counterparty)
            cp_eid = by_key.get(("counterparty", f"cp:{canon_key}"))
        if not cp_eid:
            continue

        if txn.direction == "debit":
            src_id, tgt_id, rel_type = acct_eid, cp_eid, "TRANSFERRED_TO"
        elif txn.direction == "credit":
            src_id, tgt_id, rel_type = cp_eid, acct_eid, "RECEIVED_FROM"
        else:
            continue

        edges.append(
            GraphTxnEdge(
                transaction_id=str(txn.id),
                source_entity_id=src_id,
                target_entity_id=tgt_id,
                relationship_type=rel_type,
                amount_minor=txn.amount_minor,
                direction=txn.direction,
                transaction_type=txn.transaction_type,
                occurred_at=txn.occurred_at,
                source_provenance=txn.source,
            )
        )

    return build_networkx_graph(nodes, edges), edges


def get_latest_graph_build(db: Session, *, user: User) -> TraceGraphBuild:
    build = db.scalar(
        select(TraceGraphBuild)
        .where(TraceGraphBuild.user_id == user.id)
        .order_by(TraceGraphBuild.built_at.desc())
    )
    if build is None:
        raise ArthaError(
            code="GRAPH_NOT_BUILT",
            message="No financial relationship graph has been built for this account yet.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return build


def list_graph_nodes(
    db: Session, *, user: User, entity_type: str | None = None, limit: int = 50, offset: int = 0
) -> list[TraceEntity]:
    stmt = select(TraceEntity).where(TraceEntity.user_id == user.id)
    if entity_type:
        stmt = stmt.where(TraceEntity.entity_type == entity_type)
    stmt = stmt.order_by(TraceEntity.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def list_graph_edges(
    db: Session,
    *,
    user: User,
    relationship_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TraceRelationship]:
    stmt = select(TraceRelationship).where(TraceRelationship.user_id == user.id)
    if relationship_type:
        stmt = stmt.where(TraceRelationship.relationship_type == relationship_type)
    stmt = stmt.order_by(TraceRelationship.last_observed_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def search_entities(db: Session, *, user: User, query: str, limit: int = 25) -> list[TraceEntity]:
    cleaned = query.strip().lower()
    stmt = (
        select(TraceEntity)
        .where(
            TraceEntity.user_id == user.id,
            TraceEntity.canonical_key.contains(cleaned),
        )
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_entity_relationships(
    db: Session, *, user: User, entity_id: uuid.UUID
) -> list[TraceRelationship]:
    entity = db.get(TraceEntity, entity_id)
    if entity is None:
        raise ArthaError(
            code="ENTITY_NOT_FOUND",
            message="Trace entity not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(entity.user_id, user, allow_roles=("analyst", "admin"))
    stmt = select(TraceRelationship).where(
        TraceRelationship.user_id == entity.user_id,
        (TraceRelationship.source_entity_id == entity.id)
        | (TraceRelationship.target_entity_id == entity.id),
    )
    return list(db.scalars(stmt).all())


def run_money_trace(
    db: Session, *, user: User, mode: str, payload: MoneyTraceRequest
) -> list[dict[str, object]]:
    entity = db.get(TraceEntity, payload.entity_id)
    if entity is None:
        raise ArthaError(
            code="ENTITY_NOT_FOUND",
            message="Trace entity not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    enforce_ownership(entity.user_id, user, allow_roles=("analyst", "admin"))

    graph, _ = _build_runtime_graph(db, user_id=entity.user_id)
    paths = trace_money_paths(
        graph,
        start_entity_id=str(entity.id),
        mode=mode,
        max_hops=payload.max_hops,
        from_ts=payload.from_ts,
        to_ts=payload.to_ts,
        min_amount_minor=payload.min_amount_minor,
        max_amount_minor=payload.max_amount_minor,
        exclude_types=set(payload.exclude_types),
        max_paths=payload.max_paths,
    )
    record_audit_event(
        db,
        actor_id=user.id,
        action=f"trace.{mode}_traced",
        resource_type="trace_entity",
        resource_id=str(entity.id),
        metadata={"max_hops": payload.max_hops, "path_count": len(paths)},
    )
    db.commit()
    return paths


def run_network_clusters(db: Session, *, user: User) -> dict[str, object]:
    graph, edges = _build_runtime_graph(db, user_id=user.id)
    rels = list(
        db.scalars(select(TraceRelationship).where(TraceRelationship.user_id == user.id)).all()
    )
    correlated = [r for r in rels if r.assessment_refs]

    return {
        "graph_version": GRAPH_VERSION,
        "shared_counterparties": find_shared_counterparties(graph),
        "high_connectivity_entities": find_high_connectivity_entities(graph),
        "potential_pass_through_accounts": find_potential_pass_through_accounts(edges),
        "bounded_cycles": find_bounded_cycles(graph),
        "sentinel_correlated_relationships": correlated,
    }


def run_connected_components(db: Session, *, user: User) -> dict[str, object]:
    graph, _ = _build_runtime_graph(db, user_id=user.id)
    comps = find_connected_components(graph)
    return {
        "graph_version": GRAPH_VERSION,
        "component_count": len(comps),
        "components": comps,
    }


def get_investigation_evidence(
    db: Session, *, user: User, transaction_id: uuid.UUID
) -> dict[str, object]:
    row = db.execute(
        select(Transaction, BankAccount, FinancialConnection)
        .join(BankAccount, Transaction.account_id == BankAccount.id)
        .join(FinancialConnection, BankAccount.connection_id == FinancialConnection.id)
        .where(Transaction.id == transaction_id)
    ).first()
    if row is None:
        raise ArthaError(
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    txn, _, conn = row
    enforce_ownership(conn.user_id, user, allow_roles=("analyst", "admin"))

    linked_entities = list(
        db.scalars(
            select(TraceEntity)
            .join(TraceEntityEvidence, TraceEntity.id == TraceEntityEvidence.entity_id)
            .where(
                TraceEntityEvidence.transaction_id == txn.id,
                TraceEntity.user_id == conn.user_id,
            )
        ).all()
    )
    sentinel_refs = _load_sentinel_refs_by_txn(
        db, user_id=conn.user_id, txn_ids=[txn.id]
    ).get(txn.id, [])

    record_audit_event(
        db,
        actor_id=user.id,
        action="trace.evidence_viewed",
        resource_type="transaction",
        resource_id=str(txn.id),
    )
    db.commit()

    return {
        "transaction_id": txn.id,
        "account_id": txn.account_id,
        "amount_minor": txn.amount_minor,
        "currency": txn.currency,
        "direction": txn.direction,
        "transaction_type": txn.transaction_type,
        "counterparty": txn.counterparty,
        "occurred_at": txn.occurred_at,
        "source": txn.source,
        "linked_entities": linked_entities,
        "sentinel_assessments": sentinel_refs,
    }
