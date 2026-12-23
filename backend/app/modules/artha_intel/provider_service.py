"""Multi-provider correlation, conflict detection, and reliability-aware aggregation for ARTHA INTEL."""

from __future__ import annotations

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import ArthaError
from app.models.base import AuditEvent, User
from app.modules.artha_intel.provider import (
    PROVIDER_REGISTRY,
    InfraLookupResult,
    validate_safe_indicator_value,
)

_CONFIDENCE_RANK = {"low": 1, "medium": 2, "high": 3}
_RELIABILITY_RANK = {
    "A_reliable": 4,
    "B_usually_reliable": 3,
    "C_fairly_reliable": 2,
    "D_not_usually_reliable": 1,
}


def list_registered_providers() -> list[dict[str, object]]:
    """Return metadata for all allowlisted external/synthetic providers without exposing secrets."""
    return [
        {
            "provider_id": adapter.config.provider_id,
            "display_name": adapter.config.display_name,
            "capabilities": list(adapter.config.capabilities),
            "source_reliability": adapter.config.source_reliability,
            "allowed_host": adapter.config.allowed_host,
            "timeout_seconds": adapter.config.timeout_seconds,
            "max_response_bytes": adapter.config.max_response_bytes,
            "rate_limit_per_min": adapter.config.rate_limit_per_min,
            "is_synthetic": adapter.config.is_synthetic,
            "status": "healthy",
        }
        for adapter in PROVIDER_REGISTRY.values()
    ]


def query_providers_and_correlate(
    db: Session,
    *,
    actor: User,
    indicator_type: str,
    indicator_value: str,
    provider_ids: list[str] | None = None,
) -> dict[str, object]:
    """Query allowlisted providers, flag stale/conflicting outputs, and aggregate without averaging."""
    safe_val = validate_safe_indicator_value(indicator_type, indicator_value)
    selected_ids = provider_ids or list(PROVIDER_REGISTRY.keys())
    for pid in selected_ids:
        if pid not in PROVIDER_REGISTRY:
            raise ArthaError(
                code="PROVIDER_NOT_ALLOWLISTED",
                message=f"Provider '{pid}' is not registered in the allowlist.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    observations: list[InfraLookupResult] = []
    provider_errors: list[dict[str, str]] = []
    for pid in selected_ids:
        adapter = PROVIDER_REGISTRY[pid]
        try:
            observations.append(adapter.lookup(indicator_type, safe_val))
        except ArthaError as exc:
            provider_errors.append({"provider_id": pid, "error_code": exc.code, "message": exc.message})

    if not observations and provider_errors:
        raise ArthaError(
            code="ALL_PROVIDERS_UNAVAILABLE",
            message="All requested intelligence providers failed or were unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    active_obs = [o for o in observations if not o.is_stale]
    stale_obs = [o for o in observations if o.is_stale]

    active_conf_levels = {o.confidence_level for o in active_obs if o.attributes.get("matched_fixture", True)}
    conflict_detected = len(active_conf_levels) > 1
    if conflict_detected:
        conflict_summary = (
            f"Providers disagree on confidence ({', '.join(sorted(active_conf_levels))}); "
            "escalated for manual analyst corroboration rather than averaging scores."
        )
        aggregated_confidence = "contested"
    elif active_obs:
        # Reliability-weighted selection of matched active observations (no naive averaging)
        matched_active = [o for o in active_obs if o.attributes.get("matched_fixture", True)]
        pool = matched_active or active_obs
        best = max(
            pool,
            key=lambda o: (
                _RELIABILITY_RANK.get(o.source_reliability, 1),
                _CONFIDENCE_RANK.get(o.confidence_level, 1),
            ),
        )
        aggregated_confidence = best.confidence_level
        conflict_summary = None
    else:
        aggregated_confidence = "stale_only"
        conflict_summary = "Only expired/stale observations were returned; excluded from active confidence."

    db.add(
        AuditEvent(
            actor_id=actor.id,
            action="intel.multi_provider_queried",
            resource_type="intel_provider_query",
            resource_id=f"{indicator_type}:{safe_val}",
            metadata_json={
                "providers": selected_ids,
                "conflict_detected": conflict_detected,
                "stale_count": len(stale_obs),
                "error_count": len(provider_errors),
            },
        )
    )
    db.commit()

    return {
        "indicator_type": indicator_type,
        "indicator_value": safe_val,
        "epistemic_class": "unverified_intel",
        "aggregated_confidence": aggregated_confidence,
        "conflict_detected": conflict_detected,
        "conflict_summary": conflict_summary,
        "stale_observations_count": len(stale_obs),
        "provider_errors": provider_errors,
        "methodology_note": (
            "Reliability-aware corroboration without score averaging; provider confidence is never "
            "a fraud probability and never auto-confirms criminal activity."
        ),
        "observations": [
            {
                "provider_id": o.provider_name,
                "source_type": o.source_type,
                "source_reliability": o.source_reliability,
                "epistemic_class": o.epistemic_class,
                "confidence_level": o.confidence_level,
                "provider_ref": o.provider_ref,
                "collected_at": o.collected_at.isoformat(),
                "observed_at": o.observed_at.isoformat(),
                "expires_at": o.expires_at.isoformat() if o.expires_at else None,
                "is_stale": o.is_stale,
                "summary": o.summary,
                "attributes": o.attributes,
                "caveat": o.caveat,
            }
            for o in observations
        ],
    }
