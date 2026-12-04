"""Add AI categorization suggestion, review status, and alternatives columns on transactions.

Revision ID: 0006_ai_categorization
Revises: 0005_import_batches
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_ai_categorization"
down_revision: Union[str, Sequence[str], None] = "0005_import_batches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("suggested_category_id", sa.String(length=36), nullable=True))
        batch.add_column(
            sa.Column(
                "category_review_status",
                sa.String(length=30),
                nullable=False,
                server_default="auto",
            )
        )
        batch.add_column(sa.Column("category_alternatives", sa.JSON(), nullable=True))
        batch.create_foreign_key(
            "fk_transactions_suggested_category_id",
            "categories",
            ["suggested_category_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_transactions_suggested_category_id", ["suggested_category_id"], unique=False)
        batch.create_index("ix_transactions_category_review_status", ["category_review_status"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.drop_index("ix_transactions_category_review_status")
        batch.drop_index("ix_transactions_suggested_category_id")
        batch.drop_constraint("fk_transactions_suggested_category_id", type_="foreignkey")
        batch.drop_column("category_alternatives")
        batch.drop_column("category_review_status")
        batch.drop_column("suggested_category_id")
