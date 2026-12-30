"""Dataset validation endpoint (safe filename containment, no arbitrary host paths)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import get_shadow_settings
from app.ingestion.csv_loader import load_csv_dataset
from app.ingestion.jsonl_loader import load_jsonl_dataset
from app.ingestion.validation import ValidationError
from app.privacy.consent import ApprovalError, ApprovalRecord, verify_approval_record
from app.privacy.pseudonymization import SecretMissingError
from app.security.authentication import ShadowPrincipal
from app.security.authorization import require_roles
from app.security.file_security import resolve_safe_child_path

datasets_router = APIRouter(prefix="/api/v1/datasets", tags=["Shadow Datasets"])


class DatasetValidateRequest(BaseModel):
    dataset_filename: str = Field(min_length=1, max_length=128)
    mapping_filename: str = Field(min_length=1, max_length=128)
    approval: ApprovalRecord


@datasets_router.post("/validate")
def validate_dataset(
    payload: DatasetValidateRequest,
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

    dataset_path = resolve_safe_child_path(settings.local_data_dir, payload.dataset_filename)
    config_dir = settings.local_data_dir.parent / "config"
    mapping_path = resolve_safe_child_path(config_dir, payload.mapping_filename)

    try:
        loader = (
            load_jsonl_dataset
            if dataset_path.suffix.lower() in {".jsonl", ".ndjson"}
            else load_csv_dataset
        )
        res = loader(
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

    return {
        "valid": True,
        "requested_by": principal.actor_id,
        "organization_id": verified.organization_id,
        "total_rows": res.total_rows,
        "loaded_count": res.loaded_count,
        "duplicate_count": res.duplicate_count,
        "malformed_count": res.malformed_count,
        "dataset_sha256": res.dataset_sha256,
    }
