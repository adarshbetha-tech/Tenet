"""T5 schema: business sales line items, invoice payments, GST split, inventory & party ERP fields.

Revision ID: 0009_t5_business_erp
Revises: 0008_t4_parent_minor_realtime
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_t5_business_erp"
down_revision: Union[str, Sequence[str], None] = "0008_t4_parent_minor_realtime"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    with op.batch_alter_table("business_parties", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            )
        )

    with op.batch_alter_table("inventory_items", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("description", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("gst_rate_bps", sa.Integer(), nullable=False, server_default="1800"))
        batch.create_check_constraint("ck_inv_qty_non_negative", "quantity_on_hand >= 0")
        batch.create_check_constraint("ck_inv_reorder_non_negative", "reorder_level >= 0")

    with op.batch_alter_table("inventory_movements", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_inv_movement_type", type_="check")
        batch.add_column(sa.Column("notes", sa.String(length=255), nullable=True))
        batch.create_check_constraint(
            "ck_inv_movement_type",
            "movement_type IN ('stock_in', 'sale_out', 'adjustment', 'return_in')",
        )

    with op.batch_alter_table("business_sales", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("invoice_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("sale_number", sa.String(length=50), nullable=True))
        batch.add_column(sa.Column("discount_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("paid_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("payment_status", sa.String(length=20), nullable=False, server_default="paid"))
        batch.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="completed"))
        batch.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch.add_column(sa.Column("notes", sa.String(length=255), nullable=True))
        batch.create_foreign_key(
            "fk_business_sales_invoice_id",
            "business_invoices",
            ["invoice_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_business_sales_invoice_id", ["invoice_id"], unique=False)
        batch.create_index("ix_business_sales_idempotency_key", ["idempotency_key"], unique=False)
        batch.create_check_constraint("ck_sale_discount_non_negative", "discount_amount_minor >= 0")
        batch.create_check_constraint("ck_sale_paid_non_negative", "paid_amount_minor >= 0")

    op.create_table(
        "business_sale_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sale_id", sa.String(length=36), sa.ForeignKey("business_sales.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "inventory_item_id",
            sa.String(length=36),
            sa.ForeignKey("inventory_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("unit_cost_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("discount_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_minor", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("line_total_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sale_item_qty_positive"),
        sa.CheckConstraint("unit_price_minor >= 0", name="ck_sale_item_price_non_negative"),
        sa.CheckConstraint("line_total_minor >= 0", name="ck_sale_item_total_non_negative"),
    )
    op.create_index("ix_business_sale_items_workspace_id", "business_sale_items", ["workspace_id"], unique=False)
    op.create_index("ix_business_sale_items_sale_id", "business_sale_items", ["sale_id"], unique=False)
    op.create_index(
        "ix_business_sale_items_inventory_item_id",
        "business_sale_items",
        ["inventory_item_id"],
        unique=False,
    )

    with op.batch_alter_table("business_invoices", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("discount_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("paid_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("cgst_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("sgst_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("igst_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("supply_type", sa.String(length=20), nullable=False, server_default="intra_state"))
        batch.add_column(sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("sale_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch.create_foreign_key(
            "fk_business_invoices_sale_id",
            "business_sales",
            ["sale_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_business_invoices_sale_id", ["sale_id"], unique=False)
        batch.create_index("ix_business_invoices_idempotency_key", ["idempotency_key"], unique=False)
        batch.create_check_constraint("ck_inv_discount_non_negative", "discount_amount_minor >= 0")
        batch.create_check_constraint("ck_inv_paid_non_negative", "paid_amount_minor >= 0")

    with op.batch_alter_table("business_invoice_items", recreate=recreate_mode) as batch:
        batch.add_column(sa.Column("discount_minor", sa.BigInteger(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("gst_rate_bps", sa.Integer(), nullable=False, server_default="1800"))
        batch.add_column(sa.Column("tax_amount_minor", sa.BigInteger(), nullable=False, server_default="0"))

    op.create_table(
        "business_invoice_payments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "invoice_id",
            sa.String(length=36),
            sa.ForeignKey("business_invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("account_id", sa.String(length=36), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("transaction_id", sa.String(length=36), sa.ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("party_id", sa.String(length=36), sa.ForeignKey("business_parties.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("payment_mode", sa.String(length=30), nullable=False, server_default="upi"),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_inv_payment_positive"),
    )
    op.create_index(
        "ix_business_invoice_payments_workspace_id",
        "business_invoice_payments",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_business_invoice_payments_invoice_id",
        "business_invoice_payments",
        ["invoice_id"],
        unique=False,
    )
    op.create_index(
        "ix_business_invoice_payments_party_id",
        "business_invoice_payments",
        ["party_id"],
        unique=False,
    )
    op.create_index(
        "ix_business_invoice_payments_idempotency_key",
        "business_invoice_payments",
        ["idempotency_key"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    recreate_mode = "always" if bind.dialect.name == "sqlite" else "auto"

    op.drop_index("ix_business_invoice_payments_idempotency_key", table_name="business_invoice_payments")
    op.drop_index("ix_business_invoice_payments_party_id", table_name="business_invoice_payments")
    op.drop_index("ix_business_invoice_payments_invoice_id", table_name="business_invoice_payments")
    op.drop_index("ix_business_invoice_payments_workspace_id", table_name="business_invoice_payments")
    op.drop_table("business_invoice_payments")

    with op.batch_alter_table("business_invoice_items", recreate=recreate_mode) as batch:
        batch.drop_column("tax_amount_minor")
        batch.drop_column("gst_rate_bps")
        batch.drop_column("discount_minor")

    with op.batch_alter_table("business_invoices", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_inv_paid_non_negative", type_="check")
        batch.drop_constraint("ck_inv_discount_non_negative", type_="check")
        batch.drop_index("ix_business_invoices_idempotency_key")
        batch.drop_index("ix_business_invoices_sale_id")
        batch.drop_constraint("fk_business_invoices_sale_id", type_="foreignkey")
        batch.drop_column("idempotency_key")
        batch.drop_column("sale_id")
        batch.drop_column("issued_at")
        batch.drop_column("supply_type")
        batch.drop_column("igst_minor")
        batch.drop_column("sgst_minor")
        batch.drop_column("cgst_minor")
        batch.drop_column("paid_amount_minor")
        batch.drop_column("discount_amount_minor")

    op.drop_index("ix_business_sale_items_inventory_item_id", table_name="business_sale_items")
    op.drop_index("ix_business_sale_items_sale_id", table_name="business_sale_items")
    op.drop_index("ix_business_sale_items_workspace_id", table_name="business_sale_items")
    op.drop_table("business_sale_items")

    with op.batch_alter_table("business_sales", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_sale_paid_non_negative", type_="check")
        batch.drop_constraint("ck_sale_discount_non_negative", type_="check")
        batch.drop_index("ix_business_sales_idempotency_key")
        batch.drop_index("ix_business_sales_invoice_id")
        batch.drop_constraint("fk_business_sales_invoice_id", type_="foreignkey")
        batch.drop_column("notes")
        batch.drop_column("idempotency_key")
        batch.drop_column("status")
        batch.drop_column("payment_status")
        batch.drop_column("paid_amount_minor")
        batch.drop_column("discount_amount_minor")
        batch.drop_column("sale_number")
        batch.drop_column("invoice_id")

    with op.batch_alter_table("inventory_movements", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_inv_movement_type", type_="check")
        batch.drop_column("notes")
        batch.create_check_constraint(
            "ck_inv_movement_type",
            "movement_type IN ('stock_in', 'sale_out', 'adjustment')",
        )

    with op.batch_alter_table("inventory_items", recreate=recreate_mode) as batch:
        batch.drop_constraint("ck_inv_reorder_non_negative", type_="check")
        batch.drop_constraint("ck_inv_qty_non_negative", type_="check")
        batch.drop_column("gst_rate_bps")
        batch.drop_column("description")

    with op.batch_alter_table("business_parties", recreate=recreate_mode) as batch:
        batch.drop_column("updated_at")
        batch.drop_column("archived_at")
        batch.drop_column("is_active")
