"""Add ARTHA ALERT correlation, lifecycle, assignment, escalation, notification, and policy tables.

Revision ID: 0006_artha_alert
Revises: 0005_artha_trace
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_artha_alert"
down_revision: Union[str, None] = "0005_artha_trace"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("alerts") as batch_op:
        batch_op.add_column(sa.Column("account_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("source_module", sa.String(length=32), nullable=False, server_default="ARTHA_SENTINEL")
        )
        batch_op.add_column(sa.Column("correlation_key", sa.String(length=128), nullable=True))
        batch_op.add_column(
            sa.Column("correlation_version", sa.String(length=32), nullable=False, server_default="corr-0.1.0")
        )
        batch_op.add_column(
            sa.Column("severity", sa.String(length=16), nullable=False, server_default="MEDIUM")
        )
        batch_op.add_column(
            sa.Column("priority_score", sa.Numeric(precision=5, scale=2), nullable=False, server_default="50.00")
        )
        batch_op.add_column(
            sa.Column("priority_level", sa.String(length=16), nullable=False, server_default="P3")
        )
        batch_op.add_column(
            sa.Column("sentinel_score", sa.Numeric(precision=5, scale=2), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "title",
                sa.String(length=160),
                nullable=False,
                server_default="Potentially suspicious activity detected",
            )
        )
        batch_op.add_column(sa.Column("explanation", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("financial_exposure_minor", sa.BigInteger(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("assigned_analyst_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("source_event_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index("ix_alerts_account_id", ["account_id"])
        batch_op.create_index("ix_alerts_correlation_key", ["correlation_key"])
        batch_op.create_index("ix_alerts_assigned_analyst_id", ["assigned_analyst_id"])
        batch_op.create_foreign_key(
            "fk_alerts_account_id", "bank_accounts", ["account_id"], ["id"]
        )
        batch_op.create_foreign_key(
            "fk_alerts_assigned_analyst_id", "users", ["assigned_analyst_id"], ["id"]
        )

    op.create_table(
        "alert_source_references",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("source_module", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("source_ref_id", sa.String(length=128), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column("assessment_id", sa.Uuid(), nullable=True),
        sa.Column("rule_id", sa.String(length=64), nullable=True),
        sa.Column("rule_version", sa.String(length=32), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column("engine_version", sa.String(length=32), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["assessment_id"], ["risk_assessments.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_module",
            "source_type",
            "source_ref_id",
            name="uq_alert_src_ref_unique_finding",
        ),
    )
    op.create_index("ix_alert_source_references_alert_id", "alert_source_references", ["alert_id"])

    op.create_table(
        "alert_lifecycle_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alert_lifecycle_events_alert_id", "alert_lifecycle_events", ["alert_id"])

    op.create_table(
        "alert_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("assigned_by", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alert_assignments_alert_id", "alert_assignments", ["alert_id"])

    op.create_table(
        "alert_comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alert_comments_alert_id", "alert_comments", ["alert_id"])

    op.create_table(
        "alert_escalations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.String(length=64), nullable=False),
        sa.Column("escalated_by", sa.Uuid(), nullable=True),
        sa.Column("escalated_to_role", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("acknowledged_by", sa.Uuid(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["acknowledged_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["escalated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alert_escalations_alert_id", "alert_escalations", ["alert_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="in_app"),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False, server_default="delivered"),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"]),
        sa.ForeignKeyConstraint(["recipient_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_recipient_id", "notifications", ["recipient_id"])
    op.create_index("ix_notifications_alert_id", "notifications", ["alert_id"])
    op.create_index("idx_notifications_recipient_read", "notifications", ["recipient_id", "is_read"])

    op.create_table(
        "alert_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_key", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column("config_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("policy_key"),
    )


def downgrade() -> None:
    op.drop_table("alert_policies")
    op.drop_index("idx_notifications_recipient_read", table_name="notifications")
    op.drop_index("ix_notifications_alert_id", table_name="notifications")
    op.drop_index("ix_notifications_recipient_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_alert_escalations_alert_id", table_name="alert_escalations")
    op.drop_table("alert_escalations")
    op.drop_index("ix_alert_comments_alert_id", table_name="alert_comments")
    op.drop_table("alert_comments")
    op.drop_index("ix_alert_assignments_alert_id", table_name="alert_assignments")
    op.drop_table("alert_assignments")
    op.drop_index("ix_alert_lifecycle_events_alert_id", table_name="alert_lifecycle_events")
    op.drop_table("alert_lifecycle_events")
    op.drop_index("ix_alert_source_references_alert_id", table_name="alert_source_references")
    op.drop_table("alert_source_references")

    with op.batch_alter_table("alerts") as batch_op:
        batch_op.drop_constraint("fk_alerts_assigned_analyst_id", type_="foreignkey")
        batch_op.drop_constraint("fk_alerts_account_id", type_="foreignkey")
        batch_op.drop_index("ix_alerts_assigned_analyst_id")
        batch_op.drop_index("ix_alerts_correlation_key")
        batch_op.drop_index("ix_alerts_account_id")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("resolved_at")
        batch_op.drop_column("acknowledged_at")
        batch_op.drop_column("source_event_at")
        batch_op.drop_column("assigned_analyst_id")
        batch_op.drop_column("financial_exposure_minor")
        batch_op.drop_column("explanation")
        batch_op.drop_column("title")
        batch_op.drop_column("sentinel_score")
        batch_op.drop_column("priority_level")
        batch_op.drop_column("priority_score")
        batch_op.drop_column("severity")
        batch_op.drop_column("correlation_version")
        batch_op.drop_column("correlation_key")
        batch_op.drop_column("source_module")
        batch_op.drop_column("account_id")
