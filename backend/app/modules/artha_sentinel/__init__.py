"""ARTHA SENTINEL — Fraud detection and risk monitoring."""

import sys
from pathlib import Path

# Ensure repository root (containing the `intelligence` package) is importable.
_REPO_ROOT = str(Path(__file__).resolve().parents[4])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
