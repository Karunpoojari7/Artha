"""Comprehensive tests for ARTHA TRACE: entity resolution, graph builds, tracing, and security."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from intelligence.trace_graph import (
    GraphNode,
    GraphTxnEdge,
    build_networkx_graph,
    classify_counterparty_resolution,
    find_bounded_cycles,
    find_connected_components,
    find_shared_counterparties,
    normalize_identifier,
    trace_money_paths,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent


def test_entity_normalization_and_non_merging_of_similar_names() -> None:
    assert normalize_identifier("  Rahul@OKAxis ") == "rahul@okaxis"
    assert normalize_identifier("acct 12345678901234") == "acct ****1234"

    k1, r1, c1, _ = classify_counterparty_resolution("rahul@okaxis")
    k2, r2, c2, _ = classify_counterparty_resolution("rahul_kumar@okaxis")
    assert k1 != k2  # Similar names must NOT merge
    assert r1 == "inferred" and r2 == "inferred"
    assert c1 == Decimal("0.75") and c2 == Decimal("0.75")

    k_gen, _, c_gen, rat = classify_counterparty_resolution("UPI")
    assert k_gen == "upi"
    assert c_gen == Decimal("0.30")
    assert "must not be treated as proof" in rat


def test_multi_hop_tracing_cycles_components_and_filters() -> None:
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    nodes = [
        GraphNode("A", "account", "acct:a", "Acct A", "confirmed", Decimal("1.00")),
        GraphNode("B", "counterparty", "cp:b", "CP B", "inferred", Decimal("0.75")),
        GraphNode("C", "account", "acct:c", "Acct C", "confirmed", Decimal("1.00")),
        GraphNode("D", "counterparty", "cp:d", "CP D", "inferred", Decimal("0.75")),
        GraphNode("E", "account", "acct:e", "Acct E", "confirmed", Decimal("1.00")),
    ]
    edges = [
        GraphTxnEdge("tx1", "A", "B", "TRANSFERRED_TO", 100_000, "debit", "UPI", t0, "csv"),
        GraphTxnEdge("tx2", "B", "C", "RECEIVED_FROM", 90_000, "credit", "UPI", t0 + timedelta(minutes=5), "csv"),
        GraphTxnEdge("tx3", "C", "A", "TRANSFERRED_TO", 85_000, "debit", "IMPS", t0 + timedelta(minutes=10), "csv"),
        # Shared counterparty B also connected to E
        GraphTxnEdge("tx4", "E", "B", "TRANSFERRED_TO", 50_000, "debit", "NEFT", t0 + timedelta(minutes=15), "csv"),
        # Separate component node D
        GraphTxnEdge("tx5", "D", "E", "RECEIVED_FROM", 25_000, "credit", "ATM", t0 + timedelta(minutes=20), "csv"),
    ]
    g = build_networkx_graph(nodes, edges)

    # Forward trace from A with max_hops=2
    fwd = trace_money_paths(g, start_entity_id="A", mode="forward", max_hops=2)
    assert any(p["hops"] == 2 and p["ordered_entities"] == ["A", "B", "C"] for p in fwd)
    assert all(p["hops"] <= 2 for p in fwd)

    # Backward trace into C
    bwd = trace_money_paths(g, start_entity_id="C", mode="backward", max_hops=2)
    assert any(p["hops"] == 2 and p["ordered_entities"] == ["C", "B", "A"] for p in bwd)

    # Exclude UPI -> blocks tx1/tx2
    fwd_no_upi = trace_money_paths(
        g, start_entity_id="A", mode="forward", max_hops=3, exclude_types={"UPI"}
    )
    assert fwd_no_upi == []

    # Shared counterparty B (accounts A, C, E)
    shared = find_shared_counterparties(g)
    assert len(shared) == 1
    assert shared[0]["counterparty_entity_id"] == "B"

    # Bounded cycle A -> B -> C -> A
    cycles = find_bounded_cycles(g, max_length=4)
    assert any(c["length"] == 3 for c in cycles)

    # Connected components
    comps = find_connected_components(g)
    assert len(comps) == 1
    assert comps[0]["node_count"] == 5


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_trace_api_build_incremental_sentinel_and_isolation(
    client: TestClient, test_engine
) -> None:
    headers_a = _reg_login(client, "trace_a@example.test")
    headers_b = _reg_login(client, "trace_b@example.test")

    # User A creates 2 CSV connections and ingests transactions with shared counterparty
    c1 = client.post("/v1/connections", headers=headers_a, json={"provider_id": "csv_statement"}).json()
    c2 = client.post("/v1/connections", headers=headers_a, json={"provider_id": "csv_statement"}).json()
    con1 = client.post(
        "/v1/consents",
        headers=headers_a,
        json={
            "provider_id": "csv_statement",
            "connection_id": c1["id"],
            "purpose": "Trace",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    con2 = client.post(
        "/v1/consents",
        headers=headers_a,
        json={
            "provider_id": "csv_statement",
            "connection_id": c2["id"],
            "purpose": "Trace",
            "scope": {"transactions": "ingest"},
        },
    ).json()

    csv_1 = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T08:00:00+05:30,60000.00,credit,IMPS,shared_hub@okaxis,TR_1\n"
        b"2026-12-23T08:15:00+05:30,55000.00,debit,UPI,shared_hub@okaxis,TR_2\n"
    )
    csv_2 = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T08:20:00+05:30,25000.00,debit,UPI,shared_hub@okaxis,TR_3\n"
    )

    client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": c1["id"], "consent_id": con1["id"], "commit": "true"},
        files={"file": ("t1.csv", csv_1, "text/csv")},
    )
    client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": c2["id"], "consent_id": con2["id"], "commit": "true"},
        files={"file": ("t2.csv", csv_2, "text/csv")},
    )

    # Assess TR_2 in SENTINEL first
    txns_a = client.get("/v1/transactions", headers=headers_a).json()["items"]
    tr2 = next(t for t in txns_a if t["provider_transaction_id"] == "TR_2")
    client.post("/v1/risk/assess", headers=headers_a, json={"transaction_id": tr2["id"]})

    # Build graph for User A
    b1 = client.post("/v1/trace/graph/build", headers=headers_a)
    assert b1.status_code == 201
    assert b1.json()["node_count"] == 3  # 2 accounts + 1 shared counterparty
    assert b1.json()["edge_count"] == 3  # c1<-hub, c1->hub, c2->hub

    # Incremental rebuild does not duplicate nodes or edges
    b2 = client.post("/v1/trace/graph/build", headers=headers_a)
    assert b2.status_code == 201
    assert b2.json()["node_count"] == 3
    assert b2.json()["edge_count"] == 3

    # Search, clusters, components, forward trace, and investigation evidence
    nodes = client.get("/v1/trace/entities/search?q=shared_hub", headers=headers_a).json()
    assert len(nodes) == 1
    hub_id = nodes[0]["id"]

    clusters = client.get("/v1/trace/analysis/clusters", headers=headers_a).json()
    assert len(clusters["shared_counterparties"]) == 1
    assert len(clusters["sentinel_correlated_relationships"]) >= 1

    comps = client.get("/v1/trace/analysis/components", headers=headers_a).json()
    assert comps["component_count"] == 1

    fwd = client.post(
        "/v1/trace/forward",
        headers=headers_a,
        json={"entity_id": hub_id, "max_hops": 2},
    )
    assert fwd.status_code == 200
    assert fwd.json()["path_count"] >= 1

    ev = client.get(f"/v1/trace/evidence/{tr2['id']}", headers=headers_a)
    assert ev.status_code == 200
    assert len(ev.json()["sentinel_assessments"]) == 1

    # Cross-user isolation: User B cannot view User A's graph, entities, trace, or evidence
    assert client.get("/v1/trace/graph", headers=headers_b).status_code == 404
    assert client.get(f"/v1/trace/entities/{hub_id}/relationships", headers=headers_b).status_code == 403
    assert (
        client.post(
            "/v1/trace/forward", headers=headers_b, json={"entity_id": hub_id, "max_hops": 2}
        ).status_code
        == 403
    )
    assert client.get(f"/v1/trace/evidence/{tr2['id']}", headers=headers_b).status_code == 403
    assert client.get(f"/v1/trace/evidence/{uuid.uuid4()}", headers=headers_a).status_code == 404

    # Disconnecting connection c2 excludes its transactions on rebuild
    client.delete(f"/v1/connections/{c2['id']}", headers=headers_a)
    b3 = client.post("/v1/trace/graph/build", headers=headers_a).json()
    assert b3["transaction_count"] == 2

    with Session(test_engine) as session:
        actions = session.scalars(select(AuditEvent.action)).all()
        assert "trace.graph_built" in actions
        assert "trace.forward_traced" in actions
        assert "trace.evidence_viewed" in actions
