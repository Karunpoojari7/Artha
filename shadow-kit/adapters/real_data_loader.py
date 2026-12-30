"""Deterministic real-world file stream loader (CSV / JSONL / Parquet) for shadow-kit.

Quarantines malformed or unconsented rows as aggregate counts without logging row payloads.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapters.canonical_mapper import (
    CanonicalShadowTx,
    ConsentError,
    SaltConfigurationError,
    map_record_to_canonical,
)


@dataclass(frozen=True)
class LoadSummary:
    total_rows: int
    loaded_count: int
    rejected_consent_count: int
    quarantined_malformed_count: int
    error_reasons: dict[str, int]


def _iter_raw_rows(input_path: Path) -> Iterable[dict[str, Any]]:
    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                yield dict(row)
        return

    if suffix in {".jsonl", ".ndjson"}:
        with input_path.open("r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                if not isinstance(obj, dict):
                    raise TypeError("JSONL line must be an object.")
                yield obj
        return

    if suffix == ".parquet":
        try:
            import pyarrow.parquet as pq  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Parquet input requires pyarrow; export as CSV/JSONL or install pyarrow."
            ) from exc
        table = pq.read_table(input_path)
        for row in table.to_pylist():
            yield dict(row)
        return

    raise ValueError(f"Unsupported input format '{suffix}'. Expected .csv, .jsonl, or .parquet.")


def load_real_transactions(
    input_path: Path,
    *,
    mapping_path: Path | None = None,
    raw_ids_enabled: bool = True,
    salt: str | None = None,
) -> tuple[list[CanonicalShadowTx], LoadSummary]:
    """Load, pseudonymize, validate consent, and deterministically sort real-world rows."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Shadow input file not found: {input_path.name}")

    mapping: dict[str, Any] | None = None
    if mapping_path is not None:
        mapping = json.loads(mapping_path.read_text(encoding="utf-8"))

    loaded: list[CanonicalShadowTx] = []
    reasons: Counter[str] = Counter()
    total = 0
    consent_rejected = 0
    malformed = 0

    for raw_row in _iter_raw_rows(input_path):
        total += 1
        try:
            loaded.append(
                map_record_to_canonical(
                    raw_row,
                    mapping=mapping,
                    raw_ids_enabled=raw_ids_enabled,
                    salt=salt,
                )
            )
        except SaltConfigurationError:
            raise
        except ConsentError:
            consent_rejected += 1
            reasons["consent_required_or_revoked"] += 1
        except (ValueError, KeyError, TypeError):
            malformed += 1
            reasons["malformed_row"] += 1

    loaded.sort(key=lambda tx: (tx.timestamp_utc, str(tx.tx_id)))
    summary = LoadSummary(
        total_rows=total,
        loaded_count=len(loaded),
        rejected_consent_count=consent_rejected,
        quarantined_malformed_count=malformed,
        error_reasons=dict(reasons),
    )
    return loaded, summary
