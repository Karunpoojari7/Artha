"""Verify SHA-256 integrity manifest of a generated Shadow Kit evaluation directory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
if str(_SHADOW_ROOT) not in sys.path:
    sys.path.insert(0, str(_SHADOW_ROOT))

from app.evidence.integrity import verify_integrity_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Shadow Kit Evidence Integrity")
    parser.add_argument("--eval-dir", required=True, help="Evaluation output directory.")
    args = parser.parse_args()

    valid, errors = verify_integrity_manifest(Path(args.eval_dir))
    print(json.dumps({"valid": valid, "errors": errors}, indent=2))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
