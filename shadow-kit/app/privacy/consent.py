"""Fail-closed evaluation approval and data-governance gate."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class ApprovalError(PermissionError):
    """Raised when evaluation approval is missing, revoked, expired, or invalid."""

    code = "CONSENT_REQUIRED_OR_REVOKED"


class ApprovalRecord(BaseModel):
    organization_id: str = Field(min_length=2, max_length=128)
    evaluation_id: str = Field(min_length=2, max_length=128)
    purpose: str = Field(min_length=3, max_length=256)
    approved_scope: list[str] = Field(min_length=1)
    approval_ref: str = Field(min_length=2, max_length=128)
    status: Literal["active", "revoked", "expired", "pending"]
    effective_at: datetime
    expires_at: datetime
    retention_deadline: datetime
    authorized_operator: str = Field(min_length=2, max_length=128)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def verify_approval_record(
    record: ApprovalRecord | None,
    *,
    required_scope: str = "model2_shadow_replay",
    now: datetime | None = None,
) -> ApprovalRecord:
    """Enforce active, unexpired, scoped approval; fail closed with CONSENT_REQUIRED_OR_REVOKED."""
    if record is None:
        raise ApprovalError("CONSENT_REQUIRED_OR_REVOKED: Approval record is required.")
    if record.status != "active":
        raise ApprovalError(
            f"CONSENT_REQUIRED_OR_REVOKED: Approval status is '{record.status}'."
        )
    ts = _as_utc(now or datetime.now(UTC))
    eff = _as_utc(record.effective_at)
    exp = _as_utc(record.expires_at)
    if ts < eff:
        raise ApprovalError("CONSENT_REQUIRED_OR_REVOKED: Approval is not yet effective.")
    if ts >= exp:
        raise ApprovalError("CONSENT_REQUIRED_OR_REVOKED: Approval has expired.")
    if required_scope not in record.approved_scope:
        raise ApprovalError(
            f"CONSENT_REQUIRED_OR_REVOKED: Scope '{required_scope}' is not approved."
        )
    return record


def load_approval_file(path: Path) -> ApprovalRecord:
    if not path.is_file():
        raise ApprovalError("CONSENT_REQUIRED_OR_REVOKED: Approval file not found.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ApprovalRecord.model_validate(data)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ApprovalError("CONSENT_REQUIRED_OR_REVOKED: Invalid approval record.") from exc
