"""Path traversal and safe filename containment for Shadow Kit."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import HTTPException, status

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def resolve_safe_child_path(base_dir: Path, unsafe_name: str) -> Path:
    """Resolve a single filename or safe relative ID strictly inside `base_dir`."""
    cleaned = unsafe_name.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not _SAFE_NAME_RE.match(cleaned)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_FILENAME", "message": "Unsafe or invalid filename."},
        )
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / cleaned).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PATH_TRAVERSAL_BLOCKED", "message": "Path traversal blocked."},
        )
    return candidate
