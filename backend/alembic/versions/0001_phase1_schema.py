"""Phase 1 schema: 3-role auth, Aadhaar blind index, hash-chained audit logs, election timer/results

Revision ID: 0001_phase1
Revises:
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "0001_phase1"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_col_if_missing(table: str, col: sa.Column, existing_cols: set[str]) -> None:
    if col.name not in existing_cols:
        op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    tables = set(insp.get_table_names())

    if "voters" not in tables:
        op.create_table(
            "voters",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("voter_id", sa.String(128), nullable=False, unique=True),
            sa.Column("voter_commitment", sa.String(66), nullable=False, unique=True),
            sa.Column("full_name", sa.String(255), nullable=True),
            sa.Column("aadhaar_blind_index", sa.String(64), nullable=True, unique=True),
            sa.Column("aadhaar_last4", sa.String(4), nullable=True),
            sa.Column("aadhaar_ciphertext", sa.LargeBinary(), nullable=True),
            sa.Column("contact_channel", sa.String(16), nullable=True),
            sa.Column("contact_value", sa.String(255), nullable=True),
            sa.Column("email", sa.String(255), nullable=True),
            sa.Column("phone", sa.String(32), nullable=True),
            sa.Column("is_adult", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("age_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consent_version", sa.String(32), nullable=True),
            sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consent_hash", sa.String(64), nullable=True),
            sa.Column("preferred_language", sa.String(16), nullable=False, server_default="en"),
            sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
            sa.Column("failed_face_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("face_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("face_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("otp_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("otp_fallback_triggered", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("pin_hash", sa.Text(), nullable=True),
            sa.Column("pin_failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("pin_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    else:
        vcols = {c["name"] for c in insp.get_columns("voters")}
        for col in [
            sa.Column("full_name", sa.String(255), nullable=True),
            sa.Column("aadhaar_blind_index", sa.String(64), nullable=True),
            sa.Column("aadhaar_last4", sa.String(4), nullable=True),
            sa.Column("aadhaar_ciphertext", sa.LargeBinary(), nullable=True),
            sa.Column("contact_channel", sa.String(16), nullable=True),
            sa.Column("contact_value", sa.String(255), nullable=True),
            sa.Column("is_adult", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("age_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consent_version", sa.String(32), nullable=True),
            sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consent_hash", sa.String(64), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
            sa.Column("pin_hash", sa.Text(), nullable=True),
            sa.Column("pin_failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("pin_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        ]:
            _add_col_if_missing("voters", col, vcols)

    if "admins" not in tables:
        op.create_table(
            "admins",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(64), nullable=False, unique=True),
            sa.Column("full_name", sa.String(255), nullable=False),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("aadhaar_blind_index", sa.String(64), nullable=False, unique=True),
            sa.Column("aadhaar_last4", sa.String(4), nullable=False),
            sa.Column("aadhaar_ciphertext", sa.LargeBinary(), nullable=True),
            sa.Column("password_hash", sa.Text(), nullable=False),
            sa.Column("status", sa.String(32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approved_by", sa.String(64), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "approvers" not in tables:
        op.create_table(
            "approvers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(64), nullable=False, unique=True),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("password_hash", sa.Text(), nullable=False),
            sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "audit_logs" in tables:
        acols = {c["name"] for c in insp.get_columns("audit_logs")}
        for col in [
            sa.Column("actor_role", sa.String(32), nullable=True),
            sa.Column("prev_hash", sa.String(64), nullable=True),
            sa.Column("row_hash", sa.String(64), nullable=True),
        ]:
            _add_col_if_missing("audit_logs", col, acols)

    if "elections" in tables:
        ecols = {c["name"] for c in insp.get_columns("elections")}
        for col in [
            sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
            sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=True),
            sa.Column("close_reason", sa.Text(), nullable=True),
            sa.Column("tally_hash", sa.String(66), nullable=True),
            sa.Column("winner_candidate_index", sa.Integer(), nullable=True),
            sa.Column("winner_name", sa.String(255), nullable=True),
            sa.Column("is_majority", sa.Boolean(), nullable=True),
            sa.Column("is_tie", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("tie_break_method", sa.String(128), nullable=True),
            sa.Column("tie_break_reason", sa.Text(), nullable=True),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("publish_tx_hash", sa.String(66), nullable=True),
        ]:
            _add_col_if_missing("elections", col, ecols)


def downgrade() -> None:
    op.drop_table("approvers")
    op.drop_table("admins")
