"""Add OTP purpose binding and OIDC browser binding columns for Phase 1 security hardening.

Revision ID: 0011_phase1_audit_hardening
Revises: 0010_phase1_multi_auth
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_phase1_audit_hardening"
down_revision: str | None = "0010_phase1_multi_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("otp_challenges") as batch_op:
        batch_op.add_column(
            sa.Column("purpose", sa.String(length=32), nullable=False, server_default="login")
        )
    with op.batch_alter_table("oidc_states") as batch_op:
        batch_op.add_column(
            sa.Column("browser_binding_hash", sa.String(length=64), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("oidc_states") as batch_op:
        batch_op.drop_column("browser_binding_hash")
    with op.batch_alter_table("otp_challenges") as batch_op:
        batch_op.drop_column("purpose")
