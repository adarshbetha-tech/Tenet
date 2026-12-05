"""Real-world accounts, per-account ownership, onboarding tracking, and family contributions.

Revision ID: 0011_real_world_accounts_family
Revises: 0010_t6_ai_assistant_and_learning
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011_real_world_accounts_family"
down_revision: Union[str, Sequence[str], None] = "0010_t6_ai_assistant_and_learning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", recreate="auto") as batch_op:
        batch_op.add_column(sa.Column("onboarding_completed_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("accounts", recreate="auto") as batch_op:
        batch_op.add_column(
            sa.Column("ownership_type", sa.String(length=30), nullable=False, server_default="personal")
        )
        batch_op.add_column(
            sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("integration_provider", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("external_account_ref", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint(
            "ck_account_ownership_type",
            "ownership_type IN ('personal', 'family', 'joint')",
        )

    op.create_index("ix_accounts_ownership_type", "accounts", ["ownership_type"], unique=False)
    op.create_index("ix_accounts_is_demo", "accounts", ["is_demo"], unique=False)

    op.create_table(
        "family_shared_expenses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("family_id", sa.String(length=36), sa.ForeignKey("families.id", ondelete="SET NULL"), nullable=True),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("paid_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("paid_by_name", sa.String(length=150), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category_name", sa.String(length=100), nullable=False, server_default="Household"),
        sa.Column("total_amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("split_mode", sa.String(length=20), nullable=False, server_default="equal"),
        sa.Column("expense_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("total_amount_minor > 0", name="ck_fam_shared_exp_positive"),
        sa.CheckConstraint("split_mode IN ('equal', 'custom', 'percentage')", name="ck_fam_shared_split_mode"),
        sa.CheckConstraint("status IN ('active', 'settled')", name="ck_fam_shared_status"),
    )
    op.create_index("ix_family_shared_expenses_workspace_id", "family_shared_expenses", ["workspace_id"], unique=False)
    op.create_index("ix_family_shared_expenses_account_id", "family_shared_expenses", ["account_id"], unique=False)

    op.create_table(
        "family_contributions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "shared_expense_id",
            sa.String(length=36),
            sa.ForeignKey("family_shared_expenses.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("member_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("member_name", sa.String(length=150), nullable=False),
        sa.Column("member_role", sa.String(length=40), nullable=False, server_default="member"),
        sa.Column("target_share_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("contributed_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("contributed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("target_share_minor >= 0", name="ck_fam_contrib_target_non_neg"),
        sa.CheckConstraint("contributed_minor >= 0", name="ck_fam_contrib_paid_non_neg"),
        sa.CheckConstraint("status IN ('pending', 'partial', 'settled')", name="ck_fam_contrib_status"),
    )
    op.create_index("ix_family_contributions_workspace_id", "family_contributions", ["workspace_id"], unique=False)
    op.create_index("ix_family_contributions_shared_expense_id", "family_contributions", ["shared_expense_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_family_contributions_shared_expense_id", table_name="family_contributions")
    op.drop_index("ix_family_contributions_workspace_id", table_name="family_contributions")
    op.drop_table("family_contributions")

    op.drop_index("ix_family_shared_expenses_account_id", table_name="family_shared_expenses")
    op.drop_index("ix_family_shared_expenses_workspace_id", table_name="family_shared_expenses")
    op.drop_table("family_shared_expenses")

    op.drop_index("ix_accounts_is_demo", table_name="accounts")
    op.drop_index("ix_accounts_ownership_type", table_name="accounts")
    with op.batch_alter_table("accounts", recreate="auto") as batch_op:
        batch_op.drop_constraint("ck_account_ownership_type", type_="check")
        batch_op.drop_column("last_synced_at")
        batch_op.drop_column("external_account_ref")
        batch_op.drop_column("integration_provider")
        batch_op.drop_column("is_demo")
        batch_op.drop_column("ownership_type")

    with op.batch_alter_table("users", recreate="auto") as batch_op:
        batch_op.drop_column("onboarding_completed_at")
