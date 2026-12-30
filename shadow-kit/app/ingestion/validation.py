"""Fail-closed input, mapping, and record validation without exposing PII."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

REQUIRED_CANONICAL_FIELDS = (
    "customer_id",
    "account_id",
    "transaction_id",
    "amount",
    "direction",
    "timestamp",
)
ALLOWED_CURRENCIES = frozenset({"INR"})


class ValidationError(ValueError):
    """Raised when dataset file, mapping, or record fails validation."""


def validate_file_limits(
    file_path: Path,
    *,
    max_file_bytes: int = 50 * 1024 * 1024,
) -> None:
    if not file_path.is_file():
        raise FileNotFoundError("Dataset file does not exist.")
    size = file_path.stat().st_size
    if size <= 0:
        raise ValidationError("Dataset file is empty.")
    if size > max_file_bytes:
        raise ValidationError(
            f"Dataset file exceeds maximum allowed size ({max_file_bytes} bytes)."
        )


def validate_mapping_against_columns(
    mapping: dict[str, Any],
    actual_columns: set[str],
) -> None:
    """Require explicit mapping for all required canonical fields and verify columns exist."""
    cols = mapping.get("columns")
    if not isinstance(cols, dict):
        raise ValidationError("Mapping JSON must define a 'columns' object.")
    missing_cfg = [f for f in REQUIRED_CANONICAL_FIELDS if not cols.get(f)]
    if missing_cfg:
        raise ValidationError(
            f"Mapping JSON is missing required canonical field(s): {', '.join(missing_cfg)}."
        )
    missing_headers = [
        f"{canon}->{cols[canon]}"
        for canon in REQUIRED_CANONICAL_FIELDS
        if cols[canon] not in actual_columns
    ]
    if missing_headers:
        raise ValidationError(
            f"Input file is missing mapped required column(s): {', '.join(missing_headers)}."
        )


def parse_minor_amount(raw_val: Any, *, amount_unit: str = "major") -> int:
    if isinstance(raw_val, bool) or raw_val is None:
        raise ValidationError("Invalid transaction amount.")
    try:
        dec = Decimal(str(raw_val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("Non-numeric transaction amount.") from exc
    if not dec.is_finite() or dec <= 0:
        raise ValidationError("Transaction amount must be positive and finite.")
    if amount_unit == "minor":
        if dec != dec.to_integral_value():
            raise ValidationError("Minor-unit amount must be an integer.")
        return int(dec)
    if amount_unit == "major":
        return int((dec * Decimal(100)).quantize(Decimal(1)))
    raise ValidationError(f"Unsupported amount_unit '{amount_unit}'.")


def parse_utc_timestamp(raw_val: Any) -> datetime:
    if isinstance(raw_val, datetime):
        dt = raw_val
    elif isinstance(raw_val, str) and raw_val.strip():
        try:
            dt = datetime.fromisoformat(raw_val.strip())
        except ValueError as exc:
            raise ValidationError("Invalid ISO-8601 timestamp.") from exc
    else:
        raise ValidationError("Missing timestamp.")
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def validate_currency(raw_val: Any, *, default_currency: str = "INR") -> str:
    cur = str(raw_val or default_currency).strip().upper()
    if cur not in ALLOWED_CURRENCIES:
        raise ValidationError(f"Unsupported currency '{cur}'.")
    return cur
