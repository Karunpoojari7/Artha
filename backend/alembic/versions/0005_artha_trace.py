"""Add ARTHA TRACE graph builds, entities, relationships, and entity evidence tables.

Revision ID: 0005_artha_trace
Revises: 0004_artha_sentinel
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_artha_trace"
down_revision: Union[str, None] = "0004_artha_sentinel"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "trace_graph_builds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("graph_version", sa.String(length=32), nullable=False, server_default="trace-0.1.0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("node_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("edge_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("transaction_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_transaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("built_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_trace_graph_builds_user_id", "trace_graph_builds", ["user_id"])

    op.create_table(
        "trace_entities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("canonical_key", sa.String(length=256), nullable=False),
        sa.Column("display_label", sa.String(length=160), nullable=False),
        sa.Column("resolution_kind", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.String(length=128), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column("connection_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["bank_accounts.id"]),
        sa.ForeignKeyConstraint(["connection_id"], ["financial_connections.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "entity_type", "canonical_key", name="uq_trace_entities_user_type_key"
        ),
    )
    op.create_index("ix_trace_entities_user_id", "trace_entities", ["user_id"])
    op.create_index("idx_trace_entities_user_type", "trace_entities", ["user_id", "entity_type"])

    op.create_table(
        "trace_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("source_entity_id", sa.Uuid(), nullable=False),
        sa.Column("target_entity_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(length=48), nullable=False),
        sa.Column("transaction_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("total_amount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_provenance", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("supporting_transaction_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("assessment_refs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_entity_id"], ["trace_entities.id"]),
        sa.ForeignKeyConstraint(["target_entity_id"], ["trace_entities.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "source_entity_id",
            "target_entity_id",
            "relationship_type",
            name="uq_trace_rel_user_src_tgt_type",
        ),
    )
    op.create_index("ix_trace_relationships_user_id", "trace_relationships", ["user_id"])
    op.create_index(
        "ix_trace_relationships_source_entity_id", "trace_relationships", ["source_entity_id"]
    )
    op.create_index(
        "ix_trace_relationships_target_entity_id", "trace_relationships", ["target_entity_id"]
    )
    op.create_index(
        "idx_trace_rel_user_type", "trace_relationships", ["user_id", "relationship_type"]
    )

    op.create_table(
        "trace_entity_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_role", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["entity_id"], ["trace_entities.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "entity_id",
            "transaction_id",
            "evidence_role",
            name="uq_trace_entity_ev_entity_txn_role",
        ),
    )
    op.create_index("ix_trace_entity_evidence_entity_id", "trace_entity_evidence", ["entity_id"])
    op.create_index(
        "ix_trace_entity_evidence_transaction_id", "trace_entity_evidence", ["transaction_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_trace_entity_evidence_transaction_id", table_name="trace_entity_evidence")
    op.drop_index("ix_trace_entity_evidence_entity_id", table_name="trace_entity_evidence")
    op.drop_table("trace_entity_evidence")

    op.drop_index("idx_trace_rel_user_type", table_name="trace_relationships")
    op.drop_index("ix_trace_relationships_target_entity_id", table_name="trace_relationships")
    op.drop_index("ix_trace_relationships_source_entity_id", table_name="trace_relationships")
    op.drop_index("ix_trace_relationships_user_id", table_name="trace_relationships")
    op.drop_table("trace_relationships")

    op.drop_index("idx_trace_entities_user_type", table_name="trace_entities")
    op.drop_index("ix_trace_entities_user_id", table_name="trace_entities")
    op.drop_table("trace_entities")

    op.drop_index("ix_trace_graph_builds_user_id", table_name="trace_graph_builds")
    op.drop_table("trace_graph_builds")
