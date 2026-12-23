"""FastAPI router for ARTHA TRACE (/v1/trace/*)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user
from app.modules.artha_trace.schemas import (
    ConnectedComponentsResponse,
    GraphBuildResponse,
    InvestigationEvidenceResponse,
    MoneyTraceRequest,
    MoneyTraceResponse,
    NetworkAnalysisResponse,
    TraceEntityResponse,
    TraceRelationshipResponse,
)
from app.modules.artha_trace.service import (
    build_user_graph,
    get_entity_relationships,
    get_investigation_evidence,
    get_latest_graph_build,
    list_graph_edges,
    list_graph_nodes,
    run_connected_components,
    run_money_trace,
    run_network_clusters,
    search_entities,
)

trace_router = APIRouter(prefix="/trace", tags=["ARTHA TRACE - Relationship & Money Trail"])


@trace_router.post(
    "/graph/build",
    response_model=GraphBuildResponse,
    status_code=status.HTTP_201_CREATED,
)
def build_graph(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GraphBuildResponse:
    return GraphBuildResponse.model_validate(build_user_graph(db, user=current_user))


@trace_router.get("/graph", response_model=GraphBuildResponse)
def get_graph_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GraphBuildResponse:
    return GraphBuildResponse.model_validate(get_latest_graph_build(db, user=current_user))


@trace_router.get("/graph/nodes", response_model=list[TraceEntityResponse])
def get_graph_nodes(
    entity_type: Literal[
        "account", "counterparty", "beneficiary", "merchant", "transaction", "connection"
    ]
    | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TraceEntityResponse]:
    nodes = list_graph_nodes(
        db, user=current_user, entity_type=entity_type, limit=limit, offset=offset
    )
    return [TraceEntityResponse.model_validate(n) for n in nodes]


@trace_router.get("/graph/edges", response_model=list[TraceRelationshipResponse])
def get_graph_edges(
    relationship_type: Literal[
        "TRANSFERRED_TO",
        "RECEIVED_FROM",
        "SHARES_COUNTERPARTY",
        "ASSOCIATED_WITH",
        "LINKED_TO_TRANSACTION",
    ]
    | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TraceRelationshipResponse]:
    edges = list_graph_edges(
        db, user=current_user, relationship_type=relationship_type, limit=limit, offset=offset
    )
    return [TraceRelationshipResponse.model_validate(e) for e in edges]


@trace_router.get("/entities/search", response_model=list[TraceEntityResponse])
def search_trace_entities(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TraceEntityResponse]:
    return [
        TraceEntityResponse.model_validate(e)
        for e in search_entities(db, user=current_user, query=q, limit=limit)
    ]


@trace_router.get(
    "/entities/{entity_id}/relationships", response_model=list[TraceRelationshipResponse]
)
def get_trace_entity_relationships(
    entity_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TraceRelationshipResponse]:
    return [
        TraceRelationshipResponse.model_validate(r)
        for r in get_entity_relationships(db, user=current_user, entity_id=entity_id)
    ]


@trace_router.post("/forward", response_model=MoneyTraceResponse)
def trace_forward(
    payload: MoneyTraceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MoneyTraceResponse:
    paths = run_money_trace(db, user=current_user, mode="forward", payload=payload)
    return MoneyTraceResponse(
        mode="forward",
        start_entity_id=payload.entity_id,
        max_hops=payload.max_hops,
        path_count=len(paths),
        paths=paths,
    )


@trace_router.post("/backward", response_model=MoneyTraceResponse)
def trace_backward(
    payload: MoneyTraceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MoneyTraceResponse:
    paths = run_money_trace(db, user=current_user, mode="backward", payload=payload)
    return MoneyTraceResponse(
        mode="backward",
        start_entity_id=payload.entity_id,
        max_hops=payload.max_hops,
        path_count=len(paths),
        paths=paths,
    )


@trace_router.get("/analysis/clusters", response_model=NetworkAnalysisResponse)
def get_suspicious_clusters(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NetworkAnalysisResponse:
    res = run_network_clusters(db, user=current_user)
    return NetworkAnalysisResponse(
        graph_version=str(res["graph_version"]),
        shared_counterparties=res["shared_counterparties"],  # type: ignore[arg-type]
        high_connectivity_entities=res["high_connectivity_entities"],  # type: ignore[arg-type]
        potential_pass_through_accounts=res["potential_pass_through_accounts"],  # type: ignore[arg-type]
        bounded_cycles=res["bounded_cycles"],  # type: ignore[arg-type]
        sentinel_correlated_relationships=[
            TraceRelationshipResponse.model_validate(r)
            for r in res["sentinel_correlated_relationships"]  # type: ignore[attr-defined]
        ],
    )


@trace_router.get("/analysis/components", response_model=ConnectedComponentsResponse)
def get_components(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectedComponentsResponse:
    res = run_connected_components(db, user=current_user)
    return ConnectedComponentsResponse(**res)  # type: ignore[arg-type]


@trace_router.get("/evidence/{transaction_id}", response_model=InvestigationEvidenceResponse)
def get_txn_evidence(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvestigationEvidenceResponse:
    res = get_investigation_evidence(db, user=current_user, transaction_id=transaction_id)
    return InvestigationEvidenceResponse(
        transaction_id=res["transaction_id"],  # type: ignore[arg-type]
        account_id=res["account_id"],  # type: ignore[arg-type]
        amount_minor=res["amount_minor"],  # type: ignore[arg-type]
        currency=res["currency"],  # type: ignore[arg-type]
        direction=res["direction"],  # type: ignore[arg-type]
        transaction_type=res["transaction_type"],  # type: ignore[arg-type]
        counterparty=res["counterparty"],  # type: ignore[arg-type]
        occurred_at=res["occurred_at"],  # type: ignore[arg-type]
        source=res["source"],  # type: ignore[arg-type]
        linked_entities=[
            TraceEntityResponse.model_validate(e)
            for e in res["linked_entities"]  # type: ignore[attr-defined]
        ],
        sentinel_assessments=res["sentinel_assessments"],  # type: ignore[arg-type]
    )
