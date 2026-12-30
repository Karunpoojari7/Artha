"""Validate Shadow Kit environment configuration without printing secrets."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
if str(_SHADOW_ROOT) not in sys.path:
    sys.path.insert(0, str(_SHADOW_ROOT))


def main() -> int:
    has_secret = len(os.getenv("SHADOW_HASH_SECRET", "").strip()) >= 16
    has_admin = bool(os.getenv("SHADOW_ADMIN_TOKEN", "").strip())
    result = {
        "shadow_hash_secret_ok": has_secret,
        "shadow_admin_token_ok": has_admin,
        "local_data_exists": (_SHADOW_ROOT / "local_data").exists(),
        "output_dir_exists": (_SHADOW_ROOT / "output").exists(),
    }
    print(json.dumps(result, indent=2))
    return 0 if has_secret else 1


if __name__ == "__main__":
    raise SystemExit(main())
