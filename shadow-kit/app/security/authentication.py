"""Bearer-token authentication for the Shadow Kit administrative API."""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass

from fastapi import Header, HTTPException, status


@dataclass(frozen=True)
class ShadowPrincipal:
    actor_id: str
    role: str  # "admin" | "operator"
    organization_id: str


def authenticate_shadow_request(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_org_id: str = Header(default="default_org", alias="X-Shadow-Org"),
) -> ShadowPrincipal:
    admin_tok = os.getenv("SHADOW_ADMIN_TOKEN", "").strip()
    operator_tok = os.getenv("SHADOW_OPERATOR_TOKEN", "").strip()

    if not admin_tok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "SHADOW_AUTH_UNCONFIGURED",
                "message": "SHADOW_ADMIN_TOKEN is not configured; failing closed.",
            },
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Missing Bearer token."},
        )
    presented = authorization.removeprefix("Bearer ").strip()
    if not presented:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Empty Bearer token."},
        )

    org = x_org_id.strip() or "default_org"
    if hmac.compare_digest(presented, admin_tok):
        return ShadowPrincipal(actor_id="shadow_admin", role="admin", organization_id=org)
    if operator_tok and hmac.compare_digest(presented, operator_tok):
        return ShadowPrincipal(actor_id="shadow_operator", role="operator", organization_id=org)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "INVALID_CREDENTIALS", "message": "Invalid or expired token."},
    )
