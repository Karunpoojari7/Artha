"""Add session metadata columns to refresh_tokens.

Revision ID: 0018_session_metadata
Revises: 0017_tx_anomaly_detection
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_session_metadata"
down_revision: str | None = "0017_tx_anomaly_detection"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("refresh_tokens", sa.Column("device_name", sa.String(length=128), nullable=True))
    op.add_column("refresh_tokens", sa.Column("platform", sa.String(length=32), nullable=True))
    op.add_column(
        "refresh_tokens", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("refresh_tokens", sa.Column("revoke_reason", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("refresh_tokens", "revoke_reason")
    op.drop_column("refresh_tokens", "last_used_at")
    op.drop_column("refresh_tokens", "platform")
    op.drop_column("refresh_tokens", "device_name")
