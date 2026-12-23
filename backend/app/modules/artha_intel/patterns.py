"""Deterministic, explainable financial pattern detectors for ARTHA INTEL."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.models.base import Transaction

FEATURE_VERSION = "intel-feat-v1.0"
IST_TZ = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class IntelThresholds:
    rapid_pass_through_minutes: int = 30
    rapid_pass_through_ratio_bps: int = 7500  # 75% in basis points
    mule_min_in_sources: int = 3
    mule_min_out_targets: int = 2
    common_account_min_counterparties: int = 4
    velocity_window_minutes: int = 60
    velocity_min_tx_count: int = 5
    structuring_lower_minor: int = 4_000_000  # INR 40,000
    structuring_upper_minor: int = 4_999_999  # Just below INR 50,000 PAN threshold
    structuring_min_count: int = 3
    dormant_gap_days: int = 30
    unusual_hour_start_ist: int = 0
    unusual_hour_end_ist: int = 5
    unusual_hour_min_count: int = 3
    repeated_beneficiary_min_count: int = 3
    concentration_share_bps: int = 6000  # 60% of debit volume
    concentration_min_tx: int = 3
    coordination_window_minutes: int = 15


@dataclass
class PatternCandidate:
    pattern_code: str
    detection_category: str
    title: str
    detection_method: str
    evidential_strength: str
    confidence_rationale: str
    transaction_refs: list[str]
    entity_refs: list[str]
    explanation: str
    limitations: list[str]
    suggested_actions: list[str]
    base_weight: int
    feature_version: str = FEATURE_VERSION
    metadata: dict[str, object] = field(default_factory=dict)


def _norm_dt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _cp_key(tx: Transaction) -> str:
    return (tx.counterparty or tx.merchant_name or "").strip().lower()


def detect_all_patterns(
    transactions: list[Transaction],
    thresholds: IntelThresholds | None = None,
) -> list[PatternCandidate]:
    """Run all 12 bounded, deterministic pattern detectors over authorized transactions."""
    if not transactions:
        return []

    cfg = thresholds or IntelThresholds()
    txs = sorted(transactions, key=lambda t: (_norm_dt(t.occurred_at), str(t.id)))
    candidates: list[PatternCandidate] = []

    by_conn: dict[str, list[Transaction]] = defaultdict(list)
    for tx in txs:
        by_conn[str(tx.account_id)].append(tx)

    # 1. INTEL-PAT-01: Rapid fund movement & pass-through behavior
    for conn_id, ctxs in by_conn.items():
        credits = [t for t in ctxs if t.direction.upper() == "CREDIT"]
        debits = [t for t in ctxs if t.direction.upper() == "DEBIT"]
        matched_ids: set[str] = set()
        for cr in credits:
            cr_t = _norm_dt(cr.occurred_at)
            for db in debits:
                db_t = _norm_dt(db.occurred_at)
                if (
                    timedelta(0) <= (db_t - cr_t) <= timedelta(minutes=cfg.rapid_pass_through_minutes)
                    and db.amount_minor * 10000 >= cr.amount_minor * cfg.rapid_pass_through_ratio_bps
                ):
                    matched_ids.add(str(cr.id))
                    matched_ids.add(str(db.id))
        if matched_ids:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-01",
                    detection_category="RAPID_PASS_THROUGH",
                    title="Rapid incoming-to-outgoing fund pass-through sequence",
                    detection_method="deterministic_temporal_flow",
                    evidential_strength="MODERATE",
                    confidence_rationale="Credit followed by >=75% debit within 30 minutes on the same connection.",
                    transaction_refs=sorted(matched_ids),
                    entity_refs=[f"conn:{conn_id}"],
                    explanation=(
                        f"Observed {len(matched_ids)} transactions on connection {conn_id[:8]}... "
                        f"with outbound transfers occurring within {cfg.rapid_pass_through_minutes} minutes of inbound credits."
                    ),
                    limitations=[
                        "Does not establish whether outbound funds represent the exact same physical currency.",
                        "Legitimate salary-to-bill or merchant settlement flows can exhibit similar timing.",
                    ],
                    suggested_actions=[
                        "Verify source of incoming credits and relationship to outbound beneficiaries.",
                        "Check TRACE forward path for downstream layering.",
                    ],
                    base_weight=32,
                )
            )

    # 2. INTEL-PAT-02: Potential mule-account indicators (fan-in + fan-out)
    for conn_id, ctxs in by_conn.items():
        in_cps = {_cp_key(t) for t in ctxs if t.direction.upper() == "CREDIT" and _cp_key(t)}
        out_cps = {_cp_key(t) for t in ctxs if t.direction.upper() == "DEBIT" and _cp_key(t)}
        if len(in_cps) >= cfg.mule_min_in_sources and len(out_cps) >= cfg.mule_min_out_targets:
            refs = [str(t.id) for t in ctxs if _cp_key(t)]
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-02",
                    detection_category="MULE_ACCOUNT_INDICATOR",
                    title="Multi-source fan-in and multi-target fan-out activity",
                    detection_method="deterministic_fan_in_out",
                    evidential_strength="MODERATE",
                    confidence_rationale=(
                        f"Observed {len(in_cps)} distinct inbound sources and {len(out_cps)} outbound targets."
                    ),
                    transaction_refs=refs[:50],
                    entity_refs=[f"conn:{conn_id}"],
                    explanation=(
                        f"Connection {conn_id[:8]}... received funds from {len(in_cps)} counterparties "
                        f"and disbursed to {len(out_cps)} counterparties within the analyzed window."
                    ),
                    limitations=[
                        "Fan-in/fan-out topology alone is an investigative indicator, not proof of a mule account.",
                        "Small business or shared household accounts may show similar counterparty diversity.",
                    ],
                    suggested_actions=[
                        "Review KYC/account purpose against observed multi-party flow.",
                        "Escalate to RESPONSE case if corroborated by SENTINEL high-risk findings.",
                    ],
                    base_weight=35,
                )
            )

    # 3. INTEL-PAT-03: Multiple counterparties interacting with a common account
    for conn_id, ctxs in by_conn.items():
        distinct_cps = {_cp_key(t) for t in ctxs if _cp_key(t)}
        if len(distinct_cps) >= cfg.common_account_min_counterparties:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-03",
                    detection_category="MULTI_COUNTERPARTY_HUB",
                    title="Elevated distinct counterparty count on single account",
                    detection_method="deterministic_counterparty_cardinality",
                    evidential_strength="LOW",
                    confidence_rationale=f"{len(distinct_cps)} unique normalized counterparties observed.",
                    transaction_refs=[str(t.id) for t in ctxs[:50]],
                    entity_refs=[f"conn:{conn_id}"],
                    explanation=f"Account interacted with {len(distinct_cps)} distinct counterparties.",
                    limitations=["Counterparty names/UPI IDs without verified PAN/VPA metadata may overcount."],
                    suggested_actions=["Inspect counterparty list in TRACE for shared or newly introduced entities."],
                    base_weight=18,
                )
            )

    # 4. INTEL-PAT-04: Unusual transaction velocity
    for conn_id, ctxs in by_conn.items():
        burst_refs: set[str] = set()
        for i, anchor in enumerate(ctxs):
            t0 = _norm_dt(anchor.occurred_at)
            window_txs = [
                t for t in ctxs[i:] if _norm_dt(t.occurred_at) - t0 <= timedelta(minutes=cfg.velocity_window_minutes)
            ]
            if len(window_txs) >= cfg.velocity_min_tx_count:
                burst_refs.update(str(t.id) for t in window_txs)
        if burst_refs:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-04",
                    detection_category="TRANSACTION_VELOCITY",
                    title="Short-window transaction velocity burst",
                    detection_method="deterministic_sliding_window",
                    evidential_strength="MODERATE",
                    confidence_rationale=f">={cfg.velocity_min_tx_count} transactions within {cfg.velocity_window_minutes} minutes.",
                    transaction_refs=sorted(burst_refs),
                    entity_refs=[f"conn:{conn_id}"],
                    explanation=(
                        f"Detected {len(burst_refs)} transactions in high-frequency {cfg.velocity_window_minutes}-minute bursts."
                    ),
                    limitations=["High-frequency retail UPI payments can trigger velocity thresholds."],
                    suggested_actions=["Compare burst timestamps with device/login audit events."],
                    base_weight=25,
                )
            )

    # 5. INTEL-PAT-05: Circular transaction patterns (send & receive with same counterparty)
    for conn_id, ctxs in by_conn.items():
        sent_by_cp: dict[str, list[str]] = defaultdict(list)
        recv_by_cp: dict[str, list[str]] = defaultdict(list)
        for t in ctxs:
            cp = _cp_key(t)
            if not cp:
                continue
            if t.direction.upper() == "DEBIT":
                sent_by_cp[cp].append(str(t.id))
            else:
                recv_by_cp[cp].append(str(t.id))
        circular_cps = sorted(set(sent_by_cp.keys()) & set(recv_by_cp.keys()))
        if circular_cps:
            refs = []
            for cp in circular_cps:
                refs.extend(sent_by_cp[cp])
                refs.extend(recv_by_cp[cp])
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-05",
                    detection_category="CIRCULAR_FLOW",
                    title="Bidirectional / circular fund flow with common counterparties",
                    detection_method="deterministic_bidirectional_flow",
                    evidential_strength="MODERATE",
                    confidence_rationale=f"Both DEBIT and CREDIT flows observed with {len(circular_cps)} counterparty(ies).",
                    transaction_refs=sorted(set(refs)),
                    entity_refs=[f"conn:{conn_id}", *[f"cp:{cp}" for cp in circular_cps[:10]]],
                    explanation=(
                        f"Observed bidirectional transfers between connection {conn_id[:8]}... and {', '.join(circular_cps[:5])}."
                    ),
                    limitations=["Refunds, reversals, or peer splits also produce bidirectional flows."],
                    suggested_actions=["Verify whether inbound credits match refund references or round-tripping."],
                    base_weight=28,
                )
            )

    # 6. INTEL-PAT-06: Layered transfer patterns (sequential decreasing-amount debits within 2h)
    for conn_id, ctxs in by_conn.items():
        debits = [t for t in ctxs if t.direction.upper() == "DEBIT"]
        layered_refs: set[str] = set()
        for i in range(len(debits) - 2):
            a, b, c = debits[i], debits[i + 1], debits[i + 2]
            if (
                _norm_dt(c.occurred_at) - _norm_dt(a.occurred_at) <= timedelta(hours=2)
                and a.amount_minor > b.amount_minor > c.amount_minor
                and _cp_key(a) != _cp_key(b)
            ):
                layered_refs.update([str(a.id), str(b.id), str(c.id)])
        if layered_refs:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-06",
                    detection_category="LAYERED_TRANSFERS",
                    title="Sequential step-down layered debit transfers",
                    detection_method="deterministic_sequence_stepdown",
                    evidential_strength="LOW",
                    confidence_rationale="Three or more sequential debits with decreasing amounts within 2 hours.",
                    transaction_refs=sorted(layered_refs),
                    entity_refs=[f"conn:{conn_id}"],
                    explanation="Observed sequential outbound transfers with step-down amounts to distinct recipients.",
                    limitations=["Normal sequential shopping/utility payments can resemble step-down amounts."],
                    suggested_actions=["Trace downstream recipients in TRACE for multi-hop continuation."],
                    base_weight=20,
                )
            )

    # 7. INTEL-PAT-07: Structuring-like transaction patterns (sub-threshold cluster)
    sub_thresh = [
        t for t in txs if cfg.structuring_lower_minor <= t.amount_minor <= cfg.structuring_upper_minor
    ]
    if len(sub_thresh) >= cfg.structuring_min_count:
        candidates.append(
            PatternCandidate(
                pattern_code="INTEL-PAT-07",
                detection_category="STRUCTURING_INDICATOR",
                title="Repeated near-threshold (INR 40k–49.99k) transaction cluster",
                detection_method="deterministic_band_clustering",
                evidential_strength="MODERATE",
                confidence_rationale=f"{len(sub_thresh)} transactions clustered just below INR 50,000 reporting band.",
                transaction_refs=[str(t.id) for t in sub_thresh],
                entity_refs=sorted({f"acct:{t.account_id}" for t in sub_thresh}),
                explanation=(
                    f"Detected {len(sub_thresh)} transactions between INR 40,000 and INR 49,999.99."
                ),
                limitations=["UPI per-transaction limits or invoice splitting may cause legitimate clustering."],
                suggested_actions=["Aggregate daily totals across related counterparties."],
                base_weight=30,
            )
        )

    # 8. INTEL-PAT-08: Dormant-to-active account behavior
    for conn_id, ctxs in by_conn.items():
        if len(ctxs) < 2:
            continue
        gap_refs: set[str] = set()
        max_gap = 0
        for i in range(1, len(ctxs)):
            gap_days = (_norm_dt(ctxs[i].occurred_at) - _norm_dt(ctxs[i - 1].occurred_at)).days
            if gap_days >= cfg.dormant_gap_days:
                max_gap = max(max_gap, gap_days)
                gap_refs.add(str(ctxs[i].id))
        if gap_refs:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-08",
                    detection_category="DORMANT_TO_ACTIVE",
                    title="Sudden reactivation following dormancy gap",
                    detection_method="deterministic_inactivity_gap",
                    evidential_strength="LOW",
                    confidence_rationale=f"Activity resumed after {max_gap}-day inactivity gap.",
                    transaction_refs=sorted(gap_refs),
                    entity_refs=[f"conn:{conn_id}"],
                    explanation=f"Account resumed transactions after {max_gap} days without observed activity.",
                    limitations=["Incomplete CSV statement date ranges can appear as dormancy gaps."],
                    suggested_actions=["Confirm statement completeness and verify account-holder authorization."],
                    base_weight=18,
                )
            )

    # 9. INTEL-PAT-09: Unusual transaction timing (IST 00:00–05:00)
    night_txs = [
        t
        for t in txs
        if cfg.unusual_hour_start_ist <= _norm_dt(t.occurred_at).astimezone(IST_TZ).hour < cfg.unusual_hour_end_ist
    ]
    if len(night_txs) >= cfg.unusual_hour_min_count:
        candidates.append(
            PatternCandidate(
                pattern_code="INTEL-PAT-09",
                detection_category="UNUSUAL_TIMING",
                title="Late-night IST (00:00–05:00) transaction cluster",
                detection_method="deterministic_ist_hour_window",
                evidential_strength="LOW",
                confidence_rationale=f"{len(night_txs)} transactions occurred between 00:00 and 05:00 IST.",
                transaction_refs=[str(t.id) for t in night_txs],
                entity_refs=sorted({f"acct:{t.account_id}" for t in night_txs}),
                explanation=f"Observed {len(night_txs)} transactions during late-night IST hours.",
                limitations=["Travel across timezones or automated standing instructions can run overnight."],
                suggested_actions=["Cross-check with device session logs and SENTINEL velocity alerts."],
                base_weight=16,
            )
        )

    # 10. INTEL-PAT-10: Repeated beneficiary and counterparty relationships
    cp_txs: dict[str, list[Transaction]] = defaultdict(list)
    for t in txs:
        cp = _cp_key(t)
        if cp:
            cp_txs[cp].append(t)
    repeated_cps = {cp: items for cp, items in cp_txs.items() if len(items) >= cfg.repeated_beneficiary_min_count}
    if repeated_cps:
        refs = [str(t.id) for items in repeated_cps.values() for t in items]
        candidates.append(
            PatternCandidate(
                pattern_code="INTEL-PAT-10",
                detection_category="REPEATED_BENEFICIARY",
                title="Repeated transfers with recurring counterparties",
                detection_method="deterministic_frequency_aggregation",
                evidential_strength="LOW",
                confidence_rationale=f"{len(repeated_cps)} counterparty(ies) appeared >={cfg.repeated_beneficiary_min_count} times.",
                transaction_refs=sorted(set(refs))[:50],
                entity_refs=[f"cp:{cp}" for cp in sorted(repeated_cps.keys())[:10]],
                explanation=f"Identified {len(repeated_cps)} recurring counterparties across the analyzed window.",
                limitations=["Recurring rent, payroll, or merchant subscriptions naturally repeat."],
                suggested_actions=["Verify whether recurring counterparties match known merchants or newly added payees."],
                base_weight=15,
            )
        )

    # 11. INTEL-PAT-11: Cross-account transaction coordination
    if len(by_conn) >= 2:
        coord_refs: set[str] = set()
        for i in range(len(txs)):
            t1 = txs[i]
            for j in range(i + 1, len(txs)):
                t2 = txs[j]
                if _norm_dt(t2.occurred_at) - _norm_dt(t1.occurred_at) > timedelta(
                    minutes=cfg.coordination_window_minutes
                ):
                    break
                if str(t1.account_id) != str(t2.account_id) and (
                    (_cp_key(t1) and _cp_key(t1) == _cp_key(t2)) or t1.amount_minor == t2.amount_minor
                ):
                    coord_refs.update([str(t1.id), str(t2.id)])
        if coord_refs:
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-11",
                    detection_category="CROSS_ACCOUNT_COORDINATION",
                    title="Synchronized activity across multiple financial connections",
                    detection_method="deterministic_cross_connection_sync",
                    evidential_strength="MODERATE",
                    confidence_rationale="Matching counterparty or identical amount across distinct connections within 15 minutes.",
                    transaction_refs=sorted(coord_refs),
                    entity_refs=sorted({f"acct:{t.account_id}" for t in txs if str(t.id) in coord_refs}),
                    explanation="Observed closely timed transactions across multiple user connections.",
                    limitations=["Internal self-transfers between two owned accounts can produce matching pairs."],
                    suggested_actions=["Check whether counterparties represent self-accounts or external beneficiaries."],
                    base_weight=26,
                )
            )

    # 12. INTEL-PAT-12: Unusual transaction concentration
    for conn_id, ctxs in by_conn.items():
        debits = [t for t in ctxs if t.direction.upper() == "DEBIT" and _cp_key(t)]
        if len(debits) < cfg.concentration_min_tx:
            continue
        total_debit = sum(t.amount_minor for t in debits)
        if total_debit <= 0:
            continue
        by_cp_sum: dict[str, int] = defaultdict(int)
        by_cp_ids: dict[str, list[str]] = defaultdict(list)
        for t in debits:
            cp = _cp_key(t)
            by_cp_sum[cp] += t.amount_minor
            by_cp_ids[cp].append(str(t.id))
        top_cp, top_amt = max(by_cp_sum.items(), key=lambda kv: kv[1])
        if top_amt * 10000 >= total_debit * cfg.concentration_share_bps:
            share_pct = round((top_amt / total_debit) * 100, 1)
            candidates.append(
                PatternCandidate(
                    pattern_code="INTEL-PAT-12",
                    detection_category="TRANSACTION_CONCENTRATION",
                    title="High outbound value concentration to a single counterparty",
                    detection_method="deterministic_volume_concentration",
                    evidential_strength="LOW",
                    confidence_rationale=f"Counterparty '{top_cp}' accounts for {share_pct}% of outbound volume.",
                    transaction_refs=sorted(by_cp_ids[top_cp]),
                    entity_refs=[f"conn:{conn_id}", f"cp:{top_cp}"],
                    explanation=f"Outbound volume is concentrated ({share_pct}%) in a single counterparty.",
                    limitations=["Single-vendor or rent payments legitimately dominate small transaction sets."],
                    suggested_actions=["Assess counterparty legitimacy relative to account profile."],
                    base_weight=20,
                )
            )

    return candidates
