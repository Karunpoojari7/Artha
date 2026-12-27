"""Add Model 2 transaction anomaly detection tables.

Revision ID: 0017_tx_anomaly_detection
Revises: 0016_scam_versions_retention
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_tx_anomaly_detection"
down_revision: str | None = "0016_scam_versions_retention"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_transaction_baselines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("scope_account_id", sa.Uuid(), nullable=True),
        sa.Column(
            "baseline_version", sa.String(length=32), nullable=False, server_default="m2-base-1.0"
        ),
        sa.Column("window_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "baseline_status",
            sa.String(length=24),
            nullable=False,
            server_default="INSUFFICIENT_DATA",
        ),
        sa.Column("median_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("mad_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("p90_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "avg_daily_tx_count",
            sa.Numeric(precision=8, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("active_hours_histogram", sa.JSON(), nullable=False),
        sa.Column("channel_distribution", sa.JSON(), nullable=False),
        sa.Column("known_counterparties_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_transaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["scope_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "scope_account_id", name="uq_user_tx_baseline_user_account"),
    )
    op.create_index(
        "ix_user_transaction_baselines_user_id",
        "user_transaction_baselines",
        ["user_id"],
    )
    op.create_index(
        "ix_user_transaction_baselines_scope_account_id",
        "user_transaction_baselines",
        ["scope_account_id"],
    )
    op.create_index(
        "ix_user_transaction_baselines_baseline_status",
        "user_transaction_baselines",
        ["baseline_status"],
    )
    op.create_index(
        "idx_user_tx_baseline_user_status",
        "user_transaction_baselines",
        ["user_id", "baseline_status"],
    )
    op.create_index(
        "uq_user_tx_baseline_user_wide",
        "user_transaction_baselines",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("scope_account_id IS NULL"),
        sqlite_where=sa.text("scope_account_id IS NULL"),
    )

    op.create_table(
        "transaction_anomaly_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("anomaly_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column(
            "confidence_level", sa.String(length=24), nullable=False, server_default="low"
        ),
        sa.Column("baseline_quality", sa.String(length=24), nullable=False),
        sa.Column(
            "detection_method",
            sa.String(length=64),
            nullable=False,
            server_default="statistical_behavioral_v1",
        ),
        sa.Column(
            "model_version", sa.String(length=64), nullable=False, server_default="m2-1.0.0"
        ),
        sa.Column(
            "baseline_version", sa.String(length=32), nullable=False, server_default="m2-base-1.0"
        ),
        sa.Column("summary_explanation", sa.Text(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("feature_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "anomaly_score IS NULL OR (anomaly_score >= 0 AND anomaly_score <= 100)",
            name="ck_tx_anomaly_score_range",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["baseline_id"], ["user_transaction_baselines.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_transaction_anomaly_analyses_user_id",
        "transaction_anomaly_analyses",
        ["user_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_analyses_account_id",
        "transaction_anomaly_analyses",
        ["account_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_analyses_transaction_id",
        "transaction_anomaly_analyses",
        ["transaction_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_analyses_status",
        "transaction_anomaly_analyses",
        ["status"],
    )
    op.create_index(
        "ix_transaction_anomaly_analyses_created_at",
        "transaction_anomaly_analyses",
        ["created_at"],
    )
    op.create_index(
        "idx_tx_anomaly_user_time",
        "transaction_anomaly_analyses",
        ["user_id", "created_at"],
    )

    op.create_table(
        "transaction_anomaly_indicators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("indicator_code", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["analysis_id"], ["transaction_anomaly_analyses.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_transaction_anomaly_indicators_analysis_id",
        "transaction_anomaly_indicators",
        ["analysis_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_indicators_indicator_code",
        "transaction_anomaly_indicators",
        ["indicator_code"],
    )

    op.create_table(
        "transaction_anomaly_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("verdict", sa.String(length=32), nullable=False),
        sa.Column("notes_redacted", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_id"], ["transaction_anomaly_analyses.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_transaction_anomaly_feedback_analysis_id",
        "transaction_anomaly_feedback",
        ["analysis_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_feedback_user_id",
        "transaction_anomaly_feedback",
        ["user_id"],
    )
    op.create_index(
        "ix_transaction_anomaly_feedback_verdict",
        "transaction_anomaly_feedback",
        ["verdict"],
    )


def downgrade() -> None:
    op.drop_index("ix_transaction_anomaly_feedback_verdict", table_name="transaction_anomaly_feedback")
    op.drop_index("ix_transaction_anomaly_feedback_user_id", table_name="transaction_anomaly_feedback")
    op.drop_index("ix_transaction_anomaly_feedback_analysis_id", table_name="transaction_anomaly_feedback")
    op.drop_table("transaction_anomaly_feedback")

    op.drop_index("ix_transaction_anomaly_indicators_indicator_code", table_name="transaction_anomaly_indicators")
    op.drop_index("ix_transaction_anomaly_indicators_analysis_id", table_name="transaction_anomaly_indicators")
    op.drop_table("transaction_anomaly_indicators")

    op.drop_index("idx_tx_anomaly_user_time", table_name="transaction_anomaly_analyses")
    op.drop_index("ix_transaction_anomaly_analyses_created_at", table_name="transaction_anomaly_analyses")
    op.drop_index("ix_transaction_anomaly_analyses_status", table_name="transaction_anomaly_analyses")
    op.drop_index("ix_transaction_anomaly_analyses_transaction_id", table_name="transaction_anomaly_analyses")
    op.drop_index("ix_transaction_anomaly_analyses_account_id", table_name="transaction_anomaly_analyses")
    op.drop_index("ix_transaction_anomaly_analyses_user_id", table_name="transaction_anomaly_analyses")
    op.drop_table("transaction_anomaly_analyses")

    op.drop_index("uq_user_tx_baseline_user_wide", table_name="user_transaction_baselines")
    op.drop_index("idx_user_tx_baseline_user_status", table_name="user_transaction_baselines")
    op.drop_index("ix_user_transaction_baselines_baseline_status", table_name="user_transaction_baselines")
    op.drop_index("ix_user_transaction_baselines_scope_account_id", table_name="user_transaction_baselines")
    op.drop_index("ix_user_transaction_baselines_user_id", table_name="user_transaction_baselines")
    op.drop_table("user_transaction_baselines")
