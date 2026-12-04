"""Add statement import batch metadata, file SHA-256 index, and active dedupe partial index.

Revision ID: 0005_import_batches
Revises: 0004_pg_timestamptz
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_import_batches"
down_revision: Union[str, Sequence[str], None] = "0004_pg_timestamptz"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("raw_ingests", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("file_sha256", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("apply_to_balance", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("ambiguous_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("preview_rows", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_index("ix_raw_ingests_file_sha256", "raw_ingests", ["file_sha256"], unique=False)
    op.create_index(
        "uq_raw_ingest_ws_active_sha256",
        "raw_ingests",
        ["workspace_id", "file_sha256"],
        unique=True,
        sqlite_where=sa.text("file_sha256 IS NOT NULL AND status IN ('processed', 'confirmed')"),
        postgresql_where=sa.text("file_sha256 IS NOT NULL AND status IN ('processed', 'confirmed')"),
    )

    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.drop_constraint("uq_tx_workspace_dedupe", type_="unique")

    op.create_index(
        "uq_tx_ws_active_dedupe",
        "transactions",
        ["workspace_id", "dedupe_hash"],
        unique=True,
        sqlite_where=sa.text("is_deleted = 0 AND status != 'reversed'"),
        postgresql_where=sa.text("is_deleted = false AND status != 'reversed'"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    op.drop_index("uq_tx_ws_active_dedupe", table_name="transactions")
    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.create_unique_constraint("uq_tx_workspace_dedupe", ["workspace_id", "dedupe_hash"])

    op.drop_index("uq_raw_ingest_ws_active_sha256", table_name="raw_ingests")
    op.drop_index("ix_raw_ingests_file_sha256", table_name="raw_ingests")
    with op.batch_alter_table("raw_ingests", recreate=recreate_mode) as batch:
        batch.drop_column("reversed_at")
        batch.drop_column("confirmed_at")
        batch.drop_column("preview_rows")
        batch.drop_column("ambiguous_count")
        batch.drop_column("duplicate_count")
        batch.drop_column("total_rows")
        batch.drop_column("apply_to_balance")
        batch.drop_column("file_sha256")
