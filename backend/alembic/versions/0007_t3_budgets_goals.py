"""T3 schema updates: configurable budgets, goal priority/archival, and notification dedupe keys.

Revision ID: 0007_t3_budgets_goals
Revises: 0006_ai_categorization
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_t3_budgets_goals"
down_revision: Union[str, Sequence[str], None] = "0006_ai_categorization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    recreate_mode = "always" if is_sqlite else "auto"

    with op.batch_alter_table("budgets", recreate=recreate_mode) as batch:
        batch.drop_constraint("uq_budget_ws_cat", type_="unique")
        batch.alter_column("category_id", existing_type=sa.String(length=36), nullable=True)
        batch.add_column(sa.Column("name", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("warning_threshold_pct", sa.Integer(), nullable=False, server_default="80"))
        batch.add_column(sa.Column("critical_threshold_pct", sa.Integer(), nullable=False, server_default="100"))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.create_check_constraint(
            "ck_budget_warn_pct", "warning_threshold_pct BETWEEN 1 AND 100"
        )
        batch.create_check_constraint(
            "ck_budget_crit_pct", "critical_threshold_pct BETWEEN 1 AND 200"
        )
        batch.create_index("ix_budgets_is_active", ["is_active"], unique=False)
        batch.create_index(
            "uq_budget_ws_cat_active",
            ["workspace_id", "category_id"],
            unique=True,
            sqlite_where=sa.text("category_id IS NOT NULL AND is_active = 1"),
            postgresql_where=sa.text("category_id IS NOT NULL AND is_active = true"),
        )
        batch.create_index(
            "uq_budget_ws_monthly_active",
            ["workspace_id"],
            unique=True,
            sqlite_where=sa.text("category_id IS NULL AND is_active = 1"),
            postgresql_where=sa.text("category_id IS NULL AND is_active = true"),
        )

    with op.batch_alter_table("goals", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.create_check_constraint("ck_goal_priority_valid", "priority IN ('high', 'medium', 'low')")
        batch.create_index("ix_goals_is_active", ["is_active"], unique=False)

    with op.batch_alter_table("notifications", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("dedupe_key", sa.String(length=120), nullable=True))
        batch.create_index("ix_notifications_dedupe_key", ["dedupe_key"], unique=False)
        batch.create_index(
            "uq_notif_ws_user_dedupe",
            ["workspace_id", "recipient_user_id", "dedupe_key"],
            unique=True,
            sqlite_where=sa.text("dedupe_key IS NOT NULL"),
            postgresql_where=sa.text("dedupe_key IS NOT NULL"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("notifications", recreate=recreate_mode) as batch:
        batch.drop_index("uq_notif_ws_user_dedupe")
        batch.drop_index("ix_notifications_dedupe_key")
        batch.drop_column("dedupe_key")

    with op.batch_alter_table("goals", recreate=recreate_mode) as batch:
        batch.drop_index("ix_goals_is_active")
        batch.drop_constraint("ck_goal_priority_valid", type_="check")
        batch.drop_column("is_active")
        batch.drop_column("priority")

    with op.batch_alter_table("budgets", recreate=recreate_mode) as batch:
        batch.drop_index("uq_budget_ws_monthly_active")
        batch.drop_index("uq_budget_ws_cat_active")
        batch.drop_index("ix_budgets_is_active")
        batch.drop_constraint("ck_budget_crit_pct", type_="check")
        batch.drop_constraint("ck_budget_warn_pct", type_="check")
        batch.drop_column("is_active")
        batch.drop_column("critical_threshold_pct")
        batch.drop_column("warning_threshold_pct")
        batch.drop_column("name")
        batch.alter_column("category_id", existing_type=sa.String(length=36), nullable=False)
        batch.create_unique_constraint("uq_budget_ws_cat", ["workspace_id", "category_id"])
