"""CSV statement parsing, financial precision normalization, and deduplication helpers."""

import csv
import hashlib
import io
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_CSV_ROWS = 10_000
MAX_FIELD_LEN_SHORT = 128
MAX_FIELD_LEN_MEDIUM = 160
MAX_DESCRIPTION_LEN = 500
NORMALISATION_VERSION = "norm-0.1"

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: str | None) -> str:
    """Neutralize CSV formula injection payloads before any export or rendering."""
    if not value:
        return ""
    if value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def parse_amount_to_paise(raw_amount: str | float | Decimal) -> int:
    """Convert rupee amount string/number to exact integer paise (BIGINT) without float drift."""
    if isinstance(raw_amount, float):
        raise TypeError("Float inputs are disallowed for financial amounts; use string or Decimal.")
    text = str(raw_amount).strip().replace(",", "").replace("₹", "")
    if not text:
        raise ValueError("Amount is empty.")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Invalid numeric amount.") from exc

    if not dec.is_finite() or dec <= 0:
        raise ValueError("Amount must be a finite positive number.")

    paise = (dec * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(paise)


def parse_timestamp(raw_ts: str) -> datetime:
    """Parse ISO-8601 or common Indian bank statement date formats into timezone-aware UTC."""
    text = raw_ts.strip()
    if not text:
        raise ValueError("Timestamp is empty.")

    try:
        dt = datetime.fromisoformat(text)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        pass

    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=UTC)
        except ValueError:
            continue

    raise ValueError(f"Unsupported timestamp format: {text[:32]}")


def compute_transaction_fingerprint(
    *,
    account_id: uuid.UUID,
    occurred_at: datetime,
    amount_minor: int,
    direction: str,
    provider_transaction_id: str | None,
    upi_reference: str | None,
    counterparty: str | None,
    merchant_name: str | None,
    description: str | None,
    occurrence_index: int = 0,
) -> str:
    """Compute a deterministic SHA-256 fingerprint without merging distinct same-time transactions."""
    parts = [
        str(account_id),
        occurred_at.astimezone(UTC).isoformat(),
        str(amount_minor),
        direction,
        provider_transaction_id or "",
        upi_reference or "",
        counterparty or "",
        merchant_name or "",
        description or "",
        str(occurrence_index),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def hash_raw_payload(payload: dict[str, object]) -> str:
    """Compute deterministic SHA-256 hash of a raw source record."""
    canonical = "|".join(f"{k}={payload[k]}" for k in sorted(payload.keys()))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class ParsedCsvRow:
    row_number: int
    occurred_at: datetime
    amount_minor: int
    direction: str
    transaction_type: str | None
    counterparty: str | None
    upi_reference: str | None
    merchant_name: str | None
    merchant_category: str | None
    description: str | None
    provider_transaction_id: str | None
    raw_payload: dict[str, object]
    fingerprint: str


@dataclass
class CsvParseResult:
    total_rows: int
    valid_rows: list[ParsedCsvRow]
    errors: list[dict[str, object]]
    file_sha256: str


_HEADER_ALIASES: dict[str, str] = {
    "date": "occurred_at",
    "timestamp": "occurred_at",
    "occurred_at": "occurred_at",
    "transaction_date": "occurred_at",
    "amount": "amount",
    "amount_inr": "amount",
    "direction": "direction",
    "type": "direction",
    "dr_cr": "direction",
    "transaction_type": "transaction_type",
    "channel": "transaction_type",
    "mode": "transaction_type",
    "counterparty": "counterparty",
    "beneficiary": "counterparty",
    "upi_reference": "upi_reference",
    "upi_ref": "upi_reference",
    "utr": "upi_reference",
    "merchant": "merchant_name",
    "merchant_name": "merchant_name",
    "merchant_category": "merchant_category",
    "category": "merchant_category",
    "description": "description",
    "narration": "description",
    "remarks": "description",
    "provider_transaction_id": "provider_transaction_id",
    "transaction_id": "provider_transaction_id",
    "txn_id": "provider_transaction_id",
    "reference_id": "provider_transaction_id",
}


def parse_csv_statement(
    content: bytes,
    *,
    account_id: uuid.UUID,
    header_mapping: dict[str, str] | None = None,
) -> CsvParseResult:
    """Validate and parse a CSV statement into normalized rows + row-level error diagnostics."""
    if not content:
        raise ValueError("Uploaded CSV file is empty.")
    if len(content) > MAX_CSV_BYTES:
        raise ValueError("Uploaded CSV file exceeds maximum allowed size of 5 MB.")

    file_sha256 = hashlib.sha256(content).hexdigest()
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Uploaded file must be valid UTF-8 encoded CSV.") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise ValueError("CSV file is missing a header row.")

    effective_map: dict[str, str] = {}
    for raw_col in reader.fieldnames:
        if not raw_col:
            continue
        cleaned = raw_col.strip()
        lowered = cleaned.lower().replace(" ", "_")
        if header_mapping and cleaned in header_mapping:
            effective_map[raw_col] = header_mapping[cleaned]
        elif lowered in _HEADER_ALIASES:
            effective_map[raw_col] = _HEADER_ALIASES[lowered]

    mapped_targets = set(effective_map.values())
    required = {"occurred_at", "amount", "direction"}
    missing = required - mapped_targets
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")

    valid_rows: list[ParsedCsvRow] = []
    errors: list[dict[str, object]] = []
    seen_base_keys: dict[tuple[object, ...], int] = {}
    total_rows = 0

    for idx, raw_row in enumerate(reader, start=2):
        total_rows += 1
        if total_rows > MAX_CSV_ROWS:
            raise ValueError(f"CSV exceeds maximum row limit of {MAX_CSV_ROWS}.")

        normalized_input: dict[str, str] = {}
        for src_col, value in raw_row.items():
            if src_col in effective_map and value is not None:
                normalized_input[effective_map[src_col]] = value.strip()

        try:
            occurred_at = parse_timestamp(normalized_input.get("occurred_at", ""))
            amount_minor = parse_amount_to_paise(normalized_input.get("amount", ""))
            raw_dir = normalized_input.get("direction", "").lower()
            if raw_dir in {"debit", "dr", "d"}:
                direction = "debit"
            elif raw_dir in {"credit", "cr", "c"}:
                direction = "credit"
            else:
                raise ValueError(f"Invalid direction: {raw_dir or '<empty>'}")

            txn_type = (normalized_input.get("transaction_type") or "BANK_TRANSFER").upper()[:32]
            counterparty = normalized_input.get("counterparty") or None
            upi_ref = normalized_input.get("upi_reference") or None
            merchant_name = normalized_input.get("merchant_name") or None
            merchant_cat = normalized_input.get("merchant_category") or None
            description = normalized_input.get("description") or None
            prov_id = normalized_input.get("provider_transaction_id") or None

            if counterparty and len(counterparty) > MAX_FIELD_LEN_MEDIUM:
                raise ValueError("counterparty exceeds maximum length of 160 characters.")
            if upi_ref and len(upi_ref) > MAX_FIELD_LEN_SHORT:
                raise ValueError("upi_reference exceeds maximum length of 128 characters.")
            if merchant_name and len(merchant_name) > MAX_FIELD_LEN_MEDIUM:
                raise ValueError("merchant_name exceeds maximum length of 160 characters.")
            if merchant_cat and len(merchant_cat) > 64:
                raise ValueError("merchant_category exceeds maximum length of 64 characters.")
            if prov_id and len(prov_id) > MAX_FIELD_LEN_SHORT:
                raise ValueError("provider_transaction_id exceeds maximum length of 128 characters.")
            if description and len(description) > MAX_DESCRIPTION_LEN:
                raise ValueError("description exceeds maximum length of 500 characters.")

            # When provider_transaction_id is present, it is the authoritative deduplication key;
            # fingerprint is computed only when provider_transaction_id is absent.
            fingerprint: str | None = None
            if prov_id is None:
                base_key = (
                    occurred_at.isoformat(),
                    amount_minor,
                    direction,
                    upi_ref or "",
                    counterparty or "",
                    merchant_name or "",
                    description or "",
                )
                occ_index = seen_base_keys.get(base_key, 0)
                seen_base_keys[base_key] = occ_index + 1
                fingerprint = compute_transaction_fingerprint(
                    account_id=account_id,
                    occurred_at=occurred_at,
                    amount_minor=amount_minor,
                    direction=direction,
                    provider_transaction_id=None,
                    upi_reference=upi_ref,
                    counterparty=counterparty,
                    merchant_name=merchant_name,
                    description=description,
                    occurrence_index=occ_index,
                )

            raw_payload = {str(k): (v or "") for k, v in raw_row.items() if k is not None}
            valid_rows.append(
                ParsedCsvRow(
                    row_number=idx,
                    occurred_at=occurred_at,
                    amount_minor=amount_minor,
                    direction=direction,
                    transaction_type=txn_type,
                    counterparty=counterparty,
                    upi_reference=upi_ref,
                    merchant_name=merchant_name,
                    merchant_category=merchant_cat,
                    description=description,
                    provider_transaction_id=prov_id,
                    raw_payload=raw_payload,
                    fingerprint=fingerprint,
                )
            )
        except ValueError as exc:
            errors.append({"row": idx, "error": str(exc)})

    return CsvParseResult(
        total_rows=total_rows,
        valid_rows=valid_rows,
        errors=errors,
        file_sha256=file_sha256,
    )
