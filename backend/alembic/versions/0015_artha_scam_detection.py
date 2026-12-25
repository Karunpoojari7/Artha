"""Add Model 1 Scam Detection tables (scam_scans, scam_scan_indicators, scam_scan_feedback).

Revision ID: 0015_artha_scam_detection
Revises: 0014_outbox_and_idempotency
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015_artha_scam_detection"
down_revision: str | None = "0014_outbox_and_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "scam_scans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("scan_type", sa.String(length=24), nullable=False),
        sa.Column("input_fingerprint", sa.String(length=128), nullable=False),
        sa.Column("normalized_host", sa.String(length=255), nullable=True),
        sa.Column("redacted_preview", sa.String(length=256), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=True),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("uncertainty_state", sa.String(length=32), nullable=False),
        sa.Column("scam_category", sa.String(length=64), nullable=False),
        sa.Column("summary_explanation", sa.Text(), nullable=False),
        sa.Column("recommended_actions_json", json_type, nullable=False),
        sa.Column("model_info_json", json_type, nullable=False),
        sa.Column("threat_intel_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scam_scans_user_id", "scam_scans", ["user_id"])
    op.create_index("ix_scam_scans_scan_type", "scam_scans", ["scan_type"])
    op.create_index("ix_scam_scans_input_fingerprint", "scam_scans", ["input_fingerprint"])
    op.create_index("ix_scam_scans_normalized_host", "scam_scans", ["normalized_host"])
    op.create_index("ix_scam_scans_risk_level", "scam_scans", ["risk_level"])
    op.create_index("ix_scam_scans_created_at", "scam_scans", ["created_at"])

    op.create_table(
        "scam_scan_indicators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scan_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("evidence", sa.String(length=512), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["scan_id"], ["scam_scans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scam_scan_indicators_scan_id", "scam_scan_indicators", ["scan_id"])
    op.create_index("ix_scam_scan_indicators_code", "scam_scan_indicators", ["code"])

    op.create_table(
        "scam_scan_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scan_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=True),
        sa.Column("notes_redacted", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["scan_id"], ["scam_scans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scam_scan_feedback_scan_id", "scam_scan_feedback", ["scan_id"])
    op.create_index("ix_scam_scan_feedback_user_id", "scam_scan_feedback", ["user_id"])
    op.create_index("ix_scam_scan_feedback_label", "scam_scan_feedback", ["label"])


def downgrade() -> None:
    op.drop_index("ix_scam_scan_feedback_label", table_name="scam_scan_feedback")
    op.drop_index("ix_scam_scan_feedback_user_id", table_name="scam_scan_feedback")
    op.drop_index("ix_scam_scan_feedback_scan_id", table_name="scam_scan_feedback")
    op.drop_table("scam_scan_feedback")

    op.drop_index("ix_scam_scan_indicators_code", table_name="scam_scan_indicators")
    op.drop_index("ix_scam_scan_indicators_scan_id", table_name="scam_scan_indicators")
    op.drop_table("scam_scan_indicators")

    op.drop_index("ix_scam_scans_created_at", table_name="scam_scans")
    op.drop_index("ix_scam_scans_risk_level", table_name="scam_scans")
    op.drop_index("ix_scam_scans_normalized_host", table_name="scam_scans")
    op.drop_index("ix_scam_scans_input_fingerprint", table_name="scam_scans")
    op.drop_index("ix_scam_scans_scan_type", table_name="scam_scans")
    op.drop_index("ix_scam_scans_user_id", table_name="scam_scans")
    op.drop_table("scam_scans")
