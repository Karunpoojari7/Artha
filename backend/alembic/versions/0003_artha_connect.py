"""Add ARTHA CONNECT import batches, raw records, and normalized transaction fields.

Revision ID: 0003_artha_connect
Revises: 0002_artha_guard_auth
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_artha_connect"
down_revision: Union[str, None] = "0002_artha_guard_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "financial_connections",
        sa.Column("display_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "financial_connections",
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="synthetic"),
    )
    op.add_column(
        "financial_connections",
        sa.Column("freshness_status", sa.String(length=32), nullable=False, server_default="stale"),
    )
    op.add_column(
        "financial_connections",
        sa.Column("coverage_start", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "financial_connections",
        sa.Column("coverage_end", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "financial_connections",
        sa.Column("disconnected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "financial_connections",
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
    )

    with op.batch_alter_table("consents") as batch_op:
        batch_op.add_column(sa.Column("connection_id", sa.Uuid(), nullable=True))
        batch_op.create_index("ix_consents_connection_id", ["connection_id"])
        batch_op.create_foreign_key(
            "fk_consents_connection_id",
            "financial_connections",
            ["connection_id"],
            ["id"],
        )

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("consent_id", sa.Uuid(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="preview"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("invalid_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coverage_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("coverage_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("errors_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["connection_id"], ["financial_connections.id"]),
        sa.ForeignKeyConstraint(["consent_id"], ["consents.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_batches_user_id", "import_batches", ["user_id"])
    op.create_index("ix_import_batches_connection_id", "import_batches", ["connection_id"])

    op.create_table(
        "raw_transaction_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("source_provider", sa.String(length=64), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("record_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["import_batch_id"], ["import_batches.id"]),
        sa.ForeignKeyConstraint(["account_id"], ["bank_accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_raw_transaction_records_import_batch_id", "raw_transaction_records", ["import_batch_id"]
    )
    op.create_index(
        "ix_raw_transaction_records_account_id", "raw_transaction_records", ["account_id"]
    )

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("import_batch_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("raw_record_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("fingerprint", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("counterparty", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("upi_reference", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("merchant_name", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("merchant_category", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.create_index("ix_transactions_import_batch_id", ["import_batch_id"])
        batch_op.create_index("ix_transactions_fingerprint", ["fingerprint"])
        batch_op.create_unique_constraint(
            "uq_transactions_account_fingerprint", ["account_id", "fingerprint"]
        )
        batch_op.create_foreign_key(
            "fk_transactions_import_batch_id", "import_batches", ["import_batch_id"], ["id"]
        )
        batch_op.create_foreign_key(
            "fk_transactions_raw_record_id", "raw_transaction_records", ["raw_record_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_constraint("fk_transactions_raw_record_id", type_="foreignkey")
        batch_op.drop_constraint("fk_transactions_import_batch_id", type_="foreignkey")
        batch_op.drop_constraint("uq_transactions_account_fingerprint", type_="unique")
        batch_op.drop_index("ix_transactions_fingerprint")
        batch_op.drop_index("ix_transactions_import_batch_id")
        batch_op.drop_column("description")
        batch_op.drop_column("merchant_category")
        batch_op.drop_column("merchant_name")
        batch_op.drop_column("upi_reference")
        batch_op.drop_column("counterparty")
        batch_op.drop_column("fingerprint")
        batch_op.drop_column("raw_record_id")
        batch_op.drop_column("import_batch_id")

    op.drop_index("ix_raw_transaction_records_account_id", table_name="raw_transaction_records")
    op.drop_index("ix_raw_transaction_records_import_batch_id", table_name="raw_transaction_records")
    op.drop_table("raw_transaction_records")

    op.drop_index("ix_import_batches_connection_id", table_name="import_batches")
    op.drop_index("ix_import_batches_user_id", table_name="import_batches")
    op.drop_table("import_batches")

    with op.batch_alter_table("consents") as batch_op:
        batch_op.drop_constraint("fk_consents_connection_id", type_="foreignkey")
        batch_op.drop_index("ix_consents_connection_id")
        batch_op.drop_column("connection_id")

    op.drop_column("financial_connections", "metadata_json")
    op.drop_column("financial_connections", "disconnected_at")
    op.drop_column("financial_connections", "coverage_end")
    op.drop_column("financial_connections", "coverage_start")
    op.drop_column("financial_connections", "freshness_status")
    op.drop_column("financial_connections", "source_type")
    op.drop_column("financial_connections", "display_name")
