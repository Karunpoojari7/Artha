"""Pydantic schemas for ARTHA TRACE endpoints."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GraphBuildResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    graph_version: str
    status: str
    node_count: int
    edge_count: int
    transaction_count: int
    last_transaction_at: datetime | None
    metadata_json: dict[str, object]
    built_at: datetime


class TraceEntityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    canonical_key: str
    display_label: str
    resolution_kind: str
    confidence: Decimal
    rationale: str
    source_ref: str
    account_id: uuid.UUID | None
    connection_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TraceRelationshipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_entity_id: uuid.UUID
    target_entity_id: uuid.UUID
    relationship_type: str
    transaction_count: int
    total_amount_minor: int
    first_observed_at: datetime
    last_observed_at: datetime
    source_provenance: str
    confidence: Decimal
    supporting_transaction_ids: list[str]
    assessment_refs: list[dict[str, object]]


class MoneyTraceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_id: uuid.UUID
    max_hops: int = Field(default=3, ge=1, le=5)
    from_ts: datetime | None = None
    to_ts: datetime | None = None
    min_amount_minor: int | None = Field(default=None, ge=0)
    max_amount_minor: int | None = Field(default=None, ge=0)
    exclude_types: list[str] = Field(default_factory=list, max_length=10)
    max_paths: int = Field(default=25, ge=1, le=50)

    @model_validator(mode="after")
    def validate_ranges(self) -> "MoneyTraceRequest":
        if self.from_ts and self.to_ts and self.from_ts > self.to_ts:
            raise ValueError("from_ts must not be later than to_ts.")
        if (
            self.min_amount_minor is not None
            and self.max_amount_minor is not None
            and self.min_amount_minor > self.max_amount_minor
        ):
            raise ValueError("min_amount_minor must not exceed max_amount_minor.")
        return self


class MoneyTraceResponse(BaseModel):
    mode: Literal["forward", "backward"]
    start_entity_id: uuid.UUID
    max_hops: int
    path_count: int
    paths: list[dict[str, object]]


class NetworkAnalysisResponse(BaseModel):
    graph_version: str
    shared_counterparties: list[dict[str, object]]
    high_connectivity_entities: list[dict[str, object]]
    potential_pass_through_accounts: list[dict[str, object]]
    bounded_cycles: list[dict[str, object]]
    sentinel_correlated_relationships: list[TraceRelationshipResponse]


class ConnectedComponentsResponse(BaseModel):
    graph_version: str
    component_count: int
    components: list[dict[str, object]]


class InvestigationEvidenceResponse(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    amount_minor: int
    currency: str
    direction: str
    transaction_type: str | None
    counterparty: str | None
    occurred_at: datetime
    source: str
    linked_entities: list[TraceEntityResponse]
    sentinel_assessments: list[dict[str, object]]
