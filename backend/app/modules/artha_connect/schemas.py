"""Pydantic schemas for ARTHA CONNECT connections, consents, transactions, and imports."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProviderInfo(BaseModel):
    provider_id: str
    display_name: str
    source_type: str
    is_live_bank: bool = False
    limitations: str


class ConnectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: Literal["demo_synthetic", "csv_statement"]
    display_name: str | None = Field(default=None, max_length=120)
    institution_id: str = Field(default="demo_bank_in", min_length=2, max_length=64)
    account_label: str = Field(default="acct_tok_demo_001", min_length=3, max_length=64)


class ConnectionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=120)
    metadata_json: dict[str, object] | None = None


class ConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    provider_id: str
    display_name: str | None
    source_type: str
    status: str
    freshness_status: str
    coverage_start: datetime | None
    coverage_end: datetime | None
    last_synced_at: datetime | None
    disconnected_at: datetime | None
    metadata_json: dict[str, object]
    created_at: datetime


class ConsentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: Literal["demo_synthetic", "csv_statement"]
    connection_id: uuid.UUID | None = None
    purpose: str = Field(min_length=3, max_length=128)
    scope: dict[str, object] = Field(default_factory=lambda: {"transactions": "read"})
    expires_in_days: int = Field(default=90, ge=1, le=365)


class ConsentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    consent_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID | None
    metadata_json: dict[str, object]
    created_at: datetime


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    connection_id: uuid.UUID | None
    provider_id: str
    purpose: str
    scope: dict[str, object]
    status: str
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None


class TransactionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    consent_id: uuid.UUID
    provider_transaction_id: str | None = Field(default=None, max_length=128)
    amount_minor: int = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    direction: Literal["debit", "credit"]
    transaction_type: str = Field(default="UPI", max_length=32)
    counterparty: str | None = Field(default=None, max_length=160)
    upi_reference: str | None = Field(default=None, max_length=128)
    merchant_name: str | None = Field(default=None, max_length=160)
    merchant_category: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    occurred_at: datetime


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    import_batch_id: uuid.UUID | None
    provider_transaction_id: str | None
    amount_minor: int
    currency: str
    direction: str
    transaction_type: str | None
    beneficiary_token: str | None
    counterparty: str | None
    upi_reference: str | None
    merchant_name: str | None
    merchant_category: str | None
    description: str | None
    occurred_at: datetime
    ingested_at: datetime
    source: str
    normalisation_version: str


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    limit: int
    offset: int


class TransactionSummaryResponse(BaseModel):
    total_count: int
    debit_count: int
    credit_count: int
    total_debit_minor: int
    total_credit_minor: int
    currency: str = "INR"
    coverage_start: datetime | None
    coverage_end: datetime | None


class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    connection_id: uuid.UUID
    consent_id: uuid.UUID | None
    source_type: str
    filename: str | None
    status: str
    total_rows: int
    imported_count: int
    duplicate_count: int
    invalid_count: int
    coverage_start: datetime | None
    coverage_end: datetime | None
    errors_json: list[dict[str, object]]
    created_at: datetime
    completed_at: datetime | None


class CsvPreviewRow(BaseModel):
    row_number: int
    occurred_at: datetime
    amount_minor: int
    direction: str
    transaction_type: str | None
    counterparty: str | None
    upi_reference: str | None
    merchant_name: str | None
    provider_transaction_id: str | None


class CsvImportResponse(BaseModel):
    batch: ImportBatchResponse
    preview_rows: list[CsvPreviewRow]


class SyntheticGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: uuid.UUID
    consent_id: uuid.UUID
    count: int = Field(default=20, ge=1, le=200)
    include_suspicious_patterns: bool = True
    seed: int = Field(default=42, ge=1, le=999999)
