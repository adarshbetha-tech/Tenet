"""Align legacy Round 0 DateTime columns to TIMESTAMPTZ on PostgreSQL.

Revision ID: 0004_pg_timestamptz
Revises: 0003_otp_phone_verif
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_pg_timestamptz"
down_revision: Union[str, Sequence[str], None] = "0003_otp_phone_verif"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY_DATETIME_COLUMNS: list[tuple[str, str]] = [
    ("users", "created_at"),
    ("users", "updated_at"),
    ("accounts", "created_at"),
    ("accounts", "updated_at"),
    ("raw_ingests", "created_at"),
    ("transactions", "date"),
    ("transactions", "created_at"),
    ("transactions", "updated_at"),
    ("merchant_rules", "created_at"),
    ("budgets", "created_at"),
    ("budgets", "updated_at"),
    ("goals", "target_date"),
    ("goals", "created_at"),
    ("goals", "updated_at"),
    ("recurring_items", "next_due_date"),
    ("recurring_items", "last_seen_date"),
    ("recurring_items", "created_at"),
    ("recurring_items", "updated_at"),
    ("families", "created_at"),
    ("family_members", "created_at"),
    ("approval_requests", "created_at"),
    ("approval_requests", "updated_at"),
    ("business_parties", "created_at"),
    ("business_invoices", "due_date"),
    ("business_invoices", "created_at"),
    ("audit_log", "created_at"),
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table_name, col_name in LEGACY_DATETIME_COLUMNS:
        op.alter_column(
            table_name,
            col_name,
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            postgresql_using=f"{col_name} AT TIME ZONE 'UTC'",
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table_name, col_name in reversed(LEGACY_DATETIME_COLUMNS):
        op.alter_column(
            table_name,
            col_name,
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            postgresql_using=f"{col_name} AT TIME ZONE 'UTC'",
        )
