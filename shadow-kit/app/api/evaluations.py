"""Evaluation execution and status endpoints."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import get_shadow_settings
from app.engine.causal_replay import run_causal_replay
from app.engine.direction_diagnostics import compute_direction_diagnostics
from app.evidence.evidence_builder import write_evidence_bundle
from app.evidence.executive_report import build_and_write_executive_summary
from app.evidence.integrity import write_integrity_manifest
from app.evidence.pilot_report import write_bank_pilot_brief
from app.ingestion.csv_loader import load_csv_dataset
from app.ingestion.jsonl_loader import load_jsonl_dataset
from app.ingestion.validation import ValidationError
from app.privacy.consent import ApprovalError, ApprovalRecord, verify_approval_record
from app.privacy.pseudonymization import SecretMissingError
from app.security.authentication import ShadowPrincipal
from app.security.authorization import enforce_evaluation_org, require_roles
from app.security.file_security import resolve_safe_child_path

evaluations_router = APIRouter(prefix="/api/v1/evaluations", tags=["Shadow Evaluations"])


class EvaluationCreateRequest(BaseModel):
    dataset_filename: str = Field(min_length=1, max_length=128)
    mapping_filename: str = Field(min_length=1, max_length=128)
    scope: Literal["customer", "account"] = "customer"
    approval: ApprovalRecord


@evaluations_router.post("", status_code=status.HTTP_201_CREATED)
def create_evaluation(
    payload: EvaluationCreateRequest,
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> dict[str, object]:
    settings = get_shadow_settings()
    try:
        verified = verify_approval_record(payload.approval, required_scope="model2_shadow_replay")
    except ApprovalError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": exc.code, "message": str(exc)},
        ) from None

    enforce_evaluation_org(principal, verified.organization_id)

    dataset_path = resolve_safe_child_path(settings.local_data_dir, payload.dataset_filename)
    config_dir = settings.local_data_dir.parent / "config"
    mapping_path = resolve_safe_child_path(config_dir, payload.mapping_filename)
    eval_dir = resolve_safe_child_path(settings.output_dir, verified.evaluation_id)

    try:
        loader = (
            load_jsonl_dataset
            if dataset_path.suffix.lower() in {".jsonl", ".ndjson"}
            else load_csv_dataset
        )
        ingested = loader(
            dataset_path,
            mapping_path=mapping_path,
            organization_id=verified.organization_id,
            max_file_bytes=settings.max_file_mb * 1024 * 1024,
            max_rows=settings.max_rows,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DATASET_NOT_FOUND", "message": "Dataset or mapping file not found."},
        ) from None
    except SecretMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": str(exc)},
        ) from None
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "DATASET_VALIDATION_FAILED", "message": str(exc)},
        ) from None

    replay = run_causal_replay(
        ingested.transactions,
        approval=verified,
        scope=payload.scope,
    )
    diagnostics = compute_direction_diagnostics(ingested.transactions)

    write_evidence_bundle(eval_dir, replay)
    _, summary = build_and_write_executive_summary(
        eval_dir,
        replay,
        diagnostics=diagnostics,
        dataset_sha256=ingested.dataset_sha256,
        skipped_or_malformed=ingested.malformed_count,
        duplicate_count=ingested.duplicate_count,
    )
    write_bank_pilot_brief(eval_dir, summary)
    write_integrity_manifest(
        eval_dir,
        evaluation_id=verified.evaluation_id,
        dataset_sha256=ingested.dataset_sha256,
        evidence_record_count=len(replay.items),
    )

    return {
        "evaluation_id": verified.evaluation_id,
        "organization_id": verified.organization_id,
        "status": "completed",
        "transactions_evaluated": len(replay.items),
    }


@evaluations_router.get("/{evaluation_id}")
def get_evaluation(
    evaluation_id: str,
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> dict[str, object]:
    settings = get_shadow_settings()
    eval_dir = resolve_safe_child_path(settings.output_dir, evaluation_id)
    summary_path = eval_dir / "executive_summary.json"
    if not summary_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVALUATION_NOT_FOUND", "message": "Evaluation not found."},
        )
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    enforce_evaluation_org(principal, str(summary.get("organization_id", "")))
    return summary
