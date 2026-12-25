"""Add scam_model_versions table and retention/status/version columns on scam_scans.

Revision ID: 0016_scam_versions_retention
Revises: 0015_artha_scam_detection
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_scam_versions_retention"
down_revision: str | None = "0015_artha_scam_detection"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scam_model_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("engine_version", sa.String(length=64), nullable=False),
        sa.Column("ruleset_version", sa.String(length=64), nullable=False),
        sa.Column("url_model_version", sa.String(length=64), nullable=True),
        sa.Column("message_model_version", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "engine_version", "ruleset_version", name="uq_scam_model_ruleset_version"
        ),
    )

    with op.batch_alter_table("scam_scans") as batch_op:
        batch_op.add_column(
            sa.Column(
                "analysis_status",
                sa.String(length=32),
                nullable=False,
                server_default="completed",
            )
        )
        batch_op.add_column(
            sa.Column(
                "model_version",
                sa.String(length=64),
                nullable=False,
                server_default="m1-1.0.0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "ruleset_version",
                sa.String(length=64),
                nullable=False,
                server_default="m1-rules-2026.12",
            )
        )
        batch_op.add_column(
            sa.Column("retention_expires_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index("ix_scam_scans_retention_expires_at", ["retention_expires_at"])


def downgrade() -> None:
    with op.batch_alter_table("scam_scans") as batch_op:
        batch_op.drop_index("ix_scam_scans_retention_expires_at")
        batch_op.drop_column("retention_expires_at")
        batch_op.drop_column("ruleset_version")
        batch_op.drop_column("model_version")
        batch_op.drop_column("analysis_status")

    op.drop_table("scam_model_versions")
