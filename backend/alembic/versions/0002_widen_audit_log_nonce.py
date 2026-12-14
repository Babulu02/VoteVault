"""Widen audit_logs.nonce to 128 chars for 0x-prefixed 32-byte hex nonces on PostgreSQL.

Revision ID: 0002_widen_audit_nonce
Revises: 0001_phase1
Create Date: 2026-12-13 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0002_widen_audit_nonce"
down_revision = "0001_phase1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    if "audit_logs" in insp.get_table_names():
        with op.batch_alter_table("audit_logs") as batch_op:
            batch_op.alter_column(
                "nonce",
                existing_type=sa.String(length=64),
                type_=sa.String(length=128),
                existing_nullable=True,
            )


def downgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    if "audit_logs" in insp.get_table_names():
        with op.batch_alter_table("audit_logs") as batch_op:
            batch_op.alter_column(
                "nonce",
                existing_type=sa.String(length=128),
                type_=sa.String(length=64),
                existing_nullable=True,
            )
