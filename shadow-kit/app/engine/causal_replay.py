"""Deterministic, approval-gated causal replay engine for ARTHA Model 2."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from app.engine.model2_adapter import Model2EvaluationOutput, evaluate_with_model2
from app.ingestion.mapper import CanonicalShadowTransaction
from app.privacy.consent import ApprovalRecord, verify_approval_record


@dataclass(frozen=True)
class ReplayItem:
    transaction: CanonicalShadowTransaction
    output: Model2EvaluationOutput
    latency_ms: float


@dataclass(frozen=True)
class CausalReplayResult:
    evaluation_id: str
    organization_id: str
    items: list[ReplayItem]
    unique_customers: int
    unique_accounts: int


def run_causal_replay(
    transactions: list[CanonicalShadowTransaction],
    *,
    approval: ApprovalRecord,
    scope: str = "customer",
) -> CausalReplayResult:
    """Replay transactions in strict causal order with customer/account isolation."""
    verified = verify_approval_record(approval, required_scope="model2_shadow_replay")

    grouped: dict[str, list[CanonicalShadowTransaction]] = defaultdict(list)
    accounts: set[str] = set()
    customers: set[str] = set()
    for tx in transactions:
        customers.add(tx.customer_ref)
        accounts.add(tx.account_ref)
        key = tx.account_ref if scope == "account" else tx.customer_ref
        grouped[key].append(tx)

    replay_items: list[ReplayItem] = []
    for _, group_txs in sorted(grouped.items()):
        group_txs.sort(key=lambda t: (t.occurred_at, str(t.tx_uuid)))
        for idx, target in enumerate(group_txs):
            prior_slice = group_txs[:idx]
            t0 = time.perf_counter()
            out = evaluate_with_model2(target, prior_slice)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            replay_items.append(
                ReplayItem(transaction=target, output=out, latency_ms=elapsed_ms)
            )

    replay_items.sort(key=lambda item: (item.transaction.occurred_at, str(item.transaction.tx_uuid)))
    return CausalReplayResult(
        evaluation_id=verified.evaluation_id,
        organization_id=verified.organization_id,
        items=replay_items,
        unique_customers=len(customers),
        unique_accounts=len(accounts),
    )
