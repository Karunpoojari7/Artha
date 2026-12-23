"""Add ARTHA INTEL analyses, findings, correlations, recommendations, and review events tables.

Revision ID: 0008_artha_intel
Revises: 0007_artha_response
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_artha_intel"
down_revision: str | None = "0007_artha_response"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "intel_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("triggered_by", sa.Uuid(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("feature_version", sa.String(length=32), nullable=False),
        sa.Column("scoring_version", sa.String(length=32), nullable=False),
        sa.Column("transactions_analyzed", sa.Integer(), nullable=False),
        sa.Column("findings_count", sa.Integer(), nullable=False),
        sa.Column("deduplicated_exposure_minor", sa.BigInteger(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["triggered_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_intel_analyses_owner_time", "intel_analyses", ["owner_user_id", "created_at"])

    op.create_table(
        "intel_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("pattern_code", sa.String(length=32), nullable=False),
        sa.Column("detection_category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("detection_method", sa.String(length=64), nullable=False),
        sa.Column("feature_version", sa.String(length=32), nullable=False),
        sa.Column("scoring_version", sa.String(length=32), nullable=False),
        sa.Column("evidential_strength", sa.String(length=32), nullable=False),
        sa.Column("confidence_rationale", sa.Text(), nullable=False),
        sa.Column("intel_score", sa.Integer(), nullable=False),
        sa.Column("score_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("transaction_refs_json", sa.JSON(), nullable=False),
        sa.Column("entity_refs_json", sa.JSON(), nullable=False),
        sa.Column("deduplicated_exposure_minor", sa.BigInteger(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("suggested_actions_json", sa.JSON(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("linked_alert_id", sa.Uuid(), nullable=True),
        sa.Column("linked_case_id", sa.Uuid(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["intel_analyses.id"]),
        sa.ForeignKeyConstraint(["linked_alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["linked_case_id"], ["investigation_cases.id"]),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "fingerprint", name="uq_intel_finding_owner_fingerprint"),
    )
    op.create_index("idx_intel_findings_analysis", "intel_findings", ["analysis_id"])
    op.create_index("idx_intel_findings_owner_pattern", "intel_findings", ["owner_user_id", "pattern_code"])

    op.create_table(
        "intel_correlations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("source_module", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("correlation_reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["intel_findings.id"]),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("finding_id", "source_module", "source_id", name="uq_intel_corr_finding_source"),
    )
    op.create_index("idx_intel_corr_finding", "intel_correlations", ["finding_id"])

    op.create_table(
        "intel_recommendations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("priority_rank", sa.Integer(), nullable=False),
        sa.Column("action_title", sa.String(length=200), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["intel_findings.id"]),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_intel_rec_finding", "intel_recommendations", ["finding_id"])

    op.create_table(
        "intel_review_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=True),
        sa.Column("observation", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["finding_id"], ["intel_findings.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_intel_review_finding", "intel_review_events", ["finding_id"])


def downgrade() -> None:
    op.drop_index("idx_intel_review_finding", table_name="intel_review_events")
    op.drop_table("intel_review_events")
    op.drop_index("idx_intel_rec_finding", table_name="intel_recommendations")
    op.drop_table("intel_recommendations")
    op.drop_index("idx_intel_corr_finding", table_name="intel_correlations")
    op.drop_table("intel_correlations")
    op.drop_index("idx_intel_findings_owner_pattern", table_name="intel_findings")
    op.drop_index("idx_intel_findings_analysis", table_name="intel_findings")
    op.drop_table("intel_findings")
    op.drop_index("idx_intel_analyses_owner_time", table_name="intel_analyses")
    op.drop_table("intel_analyses")
