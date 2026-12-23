"""Security, lifecycle, parallel-edge, and bounded-stress tests for ARTHA TRACE."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from intelligence.trace_graph import (
    MAX_CYCLES_LIMIT,
    MAX_HOPS_LIMIT,
    MAX_PATHS_LIMIT,
    GraphNode,
    GraphTxnEdge,
    build_networkx_graph,
    find_bounded_cycles,
    trace_money_paths,
)
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import RiskAssessment, TraceEntity, TraceRelationship
from app.modules.artha_trace import service as trace_service


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_disconnect_removes_stale_entities_and_failed_rebuild_rolls_back(
    client: TestClient, test_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _reg_login(client, "tr_sec_life@example.test")
    c1 = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
    c2 = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
    con1 = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": c1["id"],
            "purpose": "Trace",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    con2 = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": c2["id"],
            "purpose": "Trace",
            "scope": {"transactions": "ingest"},
        },
    ).json()

    csv1 = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T09:00:00+05:30,1000.00,debit,UPI,active_cp@okaxis,TX_ACT_1\n"
    )
    csv2 = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T09:05:00+05:30,2000.00,debit,UPI,stale_cp@okaxis,TX_STALE_1\n"
    )

    client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": c1["id"], "consent_id": con1["id"], "commit": "true"},
        files={"file": ("c1.csv", csv1, "text/csv")},
    )
    client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": c2["id"], "consent_id": con2["id"], "commit": "true"},
        files={"file": ("c2.csv", csv2, "text/csv")},
    )

    b1 = client.post("/v1/trace/graph/build", headers=headers).json()
    assert b1["node_count"] == 4
    assert len(client.get("/v1/trace/entities/search?q=stale_cp", headers=headers).json()) == 1

    # Disconnect c2 and rebuild -> stale_cp and c2 account entity must be removed
    client.delete(f"/v1/connections/{c2['id']}", headers=headers)
    b2 = client.post("/v1/trace/graph/build", headers=headers).json()
    assert b2["node_count"] == 2
    assert len(client.get("/v1/trace/entities/search?q=stale_cp", headers=headers).json()) == 0
    assert len(client.get("/v1/trace/graph/nodes", headers=headers).json()) == 2

    # Simulated DB failure during rebuild preserves previous valid graph state
    def _fail_refs(*args, **kwargs):
        raise SQLAlchemyError("Simulated DB failure")

    monkeypatch.setattr(trace_service, "_load_sentinel_refs_by_txn", _fail_refs)
    fail_resp = client.post("/v1/trace/graph/build", headers=headers)
    assert fail_resp.status_code == 500
    assert fail_resp.json()["error"]["code"] == "GRAPH_BUILD_FAILED"

    with Session(test_engine) as session:
        assert len(session.scalars(select(TraceEntity)).all()) == 2
        assert len(session.scalars(select(TraceRelationship)).all()) == 1


def test_parallel_edges_date_amount_filters_and_stress_bounds() -> None:
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    nodes = [
        GraphNode(f"N{i}", "account" if i % 2 == 0 else "counterparty", f"k:{i}", f"N{i}", "confirmed", Decimal("1.00"))
        for i in range(15)
    ]
    edges: list[GraphTxnEdge] = []
    # Parallel edges between N0 and N1
    edges.append(GraphTxnEdge("p1", "N0", "N1", "TRANSFERRED_TO", 10_000, "debit", "UPI", t0, "csv"))
    edges.append(
        GraphTxnEdge(
            "p2", "N0", "N1", "TRANSFERRED_TO", 20_000, "debit", "IMPS", t0 + timedelta(minutes=1), "csv"
        )
    )
    # Dense fanout within bounds
    for i in range(1, 14):
        edges.append(
            GraphTxnEdge(
                f"f_{i}",
                "N1",
                f"N{i + 1}",
                "TRANSFERRED_TO",
                5_000 * i,
                "debit",
                "UPI",
                t0 + timedelta(minutes=2 + i),
                "csv",
            )
        )
        # Back-edge to N0 to create multiple cycles
        edges.append(
            GraphTxnEdge(
                f"b_{i}",
                f"N{i + 1}",
                "N0",
                "TRANSFERRED_TO",
                3_000 * i,
                "debit",
                "UPI",
                t0 + timedelta(minutes=20 + i),
                "csv",
            )
        )

    g = build_networkx_graph(nodes, edges)

    # Parallel edges produce distinct 1-hop paths with exact individual amounts
    one_hop = trace_money_paths(g, start_entity_id="N0", mode="forward", max_hops=1)
    assert len(one_hop) == 2
    assert sorted(p["total_amount_minor"] for p in one_hop) == [10_000, 20_000]

    # Requesting excessive hops/paths is capped safely at MAX_HOPS_LIMIT / MAX_PATHS_LIMIT
    capped = trace_money_paths(g, start_entity_id="N0", mode="forward", max_hops=99, max_paths=500)
    assert len(capped) <= MAX_PATHS_LIMIT
    assert all(p["hops"] <= MAX_HOPS_LIMIT for p in capped)

    # Amount filter
    high_only = trace_money_paths(
        g, start_entity_id="N0", mode="forward", max_hops=1, min_amount_minor=15_000
    )
    assert len(high_only) == 1
    assert high_only[0]["total_amount_minor"] == 20_000

    # Bounded cycles respect MAX_CYCLES_LIMIT
    cycles = find_bounded_cycles(g, max_length=4, max_cycles=100)
    assert len(cycles) <= MAX_CYCLES_LIMIT


def test_query_enum_validation_range_validation_and_sentinel_immutability(
    client: TestClient, test_engine
) -> None:
    headers = _reg_login(client, "tr_val@example.test")
    conn = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn["id"],
            "purpose": "Trace",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    csv_data = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T10:00:00+05:30,60000.00,debit,UPI,peer@okaxis,TX_IMM_1\n"
    )
    client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("imm.csv", csv_data, "text/csv")},
    )
    txn_id = client.get("/v1/transactions", headers=headers).json()["items"][0]["id"]
    assess = client.post("/v1/risk/assess", headers=headers, json={"transaction_id": txn_id}).json()

    client.post("/v1/trace/graph/build", headers=headers)

    # Unsupported entity_type or relationship_type rejected (422)
    assert client.get("/v1/trace/graph/nodes?entity_type=fake_type", headers=headers).status_code == 422
    assert (
        client.get("/v1/trace/graph/edges?relationship_type=OWNED_BY_HACKER", headers=headers).status_code
        == 422
    )

    # Inverted amount/date range rejected (422)
    assert (
        client.post(
            "/v1/trace/forward",
            headers=headers,
            json={"entity_id": str(uuid.uuid4()), "min_amount_minor": 500, "max_amount_minor": 100},
        ).status_code
        == 422
    )

    # SENTINEL assessment remains unmodified after TRACE build & evidence queries
    client.get(f"/v1/trace/evidence/{txn_id}", headers=headers)
    with Session(test_engine) as session:
        rec = session.get(RiskAssessment, uuid.UUID(assess["id"]))
        assert rec is not None
        assert str(rec.score) == assess["score"]
        assert rec.model_version == assess["model_version"]
        assert rec.rule_version == assess["rule_version"]
