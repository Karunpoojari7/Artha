"""Add ARTHA INTEL indicators, contextual relationships, and lifecycle events.

Revision ID: 0009_artha_intel_context
Revises: 0008_artha_intel
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_artha_intel_context"
down_revision: str | None = "0008_artha_intel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "intel_indicators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("indicator_type", sa.String(length=32), nullable=False),
        sa.Column("indicator_value", sa.String(length=256), nullable=False),
        sa.Column("protected_value", sa.String(length=256), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("provenance_json", sa.JSON(), nullable=False),
        sa.Column("epistemic_class", sa.String(length=32), nullable=False),
        sa.Column("confidence_level", sa.String(length=16), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("analyst_notes", sa.Text(), nullable=True),
        sa.Column("linked_alert_id", sa.Uuid(), nullable=True),
        sa.Column("linked_case_id", sa.Uuid(), nullable=True),
        sa.Column("linked_evidence_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["linked_alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["linked_case_id"], ["investigation_cases.id"]),
        sa.ForeignKeyConstraint(["linked_evidence_id"], ["case_evidence.id"]),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "fingerprint", name="uq_intel_indicator_owner_fingerprint"),
    )
    op.create_index("ix_intel_indicators_owner_user_id", "intel_indicators", ["owner_user_id"])
    op.create_index("ix_intel_indicators_linked_alert_id", "intel_indicators", ["linked_alert_id"])
    op.create_index("ix_intel_indicators_linked_case_id", "intel_indicators", ["linked_case_id"])
    op.create_index(
        "idx_intel_indicators_owner_type_status",
        "intel_indicators",
        ["owner_user_id", "indicator_type", "verification_status"],
    )

    op.create_table(
        "intel_context_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("source_indicator_id", sa.Uuid(), nullable=False),
        sa.Column("target_indicator_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(length=48), nullable=False),
        sa.Column("classification", sa.String(length=24), nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("provenance_ref", sa.String(length=256), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("linked_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("linked_alert_id", sa.Uuid(), nullable=True),
        sa.Column("linked_case_id", sa.Uuid(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["linked_alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["linked_case_id"], ["investigation_cases.id"]),
        sa.ForeignKeyConstraint(["linked_transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["source_indicator_id"], ["intel_indicators.id"]),
        sa.ForeignKeyConstraint(["target_indicator_id"], ["intel_indicators.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_user_id",
            "source_indicator_id",
            "target_indicator_id",
            "relationship_type",
            name="uq_intel_ctx_rel_unique",
        ),
    )
    op.create_index("ix_intel_context_relationships_owner_user_id", "intel_context_relationships", ["owner_user_id"])
    op.create_index(
        "ix_intel_context_relationships_source_indicator_id",
        "intel_context_relationships",
        ["source_indicator_id"],
    )
    op.create_index(
        "ix_intel_context_relationships_target_indicator_id",
        "intel_context_relationships",
        ["target_indicator_id"],
    )

    op.create_table(
        "intel_indicator_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("indicator_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["indicator_id"], ["intel_indicators.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intel_indicator_events_indicator_id", "intel_indicator_events", ["indicator_id"])


def downgrade() -> None:
    op.drop_index("ix_intel_indicator_events_indicator_id", table_name="intel_indicator_events")
    op.drop_table("intel_indicator_events")
    op.drop_index("ix_intel_context_relationships_target_indicator_id", table_name="intel_context_relationships")
    op.drop_index("ix_intel_context_relationships_source_indicator_id", table_name="intel_context_relationships")
    op.drop_index("ix_intel_context_relationships_owner_user_id", table_name="intel_context_relationships")
    op.drop_table("intel_context_relationships")
    op.drop_index("idx_intel_indicators_owner_type_status", table_name="intel_indicators")
    op.drop_index("ix_intel_indicators_linked_case_id", table_name="intel_indicators")
    op.drop_index("ix_intel_indicators_linked_alert_id", table_name="intel_indicators")
    op.drop_index("ix_intel_indicators_owner_user_id", table_name="intel_indicators")
    op.drop_table("intel_indicators")
