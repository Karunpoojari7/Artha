"""Test configuration allowing shadow-kit `app.*` and backend `app.*` subpackages to coexist."""

from __future__ import annotations

import sys
from pathlib import Path

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SHADOW_ROOT.parent
_BACKEND_ROOT = _REPO_ROOT / "backend"

for _p in (str(_REPO_ROOT), str(_BACKEND_ROOT), str(_SHADOW_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app

_shadow_app = _SHADOW_ROOT / "app"
if _shadow_app.is_dir() and str(_shadow_app) not in app.__path__:
    app.__path__.insert(0, str(_shadow_app))

_backend_app = _BACKEND_ROOT / "app"
if _backend_app.is_dir() and str(_backend_app) not in app.__path__:
    app.__path__.append(str(_backend_app))
