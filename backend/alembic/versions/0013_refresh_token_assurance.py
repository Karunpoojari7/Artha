"""Persist session assurance claims (amr, mfa_verified, mfa_level, auth_time) on refresh_tokens.

Revision ID: 0013_refresh_token_assurance
Revises: 0012_passkey_totp_recovery
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_refresh_token_assurance"
down_revision: str | None = "0012_passkey_totp_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
    op.add_column(
        "refresh_tokens",
        sa.Column("amr", json_type, nullable=False, server_default=sa.text("'[\"pwd\"]'")),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column("mfa_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column("mfa_level", sa.String(length=24), nullable=False, server_default="none"),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column("auth_time", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("refresh_tokens", "auth_time")
    op.drop_column("refresh_tokens", "mfa_level")
    op.drop_column("refresh_tokens", "mfa_verified")
    op.drop_column("refresh_tokens", "amr")
