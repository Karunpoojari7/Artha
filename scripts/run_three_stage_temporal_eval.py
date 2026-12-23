"""Complete three-stage temporal evaluation, detection-delay, generalisation, and rule ablation."""

from __future__ import annotations

import csv
import json
import sys
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from intelligence.features import TxnRecord, compute_temporal_stage_features  # noqa: E402
from intelligence.rules import RULE_CATALOG, evaluate_deterministic_rules  # noqa: E402

from app.modules.artha_sentinel.service import _aggregate_rule_score  # noqa: E402

ALERT_THRESHOLD = Decimal("35.00")


def _load_csv(path: Path, labels_path: Path, split_filter: str | None = None):
    with path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    if split_filter is not None:
        rows = [r for r in rows if r.get("split") == split_filter]
    by_account: dict[str, list[TxnRecord]] = {}
    uuid_to_ref: dict[uuid.UUID, str] = {}
    for row in rows:
        uid = uuid.uuid5(uuid.NAMESPACE_DNS, row["tx_ref"])
        uuid_to_ref[uid] = row["tx_ref"]
        rec = TxnRecord(
            id=uid,
            amount_minor=int(row["amount_minor"]),
            direction=row["direction"],
            transaction_type=row["transaction_type"],
            counterparty=row["counterparty"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        by_account.setdefault(row["account_key"], []).append(rec)
    return by_account, labels, uuid_to_ref, len(rows)


def _eval_dataset(
    by_account: dict[str, list[TxnRecord]],
    labels: dict[str, dict[str, object]],
    uuid_to_ref: dict[uuid.UUID, str],
    total_rows: int,
    *,
    stage_name: str,
    evolving_minutes: int | None = None,
    disabled_rule: str | None = None,
) -> dict[str, object]:
    tp = fp = tn = fn = 0
    flagged_accounts: set[str] = set()
    suspicious_accounts: set[str] = set()
    acct_first_det_delays: list[float] = []
    tx_evidence_delays: list[float] = []
    rule_tp_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}
    rule_fp_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}
    rule_sole_tp: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}

    for acc_key, recs in sorted(by_account.items()):
        recs_sorted = sorted(recs, key=lambda r: (r.occurred_at, str(r.id)))
        first_susp_ts: datetime | None = None
        first_det_ts: datetime | None = None

        for rec in recs_sorted:
            tx_ref = uuid_to_ref[rec.id]
            is_susp = bool(labels[tx_ref]["is_suspicious"])
            if is_susp:
                suspicious_accounts.add(acc_key)
                if first_susp_ts is None:
                    first_susp_ts = rec.occurred_at

            if stage_name == "immediate":
                fv = compute_temporal_stage_features(rec, recs_sorted, stage="immediate")
                ev_time = rec.occurred_at
            elif stage_name == "evolving":
                assert evolving_minutes is not None
                eval_as_of = rec.occurred_at + timedelta(minutes=evolving_minutes)
                fv = compute_temporal_stage_features(
                    rec, recs_sorted, stage="evolving", evaluation_as_of=eval_as_of
                )
                # Evidence availability time is the latest peer <= eval_as_of that actually arrived
                observed_peers = [
                    r.occurred_at
                    for r in recs_sorted
                    if rec.occurred_at <= r.occurred_at <= eval_as_of
                ]
                ev_time = max(observed_peers) if observed_peers else rec.occurred_at
            else:
                fv = compute_temporal_stage_features(rec, recs_sorted, stage="retrospective")
                ev_time = max(r.occurred_at for r in recs_sorted)

            findings = [
                f for f in evaluate_deterministic_rules(rec, fv) if f.rule_id != disabled_rule
            ]
            score = _aggregate_rule_score(findings)
            pred = score >= ALERT_THRESHOLD

            for f in findings:
                if is_susp:
                    rule_tp_hits[f.rule_id] += 1
                    # Check if removing just this rule drops score below threshold
                    without_f = _aggregate_rule_score([x for x in findings if x.rule_id != f.rule_id])
                    if pred and without_f < ALERT_THRESHOLD:
                        rule_sole_tp[f.rule_id] += 1
                else:
                    rule_fp_hits[f.rule_id] += 1

            if pred:
                flagged_accounts.add(acc_key)
                if is_susp:
                    tx_evidence_delays.append((ev_time - rec.occurred_at).total_seconds() / 60.0)
                    if first_det_ts is None:
                        first_det_ts = rec.occurred_at

            if is_susp and pred:
                tp += 1
            elif not is_susp and pred:
                fp += 1
            elif not is_susp and not pred:
                tn += 1
            else:
                fn += 1

        if first_susp_ts is not None and first_det_ts is not None:
            acct_first_det_delays.append((first_det_ts - first_susp_ts).total_seconds() / 60.0)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0

    return {
        "stage": stage_name if evolving_minutes is None else f"evolving_{evolving_minutes}m",
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "account_recall": round(
            len(flagged_accounts & suspicious_accounts) / len(suspicious_accounts), 4
        )
        if suspicious_accounts
        else 0.0,
        "avg_acct_first_det_delay_min": round(
            sum(acct_first_det_delays) / len(acct_first_det_delays), 2
        )
        if acct_first_det_delays
        else None,
        "avg_tx_evidence_delay_min": round(
            sum(tx_evidence_delays) / len(tx_evidence_delays), 2
        )
        if tx_evidence_delays
        else None,
        "rule_tp_hits": rule_tp_hits,
        "rule_fp_hits": rule_fp_hits,
        "rule_sole_tp": rule_sole_tp,
    }


def main() -> None:
    tc_dir = ROOT / "datasets" / "temporal_challenge"
    by_acc, labels, u2r, total = _load_csv(
        tc_dir / "transactions.csv", tc_dir / "ground_truth_labels.json"
    )
    tc_stages = {
        "immediate": _eval_dataset(by_acc, labels, u2r, total, stage_name="immediate"),
        "evolving_15m": _eval_dataset(
            by_acc, labels, u2r, total, stage_name="evolving", evolving_minutes=15
        ),
        "evolving_60m": _eval_dataset(
            by_acc, labels, u2r, total, stage_name="evolving", evolving_minutes=60
        ),
        "retrospective": _eval_dataset(by_acc, labels, u2r, total, stage_name="retrospective"),
    }

    # Three-stage ablation on temporal_challenge
    ablation_3stage = []
    for r in RULE_CATALOG:
        row = {"rule_id": r.rule_id}
        for key, sname, mins in (
            ("immediate", "immediate", None),
            ("evolving_15m", "evolving", 15),
            ("retrospective", "retrospective", None),
        ):
            base_f1 = tc_stages[key]["f1"]
            res = _eval_dataset(
                by_acc,
                labels,
                u2r,
                total,
                stage_name=sname,
                evolving_minutes=mins,
                disabled_rule=r.rule_id,
            )
            row[key] = {
                "f1": res["f1"],
                "f1_delta": round(res["f1"] - base_f1, 4),
                "tp_hits": tc_stages[key]["rule_tp_hits"][r.rule_id],
                "fp_hits": tc_stages[key]["rule_fp_hits"][r.rule_id],
                "sole_tp": tc_stages[key]["rule_sole_tp"][r.rule_id],
            }
        ablation_3stage.append(row)

    # Account-disjoint generalisation splits
    tg_dir = ROOT / "datasets" / "temporal_generalisation"
    gen_results = {}
    for split in ("tuning", "validation", "holdout"):
        s_acc, s_lbl, s_u2r, s_tot = _load_csv(
            tg_dir / "transactions.csv", tg_dir / "ground_truth_labels.json", split_filter=split
        )
        gen_results[split] = {
            "immediate": _eval_dataset(s_acc, s_lbl, s_u2r, s_tot, stage_name="immediate"),
            "evolving_15m": _eval_dataset(
                s_acc, s_lbl, s_u2r, s_tot, stage_name="evolving", evolving_minutes=15
            ),
            "retrospective": _eval_dataset(s_acc, s_lbl, s_u2r, s_tot, stage_name="retrospective"),
        }

    print(
        json.dumps(
            {
                "temporal_challenge_three_stage": tc_stages,
                "three_stage_rule_ablation": ablation_3stage,
                "account_generalisation": gen_results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
