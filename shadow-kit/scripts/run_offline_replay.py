"""Offline causal replay CLI for ARTHA Zero-Downtime Shadow Kit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SHADOW_ROOT.parent
for _p in (str(_SHADOW_ROOT), str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.engine.causal_replay import run_causal_replay
from app.engine.direction_diagnostics import compute_direction_diagnostics
from app.evidence.evidence_builder import write_evidence_bundle
from app.evidence.executive_report import build_and_write_executive_summary
from app.evidence.integrity import write_integrity_manifest
from app.evidence.pilot_report import write_bank_pilot_brief
from app.ingestion.csv_loader import load_csv_dataset
from app.ingestion.jsonl_loader import load_jsonl_dataset
from app.privacy.consent import load_approval_file, verify_approval_record


def main() -> int:
    parser = argparse.ArgumentParser(description="ARTHA Shadow Kit Offline Replay")
    parser.add_argument("--input", required=True, help="Path to CSV or JSONL dataset.")
    parser.add_argument("--mapping", required=True, help="Path to bank mapping JSON.")
    parser.add_argument("--approval", required=True, help="Path to approval record JSON.")
    parser.add_argument("--out-dir", default=str(_SHADOW_ROOT / "output"), help="Output directory.")
    parser.add_argument("--scope", default="customer", choices=("customer", "account"))
    args = parser.parse_args()

    approval = verify_approval_record(
        load_approval_file(Path(args.approval)),
        required_scope="model2_shadow_replay",
    )

    in_path = Path(args.input)
    loader = (
        load_jsonl_dataset
        if in_path.suffix.lower() in {".jsonl", ".ndjson"}
        else load_csv_dataset
    )
    ingested = loader(
        in_path,
        mapping_path=Path(args.mapping),
        organization_id=approval.organization_id,
    )

    replay = run_causal_replay(ingested.transactions, approval=approval, scope=args.scope)
    diagnostics = compute_direction_diagnostics(ingested.transactions)

    eval_dir = Path(args.out_dir) / approval.evaluation_id
    write_evidence_bundle(eval_dir, replay)
    _, summary = build_and_write_executive_summary(
        eval_dir,
        replay,
        diagnostics=diagnostics,
        dataset_sha256=ingested.dataset_sha256,
        skipped_or_malformed=ingested.malformed_count,
        duplicate_count=ingested.duplicate_count,
    )
    write_bank_pilot_brief(eval_dir, summary)
    manifest_path = write_integrity_manifest(
        eval_dir,
        evaluation_id=approval.evaluation_id,
        dataset_sha256=ingested.dataset_sha256,
        evidence_record_count=len(replay.items),
    )

    print(
        json.dumps(
            {
                "evaluation_id": approval.evaluation_id,
                "eval_dir": str(eval_dir),
                "manifest": str(manifest_path),
                "transactions_evaluated": len(replay.items),
                "alert_volume": summary["alert_volume"],
                "latency": summary["latency"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
