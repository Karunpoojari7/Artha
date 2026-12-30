"""Retention deadline enforcement and safe output cleanup helpers."""

from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path


def is_past_retention(created_at: datetime, *, retention_days: int = 14) -> bool:
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    ts = created_at.replace(tzinfo=UTC) if created_at.tzinfo is None else created_at.astimezone(UTC)
    return ts < cutoff


def purge_expired_evaluation_dir(eval_dir: Path, *, output_root: Path) -> bool:
    resolved_root = output_root.resolve()
    resolved_target = eval_dir.resolve()
    if not resolved_target.is_relative_to(resolved_root) or resolved_target == resolved_root:
        raise ValueError("Refusing to purge path outside output_root.")
    if resolved_target.exists():
        shutil.rmtree(resolved_target)
        return True
    return False
