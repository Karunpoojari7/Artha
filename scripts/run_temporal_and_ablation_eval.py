"""Compute reproducible Milestone 13.2 temporal evaluation and 10-rule ablation metrics."""

from __future__ import annotations

import csv
import json
import sys
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from intelligence.features import TxnRecord, compute_temporal_stage_features  # noqa: E402
from intelligence.rules import RULE_CATALOG, evaluate_deterministic_rules  # noqa: E402

from app.modules.artha_sentinel.service import _aggregate_rule_score  # noqa: E402

CHALLENGE_DIR = ROOT / "datasets" / "temporal_challenge"
ALERT_THRESHOLD = Decimal("35.00")


def load_challenge() -> tuple[dict[str, list[TxnRecord]], dict[str, dict[str, object]], dict[uuid.UUID, str], int]:
    with (CHALLENGE_DIR / "transactions.csv").open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    labels = json.loads((CHALLENGE_DIR / "ground_truth_labels.json").read_text(encoding="utf-8"))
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
            occurred_at=datetime.fromisoformat(row["occurred_at"].replace("Z", "+00:00")),
        )
        by_account.setdefault(row["account_key"], []).append(rec)
    return by_account, labels, uuid_to_ref, len(rows)


def evaluate(
    by_account: dict[str, list[TxnRecord]],
    labels: dict[str, dict[str, object]],
    uuid_to_ref: dict[uuid.UUID, str],
    total_rows: int,
    *,
    stage: str,
    disabled_rule: str | None = None,
) -> dict[str, object]:
    tp = fp = tn = fn = 0
    flagged_accounts: set[str] = set()
    suspicious_accounts: set[str] = set()
    delays_min: list[float] = []
    rule_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}
    rule_tp_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}
    rule_fp_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}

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

            fv = compute_temporal_stage_features(rec, recs_sorted, stage=stage)
            findings = [
                f for f in evaluate_deterministic_rules(rec, fv) if f.rule_id != disabled_rule
            ]
            score = _aggregate_rule_score(findings)
            pred = score >= ALERT_THRESHOLD

            for f in findings:
                rule_hits[f.rule_id] += 1
                if is_susp:
                    rule_tp_hits[f.rule_id] += 1
                else:
                    rule_fp_hits[f.rule_id] += 1

            if pred:
                flagged_accounts.add(acc_key)
                if is_susp and first_det_ts is None:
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
            delays_min.append((first_det_ts - first_susp_ts).total_seconds() / 60.0)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "stage": stage,
        "disabled_rule": disabled_rule,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "account_recall": round(len(flagged_accounts & suspicious_accounts) / len(suspicious_accounts), 4),
        "false_alerts_per_account": round(fp / len(by_account), 4),
        "false_alerts_per_1000_tx": round((fp / total_rows) * 1000.0, 4),
        "avg_detection_delay_min": round(sum(delays_min) / len(delays_min), 2) if delays_min else None,
        "rule_hits": rule_hits,
        "rule_tp_hits": rule_tp_hits,
        "rule_fp_hits": rule_fp_hits,
    }


if __name__ == "__main__":
    by_account, labels, uuid_to_ref, total_rows = load_challenge()
    imm = evaluate(by_account, labels, uuid_to_ref, total_rows, stage="immediate")
    retro = evaluate(by_account, labels, uuid_to_ref, total_rows, stage="retrospective")
    ablation = []
    for r in RULE_CATALOG:
        res = evaluate(
            by_account, labels, uuid_to_ref, total_rows, stage="retrospective", disabled_rule=r.rule_id
        )
        ablation.append(
            {
                "disabled_rule": r.rule_id,
                "tp": res["tp"],
                "fp": res["fp"],
                "fn": res["fn"],
                "f1": res["f1"],
                "f1_delta": round(res["f1"] - retro["f1"], 4),
            }
        )
    print(json.dumps({"immediate": imm, "retrospective": retro, "ablation": ablation}, indent=2))
