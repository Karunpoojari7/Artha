"""Explicit bank-column mapper -> pseudonymized canonical Model 2 transaction contract."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from app.ingestion.validation import (
    ValidationError,
    parse_minor_amount,
    parse_utc_timestamp,
    validate_currency,
)
from app.privacy.pseudonymization import hmac_pseudonymize

DEFAULT_DIRECTION_MAP: dict[str, Literal["DEBIT", "CREDIT"]] = {
    "DR": "DEBIT",
    "DEBIT": "DEBIT",
    "D": "DEBIT",
    "CR": "CREDIT",
    "CREDIT": "CREDIT",
    "C": "CREDIT",
}


@dataclass(frozen=True)
class CanonicalShadowTransaction:
    tx_uuid: uuid.UUID
    tx_ref: str
    customer_ref: str
    account_ref: str
    beneficiary_ref: str | None
    amount_minor: int
    currency: str
    direction: Literal["DEBIT", "CREDIT"]
    channel: str
    transaction_type: str
    merchant_category: str | None
    occurred_at: datetime


def _deterministic_uuid(org_id: str, tx_ref: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"artha-shadow:{org_id}:{tx_ref}")


def map_bank_row(
    raw_row: dict[str, Any],
    *,
    mapping: dict[str, Any],
    organization_id: str,
    secret: str | None = None,
    key_version: str | None = None,
) -> CanonicalShadowTransaction:
    cols: dict[str, str] = mapping["columns"]
    amount_unit = str(mapping.get("amount_unit", "major"))
    default_currency = str(mapping.get("default_currency", "INR"))
    dir_map: dict[str, str] = {
        k.upper(): v for k, v in mapping.get("direction_map", DEFAULT_DIRECTION_MAP).items()
    }

    def val(canon: str) -> Any:
        col_name = cols.get(canon)
        return raw_row.get(col_name) if col_name else None

    raw_cust = str(val("customer_id") or "").strip()
    raw_acct = str(val("account_id") or "").strip()
    raw_tx = str(val("transaction_id") or "").strip()
    if not raw_cust or not raw_acct or not raw_tx:
        raise ValidationError("Missing required customer, account, or transaction identifier.")

    raw_dir = str(val("direction") or "").strip().upper()
    direction = dir_map.get(raw_dir)
    if direction not in ("DEBIT", "CREDIT"):
        raise ValidationError("Unsupported or missing transaction direction.")

    amount_minor = parse_minor_amount(val("amount"), amount_unit=amount_unit)
    currency = validate_currency(val("currency"), default_currency=default_currency)
    occurred_at = parse_utc_timestamp(val("timestamp"))

    customer_ref = hmac_pseudonymize(
        raw_cust,
        organization_id=organization_id,
        namespace="cust",
        secret=secret,
        key_version=key_version,
    )
    account_ref = hmac_pseudonymize(
        raw_acct,
        organization_id=organization_id,
        namespace="acct",
        secret=secret,
        key_version=key_version,
    )
    tx_ref = hmac_pseudonymize(
        raw_tx,
        organization_id=organization_id,
        namespace="tx",
        secret=secret,
        key_version=key_version,
    )

    raw_ben = val("beneficiary") or val("counterparty")
    beneficiary_ref: str | None = None
    if raw_ben is not None and str(raw_ben).strip():
        beneficiary_ref = hmac_pseudonymize(
            str(raw_ben),
            organization_id=organization_id,
            namespace="ben",
            secret=secret,
            key_version=key_version,
        )

    channel = str(val("channel") or val("transaction_type") or "UNKNOWN").strip().upper() or "UNKNOWN"
    txn_type = str(val("transaction_type") or channel).strip().upper() or channel
    cat = str(val("category") or "").strip() or None

    return CanonicalShadowTransaction(
        tx_uuid=_deterministic_uuid(organization_id, tx_ref),
        tx_ref=tx_ref,
        customer_ref=customer_ref,
        account_ref=account_ref,
        beneficiary_ref=beneficiary_ref,
        amount_minor=amount_minor,
        currency=currency,
        direction=direction,  # type: ignore[arg-type]
        channel=channel[:32],
        transaction_type=txn_type[:32],
        merchant_category=cat[:64] if cat else None,
        occurred_at=occurred_at,
    )
