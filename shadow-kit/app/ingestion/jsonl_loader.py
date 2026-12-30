"""Validated, bounded JSONL ingestion with duplicate detection and PII-free error reporting."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.ingestion.csv_loader import IngestionResult, _file_sha256
from app.ingestion.mapper import CanonicalShadowTransaction, map_bank_row
from app.ingestion.validation import (
    ValidationError,
    validate_file_limits,
    validate_mapping_against_columns,
)


def load_jsonl_dataset(
    jsonl_path: Path,
    *,
    mapping_path: Path,
    organization_id: str,
    secret: str | None = None,
    key_version: str | None = None,
    max_file_bytes: int = 50 * 1024 * 1024,
    max_rows: int = 250_000,
) -> IngestionResult:
    validate_file_limits(jsonl_path, max_file_bytes=max_file_bytes)
    mapping: dict[str, Any] = json.loads(mapping_path.read_text(encoding="utf-8"))

    transactions: list[CanonicalShadowTransaction] = []
    seen_keys: set[tuple[str, str]] = set()
    errors: Counter[str] = Counter()
    total = 0
    duplicates = 0
    malformed = 0
    validated_schema = False

    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            total += 1
            if total > max_rows:
                raise ValidationError(f"JSONL row count exceeds limit ({max_rows}).")
            try:
                obj = json.loads(stripped)
                if not isinstance(obj, dict):
                    raise ValidationError("JSONL line must be a JSON object.")
                if not validated_schema:
                    validate_mapping_against_columns(mapping, set(obj.keys()))
                    validated_schema = True
                canon = map_bank_row(
                    obj,
                    mapping=mapping,
                    organization_id=organization_id,
                    secret=secret,
                    key_version=key_version,
                )
            except (json.JSONDecodeError, ValidationError):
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
        dataset_sha256=_file_sha256(jsonl_path),
    )
