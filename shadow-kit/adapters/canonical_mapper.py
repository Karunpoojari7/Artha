"""Canonical schema mapper and salted pseudonymizer for out-of-band shadow feeds.

Never logs raw PII, account numbers, customer names, secrets, or raw transaction payloads.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

DEFAULT_DIRECTION_MAP: dict[str, Literal["DEBIT", "CREDIT"]] = {
    "DR": "DEBIT",
    "DEBIT": "DEBIT",
    "D": "DEBIT",
    "CR": "CREDIT",
    "CREDIT": "CREDIT",
    "C": "CREDIT",
}


class ConsentError(PermissionError):
    """Raised when a record lacks active user/account consent."""

    code = "CONSENT_REQUIRED_OR_REVOKED"


class SaltConfigurationError(RuntimeError):
    """Raised when raw IDs are enabled without SHADOW_HASH_SALT configured."""

    code = "SHADOW_SALT_MISSING"


@dataclass(frozen=True)
class CanonicalShadowTx:
    """Pseudonymized canonical transaction record for Model 2 shadow replay."""

    tx_id: uuid.UUID
    timestamp_utc: datetime
    amount_minor: int
    direction: Literal["DEBIT", "CREDIT"]
    channel: str
    user_ref: str
    account_ref: str
    beneficiary_ref: str | None
    consent_active: bool


def pseudonymize_identifier(
    raw_value: str,
    *,
    salt: str | None = None,
    raw_ids_enabled: bool = True,
) -> str:
    """Return a deterministic salted SHA-256 pseudonym; fail closed if salt is missing."""
    cleaned = raw_value.strip()
    if not cleaned:
        raise ValueError("Identifier cannot be empty.")
    effective_salt = (salt if salt is not None else os.getenv("SHADOW_HASH_SALT", "")).strip()
    if raw_ids_enabled and not effective_salt:
        raise SaltConfigurationError(
            "SHADOW_HASH_SALT is required when raw identifiers are enabled."
        )
    if not raw_ids_enabled and not effective_salt:
        return f"pseudo_{cleaned[:24]}"
    digest = hashlib.sha256(f"{effective_salt}:{cleaned}".encode()).hexdigest()
    return digest[:32]


def to_minor_units(
    raw_amount: str | float | Decimal,
    *,
    amount_unit: str = "major",
) -> int:
    """Convert numeric or string amount into integer minor units (INR paise) via Decimal."""
    if isinstance(raw_amount, bool):
        raise TypeError("Boolean is not a valid transaction amount.")
    try:
        dec = Decimal(str(raw_amount).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid numeric amount.") from exc
    if not dec.is_finite() or dec <= 0:
        raise ValueError("Transaction amount must be positive and finite.")
    if amount_unit == "minor":
        if dec != dec.to_integral_value():
            raise ValueError("Minor-unit amount must be an exact integer.")
        return int(dec)
    if amount_unit == "major":
        paise = (dec * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(paise)
    raise ValueError(f"Unsupported amount_unit '{amount_unit}'.")


def _parse_utc_timestamp(raw_ts: Any) -> datetime:
    if isinstance(raw_ts, datetime):
        dt = raw_ts
    elif isinstance(raw_ts, str) and raw_ts.strip():
        dt = datetime.fromisoformat(raw_ts.strip())
    else:
        raise ValueError("Missing or invalid timestamp_utc.")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_consent_active(raw_val: Any) -> bool:
    if isinstance(raw_val, bool):
        return raw_val
    if isinstance(raw_val, str):
        norm = raw_val.strip().lower()
        if norm in {"true", "1", "yes", "active", "y"}:
            return True
        if norm in {"false", "0", "no", "revoked", "expired", "inactive", "n", ""}:
            return False
    if isinstance(raw_val, (int, float)) and raw_val in (0, 1):
        return bool(raw_val)
    return False


def _deterministic_tx_uuid(raw_tx_id: Any) -> uuid.UUID:
    text = str(raw_tx_id).strip() if raw_tx_id is not None else ""
    if not text:
        raise ValueError("Missing tx_id.")
    try:
        return uuid.UUID(text)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_URL, f"artha-shadow-tx:{text}")


def map_record_to_canonical(
    raw_row: dict[str, Any],
    *,
    mapping: dict[str, Any] | None = None,
    raw_ids_enabled: bool = True,
    salt: str | None = None,
) -> CanonicalShadowTx:
    """Map an external bank/CBS/AA record into a pseudonymized CanonicalShadowTx."""
    cfg = mapping or {}
    cols: dict[str, str] = cfg.get("columns", {})
    dir_map: dict[str, str] = {
        k.upper(): v for k, v in cfg.get("direction_map", DEFAULT_DIRECTION_MAP).items()
    }
    amount_unit = str(cfg.get("amount_unit", "major"))

    def field(canonical_key: str, *fallbacks: str) -> Any:
        mapped_name = cols.get(canonical_key)
        if mapped_name and mapped_name in raw_row:
            return raw_row[mapped_name]
        if canonical_key in raw_row:
            return raw_row[canonical_key]
        for fb in fallbacks:
            if fb in raw_row:
                return raw_row[fb]
        return None

    consent_raw = field("consent_active", "consent")
    if not _parse_consent_active(consent_raw):
        raise ConsentError("CONSENT_REQUIRED_OR_REVOKED")

    raw_dir = str(field("direction", "dr_cr") or "").strip().upper()
    direction = dir_map.get(raw_dir)
    if direction not in ("DEBIT", "CREDIT"):
        raise ValueError("Unsupported transaction direction.")

    tx_id = _deterministic_tx_uuid(field("tx_id", "transaction_id", "id"))
    ts_utc = _parse_utc_timestamp(field("timestamp_utc", "occurred_at", "txn_date"))
    amount_minor = to_minor_units(field("amount", "amount_minor"), amount_unit=amount_unit)

    raw_user = str(field("user_id", "user_ref") or "").strip()
    raw_acct = str(field("account_id", "account_ref", "acct_id") or "").strip()
    if not raw_user or not raw_acct:
        raise ValueError("Missing user_id or account_id.")

    user_ref = pseudonymize_identifier(raw_user, salt=salt, raw_ids_enabled=raw_ids_enabled)
    account_ref = pseudonymize_identifier(raw_acct, salt=salt, raw_ids_enabled=raw_ids_enabled)

    raw_ben = field("beneficiary_id", "beneficiary_ref", "counterparty_id", "counterparty")
    beneficiary_ref: str | None = None
    if raw_ben is not None and str(raw_ben).strip():
        beneficiary_ref = pseudonymize_identifier(
            str(raw_ben), salt=salt, raw_ids_enabled=raw_ids_enabled
        )

    channel = str(field("channel", "transaction_type") or "UNKNOWN").strip().upper() or "UNKNOWN"

    return CanonicalShadowTx(
        tx_id=tx_id,
        timestamp_utc=ts_utc,
        amount_minor=amount_minor,
        direction=direction,  # type: ignore[arg-type]
        channel=channel[:32],
        user_ref=user_ref,
        account_ref=account_ref,
        beneficiary_ref=beneficiary_ref,
        consent_active=True,
    )
