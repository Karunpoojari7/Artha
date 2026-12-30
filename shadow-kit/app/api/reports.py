"""Authenticated report, evidence, and integrity-verification endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from app.config import get_shadow_settings
from app.evidence.integrity import verify_integrity_manifest
from app.security.authentication import ShadowPrincipal
from app.security.authorization import enforce_evaluation_org, require_roles
from app.security.file_security import resolve_safe_child_path

reports_router = APIRouter(prefix="/api/v1/evaluations", tags=["Shadow Reports"])


def _load_authorized_eval_dir(evaluation_id: str, principal: ShadowPrincipal):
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
    return eval_dir, summary


@reports_router.get("/{evaluation_id}/summary")
def get_summary(
    evaluation_id: str,
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> dict[str, object]:
    _, summary = _load_authorized_eval_dir(evaluation_id, principal)
    return summary


@reports_router.get("/{evaluation_id}/evidence")
def get_evidence(
    evaluation_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> dict[str, object]:
    eval_dir, _ = _load_authorized_eval_dir(evaluation_id, principal)
    bundle_path = eval_dir / "evidence_bundle.jsonl"
    if not bundle_path.is_file():
        raise HTTPException(status_code=404, detail={"code": "EVIDENCE_NOT_FOUND"})
    lines = bundle_path.read_text(encoding="utf-8").splitlines()
    page = [json.loads(line) for line in lines[offset : offset + limit] if line.strip()]
    return {"items": page, "total": len(lines), "limit": limit, "offset": offset}


@reports_router.get("/{evaluation_id}/report", response_class=PlainTextResponse)
def get_pilot_report(
    evaluation_id: str,
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> str:
    eval_dir, _ = _load_authorized_eval_dir(evaluation_id, principal)
    brief_path = eval_dir / "bank_pilot_brief.md"
    if not brief_path.is_file():
        raise HTTPException(status_code=404, detail={"code": "REPORT_NOT_FOUND"})
    return brief_path.read_text(encoding="utf-8")


@reports_router.post("/{evaluation_id}/verify")
def verify_evidence(
    evaluation_id: str,
    principal: ShadowPrincipal = Depends(require_roles("admin", "operator")),
) -> dict[str, object]:
    eval_dir, _ = _load_authorized_eval_dir(evaluation_id, principal)
    valid, errors = verify_integrity_manifest(eval_dir)
    return {"evaluation_id": evaluation_id, "valid": valid, "errors": errors}
