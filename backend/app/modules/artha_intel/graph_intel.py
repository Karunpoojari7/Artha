"""Graph intelligence extensions over authorized ARTHA TRACE records."""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import TraceEntity, TraceRelationship


def compute_network_intelligence(
    db: Session,
    *,
    owner_user_id: uuid.UUID,
    max_entities: int = 100,
) -> dict[str, object]:
    """
    Analyze authorized TRACE entities and relationships to surface network concentration,
    high-connectivity hubs, and temporal activity, explicitly separating OBSERVED,
    INFERRED, and HYPOTHESIS tiers.
    """
    entities = db.scalars(
        select(TraceEntity)
        .where(TraceEntity.user_id == owner_user_id)
        .limit(max_entities)
    ).all()
    relationships = db.scalars(
        select(TraceRelationship)
        .where(TraceRelationship.user_id == owner_user_id)
        .limit(max_entities * 4)
    ).all()

    degree: dict[str, int] = defaultdict(int)
    volume: dict[str, int] = defaultdict(int)
    inferred_edges = 0
    observed_edges = 0

    for rel in relationships:
        src = str(rel.source_entity_id)
        dst = str(rel.target_entity_id)
        degree[src] += 1
        degree[dst] += 1
        volume[src] += int(rel.total_amount_minor or 0)
        volume[dst] += int(rel.total_amount_minor or 0)
        if rel.relationship_type == "SHARES_COUNTERPARTY" or "inferred" in (rel.source_provenance or "").lower():
            inferred_edges += 1
        else:
            observed_edges += 1

    entity_map = {str(e.id): e for e in entities}
    high_connectivity = []
    for eid, deg in sorted(degree.items(), key=lambda kv: kv[1], reverse=True)[:10]:
        ent = entity_map.get(eid)
        if not ent:
            continue
        high_connectivity.append(
            {
                "entity_id": eid,
                "entity_type": ent.entity_type,
                "label": ent.display_label or ent.canonical_key,
                "tier": "INFERRED" if ent.resolution_kind == "inferred" else "OBSERVED",
                "degree": deg,
                "total_volume_minor": volume[eid],
            }
        )

    hypotheses: list[dict[str, str]] = []
    if high_connectivity and high_connectivity[0]["degree"] >= 3:
        top = high_connectivity[0]
        hypotheses.append(
            {
                "tier": "HYPOTHESIS",
                "statement": (
                    f"Entity '{top['label']}' exhibits elevated connectivity (degree={top['degree']}). "
                    "Requires analyst verification; topology does not imply criminal intent."
                ),
            }
        )

    return {
        "total_entities": len(entities),
        "total_relationships": len(relationships),
        "observed_relationships": observed_edges,
        "inferred_relationships": inferred_edges,
        "high_connectivity_entities": high_connectivity,
        "analytical_hypotheses": hypotheses,
    }
