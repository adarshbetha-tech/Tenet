"""FinSight v2.0 intelligence tables: simulations, receipts, splits, health snapshots, proactive insights, jobs, preferences.

Revision ID: 0012_finsight_v2_intelligence
Revises: 0011_onboarding_and_aa_consent
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012_finsight_v2_intelligence"
down_revision: Union[str, Sequence[str], None] = "0011_onboarding_and_aa_consent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saved_simulations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("result_snapshot", sa.JSON(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_saved_simulations_workspace_id", "saved_simulations", ["workspace_id"], unique=False)
    op.create_index("ix_saved_simulations_user_id", "saved_simulations", ["user_id"], unique=False)
    op.create_index("ix_saved_simulations_scenario_type", "saved_simulations", ["scenario_type"], unique=False)
    op.create_index("ix_saved_simulations_ws_created", "saved_simulations", ["workspace_id", "created_at"], unique=False)

    op.create_table(
        "receipts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=80), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("width_px", sa.Integer(), nullable=True),
        sa.Column("height_px", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("merchant_name", sa.String(length=200), nullable=True),
        sa.Column("receipt_number", sa.String(length=100), nullable=True),
        sa.Column("receipt_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("subtotal_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("discount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("payment_reference", sa.String(length=120), nullable=True),
        sa.Column("extraction_provider", sa.String(length=64), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column("ai_consent_granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_extracted_summary", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="uploaded"),
        sa.Column("error_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('uploaded', 'analyzed', 'matched', 'confirmed', 'failed', 'deleted')",
            name="ck_receipt_status_valid",
        ),
    )
    op.create_index("ix_receipts_workspace_id", "receipts", ["workspace_id"], unique=False)
    op.create_index("ix_receipts_user_id", "receipts", ["user_id"], unique=False)
    op.create_index("ix_receipts_account_id", "receipts", ["account_id"], unique=False)
    op.create_index("ix_receipts_transaction_id", "receipts", ["transaction_id"], unique=False)
    op.create_index("ix_receipts_file_sha256", "receipts", ["file_sha256"], unique=False)
    op.create_index("ix_receipts_status", "receipts", ["status"], unique=False)
    op.create_index("ix_receipts_ws_status", "receipts", ["workspace_id", "status"], unique=False)

    op.create_table(
        "receipt_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("receipt_id", sa.String(length=36), sa.ForeignKey("receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="1"),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("suggested_category_id", sa.String(length=36), sa.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confirmed_category_id", sa.String(length=36), sa.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("total_minor >= 0", name="ck_receipt_item_total_non_neg"),
    )
    op.create_index("ix_receipt_items_receipt_id", "receipt_items", ["receipt_id"], unique=False)
    op.create_index("ix_receipt_items_workspace_id", "receipt_items", ["workspace_id"], unique=False)
    op.create_index("ix_receipt_items_receipt_line", "receipt_items", ["receipt_id", "line_index"], unique=False)

    op.create_table(
        "transaction_category_allocations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("receipt_id", sa.String(length=36), sa.ForeignKey("receipts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("category_id", sa.String(length=36), sa.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_tx_alloc_pos_amount"),
    )
    op.create_index("ix_tx_alloc_workspace_id", "transaction_category_allocations", ["workspace_id"], unique=False)
    op.create_index("ix_tx_alloc_transaction_id", "transaction_category_allocations", ["transaction_id"], unique=False)
    op.create_index("ix_tx_alloc_receipt_id", "transaction_category_allocations", ["receipt_id"], unique=False)
    op.create_index("ix_tx_alloc_category_id", "transaction_category_allocations", ["category_id"], unique=False)
    op.create_index("ix_tx_alloc_ws_tx", "transaction_category_allocations", ["workspace_id", "transaction_id"], unique=False)

    op.create_table(
        "financial_health_snapshots",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("workspace_type", sa.String(length=24), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="computed"),
        sa.Column("data_coverage_pct", sa.Float(), nullable=False, server_default="0"),
        sa.Column("calculation_version", sa.String(length=32), nullable=False, server_default="v2.0"),
        sa.Column("period_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("positive_factors", sa.JSON(), nullable=False),
        sa.Column("improvement_opportunities", sa.JSON(), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('computed', 'insufficient_data')", name="ck_health_snap_status"),
    )
    op.create_index("ix_health_snap_workspace_id", "financial_health_snapshots", ["workspace_id"], unique=False)
    op.create_index("ix_health_snap_ws_computed", "financial_health_snapshots", ["workspace_id", "computed_at"], unique=False)

    op.create_table(
        "proactive_insights",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insight_type", sa.String(length=64), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("why_it_matters", sa.Text(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.85"),
        sa.Column("limitations", sa.String(length=255), nullable=True),
        sa.Column("period_label", sa.String(length=64), nullable=True),
        sa.Column("dedupe_key", sa.String(length=180), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name="ck_proactive_priority"),
        sa.CheckConstraint("status IN ('active', 'dismissed', 'resolved', 'expired')", name="ck_proactive_status"),
    )
    op.create_index("ix_proactive_workspace_id", "proactive_insights", ["workspace_id"], unique=False)
    op.create_index("ix_proactive_insight_type", "proactive_insights", ["insight_type"], unique=False)
    op.create_index("ix_proactive_status", "proactive_insights", ["status"], unique=False)
    op.create_index("ix_proactive_ws_status", "proactive_insights", ["workspace_id", "status"], unique=False)
    op.create_index("ix_proactive_ws_dedupe", "proactive_insights", ["workspace_id", "dedupe_key"], unique=False)

    op.create_table(
        "background_job_states",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("job_name", sa.String(length=100), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="idle"),
        sa.Column("lock_owner", sa.String(length=120), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_duration_ms", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_name", name="uq_bg_job_name"),
        sa.CheckConstraint("status IN ('idle', 'running', 'completed', 'failed')", name="ck_bg_job_status"),
    )
    op.create_index("ix_bg_job_name", "background_job_states", ["job_name"], unique=True)
    op.create_index("ix_bg_job_workspace_id", "background_job_states", ["workspace_id"], unique=False)

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("proactive_daily_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("proactive_weekly_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("bill_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("parent_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("business_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("timezone_name", sa.String(length=64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("quiet_hours_start", sa.Integer(), nullable=True),
        sa.Column("quiet_hours_end", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "workspace_id", name="uq_notif_pref_user_ws"),
    )
    op.create_index("ix_notif_pref_user_id", "notification_preferences", ["user_id"], unique=False)
    op.create_index("ix_notif_pref_workspace_id", "notification_preferences", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_table("notification_preferences")
    op.drop_table("background_job_states")
    op.drop_table("proactive_insights")
    op.drop_table("financial_health_snapshots")
    op.drop_table("transaction_category_allocations")
    op.drop_table("receipt_items")
    op.drop_table("receipts")
    op.drop_table("saved_simulations")
