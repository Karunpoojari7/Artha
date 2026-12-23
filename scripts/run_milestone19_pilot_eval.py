"""Evaluate Milestone 19 10-scenario pilot suite across Immediate, Evolving, and Retrospective stages."""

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
from intelligence.rules import evaluate_deterministic_rules  # noqa: E402

from app.modules.artha_sentinel.service import _aggregate_rule_score  # noqa: E402

M19_DIR = ROOT / "datasets" / "pilot_m19"


def evaluate_pilot(threshold: Decimal = Decimal("35.00")) -> dict[str, object]:
    with (M19_DIR / "transactions.csv").open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    labels = json.loads((M19_DIR / "ground_truth_labels.json").read_text(encoding="utf-8"))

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

    def run_stage(stage: str, evolving_mins: int | None = None) -> dict[str, object]:
        tp = fp = tn = fn = 0
        susp_accts: set[str] = set()
        flagged_accts: set[str] = set()
        delays: list[float] = []

        for acc_key, recs in sorted(by_account.items()):
            recs_sorted = sorted(recs, key=lambda r: (r.occurred_at, str(r.id)))
            first_susp: datetime | None = None
            first_det: datetime | None = None

            for rec in recs_sorted:
                is_susp = bool(labels[uuid_to_ref[rec.id]]["is_suspicious"])
                if is_susp:
                    susp_accts.add(acc_key)
                    if first_susp is None:
                        first_susp = rec.occurred_at

                if stage == "immediate":
                    fv = compute_temporal_stage_features(rec, recs_sorted, stage="immediate")
                elif stage == "evolving":
                    assert evolving_mins is not None
                    fv = compute_temporal_stage_features(
                        rec,
                        recs_sorted,
                        stage="evolving",
                        evaluation_as_of=rec.occurred_at + timedelta(minutes=evolving_mins),
                    )
                else:
                    fv = compute_temporal_stage_features(rec, recs_sorted, stage="retrospective")

                score = _aggregate_rule_score(evaluate_deterministic_rules(rec, fv))
                pred = score >= threshold
                if pred:
                    flagged_accts.add(acc_key)
                    if is_susp and first_det is None:
                        first_det = rec.occurred_at

                if is_susp and pred:
                    tp += 1
                elif not is_susp and pred:
                    fp += 1
                elif not is_susp and not pred:
                    tn += 1
                else:
                    fn += 1

            if first_susp is not None and first_det is not None:
                delays.append((first_det - first_susp).total_seconds() / 60.0)

        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec_v = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec_v / (prec + rec_v)) if (prec + rec_v) else 0.0
        return {
            "threshold": str(threshold),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec_v, 4),
            "f1": round(f1, 4),
            "fpr": round(fp / (fp + tn), 4) if (fp + tn) else 0.0,
            "fnr": round(fn / (fn + tp), 4) if (fn + tp) else 0.0,
            "account_precision": round(
                len(flagged_accts & susp_accts) / len(flagged_accts), 4
            )
            if flagged_accts
            else 0.0,
            "account_recall": round(
                len(flagged_accts & susp_accts) / len(susp_accts), 4
            )
            if susp_accts
            else 0.0,
            "avg_acct_first_det_delay_min": round(sum(delays) / len(delays), 2) if delays else None,
        }

    return {
        "immediate": run_stage("immediate"),
        "evolving_15m": run_stage("evolving", 15),
        "retrospective": run_stage("retrospective"),
    }


if __name__ == "__main__":
    sensitivity = {
        str(t): evaluate_pilot(Decimal(str(t)))["evolving_15m"] for t in (25, 30, 35, 45, 55)
    }
    print(
        json.dumps(
            {
                "three_stage_at_35": evaluate_pilot(Decimal("35.00")),
                "evolving_threshold_sensitivity": sensitivity,
            },
            indent=2,
        )
    )
