"""Add contract_address and deployment_id to elections for stale-chain detection.

Revision ID: 0003_election_deployment_cols
Revises: 0002_widen_audit_nonce
Create Date: 2026-12-14 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0003_election_deployment_cols"
down_revision = "0002_widen_audit_nonce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    if "elections" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("elections")}
        with op.batch_alter_table("elections") as batch_op:
            if "contract_address" not in cols:
                batch_op.add_column(sa.Column("contract_address", sa.String(length=42), nullable=True))
            if "deployment_id" not in cols:
                batch_op.add_column(sa.Column("deployment_id", sa.String(length=64), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    if "elections" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("elections")}
        with op.batch_alter_table("elections") as batch_op:
            if "deployment_id" in cols:
                batch_op.drop_column("deployment_id")
            if "contract_address" in cols:
                batch_op.drop_column("contract_address")
