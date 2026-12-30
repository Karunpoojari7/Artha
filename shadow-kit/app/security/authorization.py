"""Role-based and organization-level authorization for Shadow Kit."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status

from app.security.authentication import ShadowPrincipal, authenticate_shadow_request


def require_roles(*allowed_roles: str):
    def _dep(principal: ShadowPrincipal = Depends(authenticate_shadow_request)) -> ShadowPrincipal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": "Insufficient administrative role."},
            )
        return principal

    return _dep


def enforce_evaluation_org(principal: ShadowPrincipal, evaluation_org_id: str) -> None:
    if principal.role != "admin" and principal.organization_id != evaluation_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ORG_ISOLATION_DENIED", "message": "Evaluation belongs to another org."},
        )
