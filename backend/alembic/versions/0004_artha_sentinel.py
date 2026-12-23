"""Add ARTHA SENTINEL risk assessment extensions, rules, findings, evidence refs, and ML model registry.

Revision ID: 0004_artha_sentinel
Revises: 0003_artha_connect
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_artha_sentinel"
down_revision: Union[str, None] = "0003_artha_connect"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("account_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("score_type", sa.String(length=32), nullable=False, server_default="heuristic_index")
        )
        batch_op.add_column(
            sa.Column(
                "detection_method",
                sa.String(length=64),
                nullable=False,
                server_default="hybrid_rules_iforest",
            )
        )
        batch_op.add_column(
            sa.Column("engine_version", sa.String(length=32), nullable=False, server_default="sentinel-0.1.0")
        )
        batch_op.add_column(
            sa.Column("feature_version", sa.String(length=32), nullable=False, server_default="feat-0.1.0")
        )
        batch_op.add_column(sa.Column("explanation", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("limitations", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(
            sa.Column("features_snapshot", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.create_index("ix_risk_assessments_user_id", ["user_id"])
        batch_op.create_index("ix_risk_assessments_account_id", ["account_id"])
        batch_op.create_foreign_key("fk_risk_assessments_user_id", "users", ["user_id"], ["id"])
        batch_op.create_foreign_key(
            "fk_risk_assessments_account_id", "bank_accounts", ["account_id"], ["id"]
        )

    op.create_table(
        "detection_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("thresholds_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rule_id"),
    )

    op.create_table(
        "detection_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("score_contribution", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["risk_assessments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_detection_findings_assessment_id", "detection_findings", ["assessment_id"])
    op.create_index("ix_detection_findings_rule_id", "detection_findings", ["rule_id"])

    op.create_table(
        "assessment_evidence_refs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=True),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("role_in_evidence", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["risk_assessments.id"]),
        sa.ForeignKeyConstraint(["finding_id"], ["detection_findings.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assessment_evidence_refs_assessment_id", "assessment_evidence_refs", ["assessment_id"]
    )
    op.create_index(
        "ix_assessment_evidence_refs_finding_id", "assessment_evidence_refs", ["finding_id"]
    )
    op.create_index(
        "ix_assessment_evidence_refs_transaction_id",
        "assessment_evidence_refs",
        ["transaction_id"],
    )

    op.create_table(
        "ml_model_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("feature_schema_version", sa.String(length=32), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("training_source", sa.String(length=128), nullable=False),
        sa.Column("training_sample_count", sa.Integer(), nullable=False),
        sa.Column("random_seed", sa.Integer(), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_version"),
    )


def downgrade() -> None:
    op.drop_table("ml_model_versions")
    op.drop_index("ix_assessment_evidence_refs_transaction_id", table_name="assessment_evidence_refs")
    op.drop_index("ix_assessment_evidence_refs_finding_id", table_name="assessment_evidence_refs")
    op.drop_index("ix_assessment_evidence_refs_assessment_id", table_name="assessment_evidence_refs")
    op.drop_table("assessment_evidence_refs")
    op.drop_index("ix_detection_findings_rule_id", table_name="detection_findings")
    op.drop_index("ix_detection_findings_assessment_id", table_name="detection_findings")
    op.drop_table("detection_findings")
    op.drop_table("detection_rules")

    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.drop_constraint("fk_risk_assessments_account_id", type_="foreignkey")
        batch_op.drop_constraint("fk_risk_assessments_user_id", type_="foreignkey")
        batch_op.drop_index("ix_risk_assessments_account_id")
        batch_op.drop_index("ix_risk_assessments_user_id")
        batch_op.drop_column("features_snapshot")
        batch_op.drop_column("limitations")
        batch_op.drop_column("explanation")
        batch_op.drop_column("feature_version")
        batch_op.drop_column("engine_version")
        batch_op.drop_column("detection_method")
        batch_op.drop_column("score_type")
        batch_op.drop_column("account_id")
        batch_op.drop_column("user_id")
