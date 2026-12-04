"""T4 schema: parental spending policies, payment approval holds, allowance ledger, and automatic anomalies.

Revision ID: 0008_t4_parent_minor_realtime
Revises: 0007_t3_budgets_goals
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_t4_parent_minor_realtime"
down_revision: Union[str, Sequence[str], None] = "0007_t3_budgets_goals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("parent_minor_links", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("weekly_limit_minor", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("per_tx_limit_minor", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("category_limits_minor", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        batch.add_column(sa.Column("restricted_categories", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("approval_expiry_hours", sa.Integer(), nullable=False, server_default="24"))
        batch.add_column(sa.Column("notification_preferences", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        batch.add_column(sa.Column("monitoring_permissions", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
        batch.add_column(sa.Column("next_allowance_due_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_allowance_paid_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("anomaly_score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("anomaly_severity", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("anomaly_explanation", sa.Text(), nullable=True))
        batch.add_column(sa.Column("anomaly_evidence", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("anomaly_detected_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("anomaly_review_status", sa.String(length=30), nullable=True))
        batch.create_index("ix_transactions_anomaly_review_status", ["anomaly_review_status"], unique=False)

    with op.batch_alter_table("approval_requests", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_approval_status_valid", type_="check")
        batch.add_column(sa.Column("account_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("category_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("vpa", sa.String(length=150), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key(
            "fk_approval_account_id", "accounts", ["account_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_approval_category_id", "categories", ["category_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_check_constraint(
            "ck_approval_status_valid",
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
        )
        batch.create_index("ix_approval_requests_account_id", ["account_id"], unique=False)
        batch.create_index("ix_approval_requests_expires_at", ["expires_at"], unique=False)
        batch.create_index("ix_approval_requests_idempotency_key", ["idempotency_key"], unique=False)

    op.create_table(
        "allowance_allocations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("link_id", sa.String(length=36), sa.ForeignKey("parent_minor_links.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("minor_workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("minor_account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("debit_tx_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("credit_tx_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("frequency", sa.String(length=20), nullable=False, server_default="monthly"),
        sa.Column("allocation_type", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("period_key", sa.String(length=40), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_allowance_alloc_positive"),
        sa.CheckConstraint("allocation_type IN ('manual', 'recurring')", name="ck_allowance_alloc_type"),
    )
    op.create_index("ix_allowance_allocations_link_id", "allowance_allocations", ["link_id"], unique=False)
    op.create_index("ix_allowance_allocations_parent_ws", "allowance_allocations", ["parent_workspace_id"], unique=False)
    op.create_index("ix_allowance_allocations_minor_ws", "allowance_allocations", ["minor_workspace_id"], unique=False)
    op.create_index(
        "uq_allowance_link_period",
        "allowance_allocations",
        ["link_id", "period_key"],
        unique=True,
        sqlite_where=sa.text("period_key IS NOT NULL"),
        postgresql_where=sa.text("period_key IS NOT NULL"),
    )
    op.create_index(
        "uq_allowance_ws_idemp",
        "allowance_allocations",
        ["parent_workspace_id", "idempotency_key"],
        unique=True,
        sqlite_where=sa.text("idempotency_key IS NOT NULL"),
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    op.drop_index("uq_allowance_ws_idemp", table_name="allowance_allocations")
    op.drop_index("uq_allowance_link_period", table_name="allowance_allocations")
    op.drop_index("ix_allowance_allocations_minor_ws", table_name="allowance_allocations")
    op.drop_index("ix_allowance_allocations_parent_ws", table_name="allowance_allocations")
    op.drop_index("ix_allowance_allocations_link_id", table_name="allowance_allocations")
    op.drop_table("allowance_allocations")

    with op.batch_alter_table("approval_requests", recreate=recreate_mode) as batch:
        batch.drop_index("ix_approval_requests_idempotency_key")
        batch.drop_index("ix_approval_requests_expires_at")
        batch.drop_index("ix_approval_requests_account_id")
        batch.drop_constraint("ck_approval_status_valid", type_="check")
        batch.drop_constraint("fk_approval_category_id", type_="foreignkey")
        batch.drop_constraint("fk_approval_account_id", type_="foreignkey")
        batch.drop_column("expires_at")
        batch.drop_column("idempotency_key")
        batch.drop_column("vpa")
        batch.drop_column("category_id")
        batch.drop_column("account_id")
        batch.create_check_constraint(
            "ck_approval_status_valid",
            "status IN ('pending', 'approved', 'rejected', 'expired')",
        )

    with op.batch_alter_table("transactions", recreate=recreate_mode) as batch:
        batch.drop_index("ix_transactions_anomaly_review_status")
        batch.drop_column("anomaly_review_status")
        batch.drop_column("anomaly_detected_at")
        batch.drop_column("anomaly_evidence")
        batch.drop_column("anomaly_explanation")
        batch.drop_column("anomaly_severity")
        batch.drop_column("anomaly_score")

    with op.batch_alter_table("parent_minor_links", recreate=recreate_mode) as batch:
        batch.drop_column("revoked_at")
        batch.drop_column("last_allowance_paid_at")
        batch.drop_column("next_allowance_due_at")
        batch.drop_column("monitoring_permissions")
        batch.drop_column("notification_preferences")
        batch.drop_column("approval_expiry_hours")
        batch.drop_column("restricted_categories")
        batch.drop_column("category_limits_minor")
        batch.drop_column("per_tx_limit_minor")
        batch.drop_column("weekly_limit_minor")
