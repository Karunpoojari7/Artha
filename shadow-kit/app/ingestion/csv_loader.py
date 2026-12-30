"""Validated, bounded CSV ingestion with duplicate detection and PII-free error reporting."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ingestion.mapper import CanonicalShadowTransaction, map_bank_row
from app.ingestion.validation import (
    ValidationError,
    validate_file_limits,
    validate_mapping_against_columns,
)


@dataclass(frozen=True)
class IngestionResult:
    transactions: list[CanonicalShadowTransaction]
    total_rows: int
    loaded_count: int
    duplicate_count: int
    malformed_count: int
    error_counts: dict[str, int]
    dataset_sha256: str


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_csv_dataset(
    csv_path: Path,
    *,
    mapping_path: Path,
    organization_id: str,
    secret: str | None = None,
    key_version: str | None = None,
    max_file_bytes: int = 50 * 1024 * 1024,
    max_rows: int = 250_000,
) -> IngestionResult:
    validate_file_limits(csv_path, max_file_bytes=max_file_bytes)
    mapping: dict[str, Any] = json.loads(mapping_path.read_text(encoding="utf-8"))

    transactions: list[CanonicalShadowTransaction] = []
    seen_keys: set[tuple[str, str]] = set()
    errors: Counter[str] = Counter()
    total = 0
    duplicates = 0
    malformed = 0

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValidationError("CSV file has no header row.")
        validate_mapping_against_columns(mapping, set(reader.fieldnames))

        for raw_row in reader:
            total += 1
            if total > max_rows:
                raise ValidationError(f"CSV row count exceeds limit ({max_rows}).")
            try:
                canon = map_bank_row(
                    raw_row,
                    mapping=mapping,
                    organization_id=organization_id,
                    secret=secret,
                    key_version=key_version,
                )
            except ValidationError:
                malformed += 1
                errors["malformed_record"] += 1
                continue

            dedup_key = (canon.account_ref, canon.tx_ref)
            if dedup_key in seen_keys:
                duplicates += 1
                continue
            seen_keys.add(dedup_key)
            transactions.append(canon)

    transactions.sort(key=lambda t: (t.occurred_at, str(t.tx_uuid)))
    return IngestionResult(
        transactions=transactions,
        total_rows=total,
        loaded_count=len(transactions),
        duplicate_count=duplicates,
        malformed_count=malformed,
        error_counts=dict(errors),
        dataset_sha256=_file_sha256(csv_path),
    )
