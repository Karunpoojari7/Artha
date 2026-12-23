"""Entity resolution, NetworkX graph construction, money-trail tracing, and network analysis."""

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import networkx as nx

GRAPH_VERSION = "trace-0.1.0"
MAX_HOPS_LIMIT = 5
MAX_PATHS_LIMIT = 50
MAX_CYCLES_LIMIT = 25

_GENERIC_IDENTIFIERS = {
    "upi",
    "atm",
    "pos",
    "cash",
    "bank_transfer",
    "unknown",
    "self",
    "atm_cash_wdl",
}
_LONG_DIGITS_RE = re.compile(r"\b(\d{5,14})(\d{4})\b")


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def normalize_identifier(raw: str) -> str:
    """Safely normalize an identifier without fuzzy-merging distinct names."""
    collapsed = " ".join(raw.strip().lower().split())
    return _LONG_DIGITS_RE.sub(r"****\2", collapsed)


def classify_counterparty_resolution(raw_label: str) -> tuple[str, str, Decimal, str]:
    """Return (canonical_key, resolution_kind, confidence, rationale) without merging similar names."""
    norm = normalize_identifier(raw_label)
    if norm in _GENERIC_IDENTIFIERS or len(norm) < 3:
        return (
            norm,
            "inferred",
            Decimal("0.30"),
            "Generic or public identifier; must not be treated as proof of common ownership.",
        )
    return (
        norm,
        "inferred",
        Decimal("0.75"),
        "Exact normalized counterparty identifier match; not verified as a legal entity.",
    )


@dataclass(frozen=True)
class GraphNode:
    entity_id: str
    entity_type: str
    canonical_key: str
    display_label: str
    resolution_kind: str
    confidence: Decimal


@dataclass(frozen=True)
class GraphTxnEdge:
    transaction_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    amount_minor: int
    direction: str
    transaction_type: str | None
    occurred_at: datetime
    source_provenance: str


def build_networkx_graph(
    nodes: list[GraphNode],
    edges: list[GraphTxnEdge],
) -> nx.MultiDiGraph:
    """Build a bounded, user-scoped NetworkX MultiDiGraph from authorized entities and txns."""
    graph = nx.MultiDiGraph()
    for n in nodes:
        graph.add_node(
            n.entity_id,
            entity_type=n.entity_type,
            canonical_key=n.canonical_key,
            display_label=n.display_label,
            resolution_kind=n.resolution_kind,
            confidence=str(n.confidence),
        )
    for e in edges:
        graph.add_edge(
            e.source_entity_id,
            e.target_entity_id,
            key=e.transaction_id,
            transaction_id=e.transaction_id,
            relationship_type=e.relationship_type,
            amount_minor=e.amount_minor,
            direction=e.direction,
            transaction_type=e.transaction_type,
            occurred_at=_as_utc(e.occurred_at),
            source_provenance=e.source_provenance,
        )
    return graph


def trace_money_paths(
    graph: nx.MultiDiGraph,
    *,
    start_entity_id: str,
    mode: str,
    max_hops: int = 3,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    min_amount_minor: int | None = None,
    max_amount_minor: int | None = None,
    exclude_types: set[str] | None = None,
    max_paths: int = MAX_PATHS_LIMIT,
) -> list[dict[str, object]]:
    """Bounded forward or backward multi-hop money-trail reconstruction."""
    if start_entity_id not in graph:
        return []
    bounded_hops = max(1, min(max_hops, MAX_HOPS_LIMIT))
    bounded_paths = max(1, min(max_paths, MAX_PATHS_LIMIT))
    excluded = {t.upper() for t in (exclude_types or set())}

    def _edge_matches(data: dict[str, object], prev_ts: datetime | None) -> bool:
        if data.get("relationship_type") not in {"TRANSFERRED_TO", "RECEIVED_FROM"}:
            return False
        ts = _as_utc(data["occurred_at"])  # type: ignore[arg-type]
        if from_ts and ts < _as_utc(from_ts):
            return False
        if to_ts and ts > _as_utc(to_ts):
            return False
        amt = int(data["amount_minor"])  # type: ignore[arg-type]
        if min_amount_minor is not None and amt < min_amount_minor:
            return False
        if max_amount_minor is not None and amt > max_amount_minor:
            return False
        txn_type = str(data.get("transaction_type") or "").upper()
        if txn_type and txn_type in excluded:
            return False
        if prev_ts is not None:
            if mode == "forward" and ts < prev_ts:
                return False
            if mode == "backward" and ts > prev_ts:
                return False
        return True

    results: list[dict[str, object]] = []

    def _dfs(
        current: str,
        visited_nodes: set[str],
        path_entities: list[str],
        path_txns: list[dict[str, object]],
        prev_ts: datetime | None,
    ) -> None:
        if len(results) >= bounded_paths:
            return
        if len(path_txns) >= 1:
            results.append(
                {
                    "hops": len(path_txns),
                    "ordered_entities": list(path_entities),
                    "ordered_transactions": list(path_txns),
                    "total_amount_minor": sum(int(t["amount_minor"]) for t in path_txns),
                    "summary": (
                        f"{mode.capitalize()} observed sequence of {len(path_txns)} transfer(s) "
                        f"across {len(path_entities)} entities."
                    ),
                    "limitations": [
                        (
                            "Paths reflect observed transaction sequences in authorized sources "
                            "and do not prove continuity of the same physical funds."
                        ),
                    ],
                }
            )
        if len(path_txns) >= bounded_hops:
            return

        if mode == "forward":
            neighbors = graph.out_edges(current, keys=True, data=True)
            next_node_idx = 1
        else:
            neighbors = graph.in_edges(current, keys=True, data=True)
            next_node_idx = 0

        for edge_tuple in neighbors:
            if len(results) >= bounded_paths:
                break
            nxt = edge_tuple[next_node_idx]
            data = edge_tuple[3]
            if nxt in visited_nodes or not _edge_matches(data, prev_ts):
                continue
            step_ts = _as_utc(data["occurred_at"])
            txn_info = {
                "transaction_id": data["transaction_id"],
                "source_entity_id": edge_tuple[0],
                "target_entity_id": edge_tuple[1],
                "amount_minor": data["amount_minor"],
                "direction": data["direction"],
                "transaction_type": data["transaction_type"],
                "occurred_at": step_ts.isoformat(),
                "source_provenance": data["source_provenance"],
            }
            visited_nodes.add(nxt)
            path_entities.append(nxt)
            path_txns.append(txn_info)
            _dfs(nxt, visited_nodes, path_entities, path_txns, step_ts)
            path_txns.pop()
            path_entities.pop()
            visited_nodes.remove(nxt)

    _dfs(start_entity_id, {start_entity_id}, [start_entity_id], [], None)
    return results


def find_shared_counterparties(graph: nx.MultiDiGraph) -> list[dict[str, object]]:
    """Identify counterparties/beneficiaries connected to 2+ distinct account entities."""
    cp_to_accounts: dict[str, set[str]] = defaultdict(set)
    cp_to_txns: dict[str, list[str]] = defaultdict(list)

    for u, v, data in graph.edges(data=True):
        if data.get("relationship_type") not in {"TRANSFERRED_TO", "RECEIVED_FROM"}:
            continue
        u_type = graph.nodes[u].get("entity_type")
        v_type = graph.nodes[v].get("entity_type")
        if u_type == "account" and v_type in {"counterparty", "beneficiary", "merchant"}:
            cp_to_accounts[v].add(u)
            cp_to_txns[v].append(str(data["transaction_id"]))
        elif v_type == "account" and u_type in {"counterparty", "beneficiary", "merchant"}:
            cp_to_accounts[u].add(v)
            cp_to_txns[u].append(str(data["transaction_id"]))

    shared = []
    for cp_id, accts in cp_to_accounts.items():
        if len(accts) >= 2:
            shared.append(
                {
                    "counterparty_entity_id": cp_id,
                    "display_label": graph.nodes[cp_id].get("display_label"),
                    "shared_account_ids": sorted(accts),
                    "supporting_transaction_ids": sorted(set(cp_to_txns[cp_id])),
                    "explanation": (
                        f"Counterparty is connected to {len(accts)} distinct accounts in "
                        "authorized records (investigative lead only)."
                    ),
                }
            )
    return shared


def find_high_connectivity_entities(
    graph: nx.MultiDiGraph, *, min_degree: int = 3
) -> list[dict[str, object]]:
    """Identify entities with high distinct neighbor degree."""
    undirected = nx.Graph(graph)
    results = []
    for node_id in undirected.nodes:
        deg = undirected.degree(node_id)
        if deg >= min_degree:
            txns = {
                str(d["transaction_id"])
                for _, _, d in list(graph.out_edges(node_id, data=True))
                + list(graph.in_edges(node_id, data=True))
                if "transaction_id" in d
            }
            results.append(
                {
                    "entity_id": node_id,
                    "entity_type": graph.nodes[node_id].get("entity_type"),
                    "display_label": graph.nodes[node_id].get("display_label"),
                    "distinct_neighbor_count": deg,
                    "supporting_transaction_ids": sorted(txns),
                    "explanation": (
                        f"Entity connects to {deg} distinct entities; high connectivity "
                        "warrants contextual review."
                    ),
                }
            )
    return results


def find_potential_pass_through_accounts(
    edges: list[GraphTxnEdge],
    *,
    window_minutes: int = 30,
) -> list[dict[str, object]]:
    """Identify accounts with rapid inflow followed by >=70% outflow within window."""
    by_acct: dict[str, list[GraphTxnEdge]] = defaultdict(list)
    for e in edges:
        if e.direction == "credit":
            by_acct[e.target_entity_id].append(e)
        elif e.direction == "debit":
            by_acct[e.source_entity_id].append(e)

    leads = []
    win = timedelta(minutes=window_minutes)
    for acct_id, acct_edges in by_acct.items():
        credits = sorted(
            (e for e in acct_edges if e.direction == "credit"), key=lambda x: _as_utc(x.occurred_at)
        )
        debits = sorted(
            (e for e in acct_edges if e.direction == "debit"), key=lambda x: _as_utc(x.occurred_at)
        )
        matched_txns: set[str] = set()
        for c in credits:
            c_ts = _as_utc(c.occurred_at)
            for d in debits:
                d_ts = _as_utc(d.occurred_at)
                if c_ts <= d_ts <= c_ts + win and Decimal(d.amount_minor) >= Decimal(c.amount_minor) * Decimal("0.70"):
                    matched_txns.add(c.transaction_id)
                    matched_txns.add(d.transaction_id)
        if matched_txns:
            leads.append(
                {
                    "account_entity_id": acct_id,
                    "supporting_transaction_ids": sorted(matched_txns),
                    "explanation": (
                        f"Observed rapid inflow-to-outflow sequence within {window_minutes} minutes "
                        "(investigative lead only; not a mule-account determination)."
                    ),
                }
            )
    return leads


def find_bounded_cycles(
    graph: nx.MultiDiGraph, *, max_length: int = 4, max_cycles: int = MAX_CYCLES_LIMIT
) -> list[dict[str, object]]:
    """Detect bounded simple directed cycles in the transaction graph."""
    simple_di = nx.DiGraph()
    for u, v, data in graph.edges(data=True):
        if data.get("relationship_type") in {"TRANSFERRED_TO", "RECEIVED_FROM"}:
            if simple_di.has_edge(u, v):
                simple_di[u][v]["txns"].append(str(data["transaction_id"]))
            else:
                simple_di.add_edge(u, v, txns=[str(data["transaction_id"])])

    cycles = []
    for cyc in nx.simple_cycles(simple_di, length_bound=max_length):
        if len(cycles) >= max_cycles:
            break
        if len(cyc) < 2:
            continue
        txns: list[str] = []
        for idx in range(len(cyc)):
            u = cyc[idx]
            v = cyc[(idx + 1) % len(cyc)]
            txns.extend(simple_di[u][v]["txns"])
        cycles.append(
            {
                "cycle_entity_ids": cyc,
                "length": len(cyc),
                "supporting_transaction_ids": sorted(set(txns)),
                "explanation": (
                    f"Bounded circular transfer sequence of length {len(cyc)} observed."
                ),
            }
        )
    return cycles


def find_connected_components(graph: nx.MultiDiGraph) -> list[dict[str, object]]:
    """Return weakly connected components with member entities and supporting transactions."""
    comps = []
    for idx, comp_nodes in enumerate(nx.weakly_connected_components(graph), start=1):
        ordered = sorted(comp_nodes)
        txns: set[str] = set()
        for u, v, data in graph.edges(ordered, data=True):
            if u in comp_nodes and v in comp_nodes and "transaction_id" in data:
                txns.add(str(data["transaction_id"]))
        comps.append(
            {
                "component_id": f"comp_{idx}",
                "node_count": len(ordered),
                "entity_ids": ordered,
                "supporting_transaction_ids": sorted(txns),
            }
        )
    return comps


def uuid_str(val: uuid.UUID) -> str:
    return str(val)
