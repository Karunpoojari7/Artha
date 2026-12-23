"""Milestone 13.1: Expanded SENTINEL threshold sensitivity, per-rule contribution, and FN analysis."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

EXPANDED_DIR = Path(__file__).resolve().parents[1] / "datasets" / "pilot_expanded"
SCENARIOS = [
    "scenario_a_mule_activity",
    "scenario_b_layered_money_trail",
    "scenario_c_account_takeover",
    "scenario_d_merchant_anomalies",
    "scenario_e_benign_activity",
]


def _run_split(client: TestClient, split: str) -> tuple[list[dict[str, object]], Counter[str]]:
    records: list[dict[str, object]] = []
    rule_counts: Counter[str] = Counter()

    for idx, sc_name in enumerate(SCENARIOS):
        sc_dir = EXPANDED_DIR / split / sc_name
        gt = json.loads((sc_dir / "ground_truth.json").read_text(encoding="utf-8"))
        labels: dict[str, str] = gt["labels"]

        email = f"eval_{split}_{idx}@artha.in"
        reg = client.post(
            "/v1/auth/register",
            json={"email": email, "password": "EvalUser!1234", "display_name": email},
        )
        assert reg.status_code == 201
        tok = client.post(
            "/v1/auth/login", json={"identifier": email, "password": "EvalUser!1234"}
        ).json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        conn_id = client.post(
            "/v1/connections",
            headers=hdr,
            json={"provider_id": "csv_statement", "display_name": sc_name},
        ).json()["id"]
        consent_id = client.post(
            "/v1/consents",
            headers=hdr,
            json={
                "provider_id": "csv_statement",
                "connection_id": conn_id,
                "purpose": f"Eval {split}",
                "scope": {"transactions": "ingest"},
            },
        ).json()["id"]

        imp = client.post(
            "/v1/transactions/import",
            headers=hdr,
            data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
            files={"file": ("transactions.csv", (sc_dir / "transactions.csv").read_bytes(), "text/csv")},
        )
        assert imp.status_code == 200

        txs = client.get("/v1/transactions?limit=200&offset=0", headers=hdr).json()["items"]
        assert len(txs) == gt["total_transactions"]
        # Assess in chronological order so causal historical windows build naturally
        for tx in sorted(txs, key=lambda t: t["occurred_at"]):
            res = client.post("/v1/risk/assess", headers=hdr, json={"transaction_id": tx["id"]})
            assert res.status_code == 201
            body = res.json()
            for f in body.get("findings", []):
                rule_counts[f["rule_id"]] += 1
            records.append(
                {
                    "scenario": sc_name,
                    "provider_tx_id": tx["provider_transaction_id"],
                    "expected": labels[tx["provider_transaction_id"]],
                    "score": float(body["score"]),
                    "risk_level": body["risk_level"],
                    "rules": [f["rule_id"] for f in body.get("findings", [])],
                }
            )
    return records, rule_counts


def _metrics_at(records: list[dict[str, object]], threshold: float) -> dict[str, float]:
    tp = fp = tn = fn = 0
    for r in records:
        pred = float(r["score"]) >= threshold  # type: ignore[arg-type]
        exp = r["expected"]
        if exp == "suspicious" and pred:
            tp += 1
        elif exp == "benign" and pred:
            fp += 1
        elif exp == "benign" and not pred:
            tn += 1
        else:
            fn += 1
    p = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * p * rec / (p + rec)) if (p + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "p": p,
        "r": rec,
        "f1": f1,
        "fpr": fpr,
        "fnr": fnr,
    }


def test_expanded_tuning_threshold_sensitivity_and_holdout(client: TestClient) -> None:
    tuning_records, tuning_rules = _run_split(client, "tuning")
    holdout_records, holdout_rules = _run_split(client, "holdout")

    assert len(tuning_records) == 275
    assert len(holdout_records) == 275

    for thr in (25, 30, 35, 45, 55):
        m = _metrics_at(tuning_records, thr)
        print(
            f"[TUNING-THR-{thr}] TP={int(m['tp'])} FP={int(m['fp'])} TN={int(m['tn'])} FN={int(m['fn'])} "
            f"P={m['p']:.3f} R={m['r']:.3f} F1={m['f1']:.3f} FPR={m['fpr']:.3f} FNR={m['fnr']:.3f}"
        )

    print("[TUNING-RULES]", dict(sorted(tuning_rules.items())))

    hm = _metrics_at(holdout_records, 35)
    print(
        f"[HOLDOUT-THR-35] TP={int(hm['tp'])} FP={int(hm['fp'])} TN={int(hm['tn'])} FN={int(hm['fn'])} "
        f"P={hm['p']:.3f} R={hm['r']:.3f} F1={hm['f1']:.3f} FPR={hm['fpr']:.3f} FNR={hm['fnr']:.3f}"
    )
    for sc in SCENARIOS:
        sub = [r for r in holdout_records if r["scenario"] == sc]
        sm = _metrics_at(sub, 35)
        print(
            f"[HOLDOUT-SCENARIO] {sc}: TP={int(sm['tp'])} FP={int(sm['fp'])} TN={int(sm['tn'])} "
            f"FN={int(sm['fn'])} P={sm['p']:.3f} R={sm['r']:.3f} F1={sm['f1']:.3f}"
        )

    fns = [r for r in holdout_records if r["expected"] == "suspicious" and float(r["score"]) < 35]  # type: ignore[arg-type]
    print(f"[HOLDOUT-FN-COUNT] {len(fns)} sample={fns[:5]}")
    print("[HOLDOUT-RULES]", dict(sorted(holdout_rules.items())))

    assert hm["tp"] > 0
    assert hm["p"] >= 0.90
    assert hm["r"] >= 0.70
