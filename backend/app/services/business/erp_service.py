from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import apply_bps, paise_to_rupees
from app.models.entities import (
    Account,
    AuditLog,
    BusinessInvoice,
    BusinessInvoiceItem,
    BusinessInvoicePayment,
    BusinessParty,
    BusinessSale,
    BusinessSaleItem,
    InventoryItem,
    InventoryMovement,
    LedgerEntry,
    Transaction,
)
from app.services.ledger_service import (
    LedgerServiceError,
    _apply_atomic_balance_delta,
    _fetch_account_locked,
    _is_sqlite,
    _run_atomic,
    canonical_request_hash,
)

VALID_PARTY_TYPES = {"customer", "supplier"}
VALID_INVOICE_TYPES = {"receivable", "payable"}
VALID_SUPPLY_TYPES = {"intra_state", "inter_state"}
VALID_PAYMENT_MODES = {"upi", "bank_transfer", "cash", "card", "cheque", "credit"}
VALID_MOVEMENT_TYPES = {"stock_in", "sale_out", "adjustment", "return_in"}
VALID_INVOICE_STATUSES = {
    "draft",
    "issued",
    "pending",
    "partially_paid",
    "paid",
    "overdue",
    "cancelled",
}


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_iso_dt(raw: Optional[str], *, default: Optional[datetime] = None) -> Optional[datetime]:
    if not raw:
        return default
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise LedgerServiceError(422, "INVALID_DATE", f"Invalid ISO date format: {raw}") from exc
    return _as_utc(dt)


def _stock_status(item: InventoryItem) -> str:
    if item.quantity_on_hand <= 0:
        return "out_of_stock"
    if item.quantity_on_hand <= item.reorder_level:
        return "low_stock"
    return "healthy"


def _effective_invoice_status(inv: BusinessInvoice, now: Optional[datetime] = None) -> tuple[str, bool]:
    now_dt = now or datetime.now(timezone.utc)
    remaining = max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
    if inv.status in {"draft", "cancelled", "paid"}:
        return inv.status, False
    due = _as_utc(inv.due_date)
    is_overdue = bool(remaining > 0 and due is not None and due < now_dt)
    if is_overdue and inv.status in {"issued", "pending", "partially_paid", "overdue"}:
        return "overdue", True
    if int(inv.paid_amount_minor) > 0 and remaining > 0:
        return "partially_paid", False
    return inv.status, False


def serialize_party(party: BusinessParty) -> dict[str, Any]:
    net_minor = int(party.net_balance_minor or 0)
    return {
        "id": party.id,
        "workspace_id": party.workspace_id,
        "name": party.name,
        "party_type": party.party_type,
        "phone": party.phone,
        "email": party.email,
        "gstin": party.gstin,
        "address": party.address,
        "net_balance_minor": net_minor,
        "net_balance": paise_to_rupees(net_minor),
        "receivable_minor": max(0, net_minor) if party.party_type == "customer" else max(0, net_minor),
        "payable_minor": abs(min(0, net_minor)),
        "is_active": bool(party.is_active),
        "archived_at": party.archived_at.isoformat() if party.archived_at else None,
        "created_at": party.created_at.isoformat() if party.created_at else None,
        "updated_at": party.updated_at.isoformat() if party.updated_at else None,
    }


def serialize_inventory_item(item: InventoryItem) -> dict[str, Any]:
    cost_val_minor = int(item.quantity_on_hand) * int(item.unit_cost_minor)
    retail_val_minor = int(item.quantity_on_hand) * int(item.selling_price_minor)
    return {
        "id": item.id,
        "workspace_id": item.workspace_id,
        "sku": item.sku,
        "name": item.name,
        "description": item.description,
        "unit": item.unit,
        "unit_cost_minor": int(item.unit_cost_minor),
        "unit_cost": paise_to_rupees(item.unit_cost_minor),
        "selling_price_minor": int(item.selling_price_minor),
        "selling_price": paise_to_rupees(item.selling_price_minor),
        "gst_rate_bps": int(item.gst_rate_bps),
        "gst_rate_pct": round(int(item.gst_rate_bps) / 100.0, 2),
        "quantity_on_hand": int(item.quantity_on_hand),
        "reorder_level": int(item.reorder_level),
        "stock_status": _stock_status(item),
        "cost_valuation_minor": cost_val_minor,
        "cost_valuation": paise_to_rupees(cost_val_minor),
        "retail_valuation_minor": retail_val_minor,
        "retail_valuation": paise_to_rupees(retail_val_minor),
        "is_active": bool(item.is_active),
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def serialize_movement(mv: InventoryMovement, item: Optional[InventoryItem] = None) -> dict[str, Any]:
    return {
        "id": mv.id,
        "workspace_id": mv.workspace_id,
        "item_id": mv.item_id,
        "item_name": item.name if item else None,
        "sku": item.sku if item else None,
        "movement_type": mv.movement_type,
        "quantity_delta": int(mv.quantity_delta),
        "unit_cost_minor": int(mv.unit_cost_minor),
        "unit_cost": paise_to_rupees(mv.unit_cost_minor),
        "reference_type": mv.reference_type,
        "reference_id": mv.reference_id,
        "notes": mv.notes,
        "created_at": mv.created_at.isoformat() if mv.created_at else None,
    }


def serialize_sale(
    sale: BusinessSale,
    *,
    items: Optional[list[BusinessSaleItem]] = None,
    party_name: Optional[str] = None,
) -> dict[str, Any]:
    sale_items = items if items is not None else []
    taxable_minor = max(0, int(sale.gross_amount_minor) - int(sale.discount_amount_minor))
    balance_due_minor = (
        0
        if sale.status == "reversed"
        else max(0, int(sale.net_amount_minor) - int(sale.paid_amount_minor))
    )
    gross_profit_minor = 0 if sale.status == "reversed" else (taxable_minor - int(sale.cogs_minor))
    return {
        "id": sale.id,
        "workspace_id": sale.workspace_id,
        "sale_number": sale.sale_number,
        "party_id": sale.party_id,
        "party_name": party_name,
        "account_id": sale.account_id,
        "transaction_id": sale.transaction_id,
        "invoice_id": sale.invoice_id,
        "gross_amount_minor": int(sale.gross_amount_minor),
        "gross_amount": paise_to_rupees(sale.gross_amount_minor),
        "discount_amount_minor": int(sale.discount_amount_minor),
        "discount_amount": paise_to_rupees(sale.discount_amount_minor),
        "taxable_amount_minor": taxable_minor,
        "tax_amount_minor": int(sale.tax_amount_minor),
        "tax_amount": paise_to_rupees(sale.tax_amount_minor),
        "net_amount_minor": int(sale.net_amount_minor),
        "net_amount": paise_to_rupees(sale.net_amount_minor),
        "paid_amount_minor": int(sale.paid_amount_minor),
        "paid_amount": paise_to_rupees(sale.paid_amount_minor),
        "balance_due_minor": balance_due_minor,
        "balance_due": paise_to_rupees(balance_due_minor),
        "cogs_minor": int(sale.cogs_minor),
        "cogs": paise_to_rupees(sale.cogs_minor),
        "gross_profit_minor": gross_profit_minor,
        "gross_profit": paise_to_rupees(gross_profit_minor),
        "payment_mode": sale.payment_mode,
        "payment_status": sale.payment_status,
        "status": sale.status,
        "notes": sale.notes,
        "sold_at": sale.sold_at.isoformat() if sale.sold_at else None,
        "created_at": sale.created_at.isoformat() if sale.created_at else None,
        "items": [
            {
                "id": it.id,
                "inventory_item_id": it.inventory_item_id,
                "item_name": it.item_name,
                "sku": it.sku,
                "quantity": int(it.quantity),
                "unit_price_minor": int(it.unit_price_minor),
                "unit_price": paise_to_rupees(it.unit_price_minor),
                "unit_cost_minor": int(it.unit_cost_minor),
                "discount_minor": int(it.discount_minor),
                "tax_minor": int(it.tax_minor),
                "line_total_minor": int(it.line_total_minor),
                "line_total": paise_to_rupees(it.line_total_minor),
            }
            for it in sale_items
        ],
    }


def serialize_invoice(
    inv: BusinessInvoice,
    *,
    party: Optional[BusinessParty] = None,
    items: Optional[list[BusinessInvoiceItem]] = None,
    payments: Optional[list[BusinessInvoicePayment]] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    now_dt = now or datetime.now(timezone.utc)
    eff_status, is_overdue = _effective_invoice_status(inv, now_dt)
    remaining_minor = (
        0
        if inv.status == "cancelled"
        else max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
    )
    taxable_minor = max(0, int(inv.subtotal_minor) - int(inv.discount_amount_minor))
    due_utc = _as_utc(inv.due_date)
    days_overdue = max(0, (now_dt.date() - due_utc.date()).days) if (is_overdue and due_utc) else 0
    return {
        "id": inv.id,
        "workspace_id": inv.workspace_id,
        "party_id": inv.party_id,
        "party_name": party.name if party else None,
        "party_type": party.party_type if party else None,
        "party_gstin": party.gstin if party else None,
        "party_address": party.address if party else None,
        "invoice_number": inv.invoice_number,
        "invoice_type": inv.invoice_type,
        "supply_type": inv.supply_type,
        "subtotal_minor": int(inv.subtotal_minor),
        "subtotal": paise_to_rupees(inv.subtotal_minor),
        "discount_amount_minor": int(inv.discount_amount_minor),
        "discount_amount": paise_to_rupees(inv.discount_amount_minor),
        "taxable_value_minor": taxable_minor,
        "taxable_value": paise_to_rupees(taxable_minor),
        "gst_rate_bps": int(inv.gst_rate_bps),
        "gst_rate_pct": round(int(inv.gst_rate_bps) / 100.0, 2),
        "tax_amount_minor": int(inv.tax_amount_minor),
        "tax_amount": paise_to_rupees(inv.tax_amount_minor),
        "cgst_minor": int(inv.cgst_minor),
        "cgst": paise_to_rupees(inv.cgst_minor),
        "sgst_minor": int(inv.sgst_minor),
        "sgst": paise_to_rupees(inv.sgst_minor),
        "igst_minor": int(inv.igst_minor),
        "igst": paise_to_rupees(inv.igst_minor),
        "total_amount_minor": int(inv.total_amount_minor),
        "total_amount": paise_to_rupees(inv.total_amount_minor),
        "paid_amount_minor": int(inv.paid_amount_minor),
        "paid_amount": paise_to_rupees(inv.paid_amount_minor),
        "balance_due_minor": remaining_minor,
        "balance_due": paise_to_rupees(remaining_minor),
        "sale_id": inv.sale_id,
        "paid_transaction_id": inv.paid_transaction_id,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "issued_at": inv.issued_at.isoformat() if inv.issued_at else None,
        "status": eff_status,
        "stored_status": inv.status,
        "is_overdue": is_overdue,
        "days_overdue": days_overdue,
        "notes": inv.notes,
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
        "items": [
            {
                "id": it.id,
                "inventory_item_id": it.inventory_item_id,
                "description": it.description,
                "quantity": int(it.quantity),
                "unit_price_minor": int(it.unit_price_minor),
                "unit_price": paise_to_rupees(it.unit_price_minor),
                "discount_minor": int(it.discount_minor),
                "gst_rate_bps": int(it.gst_rate_bps),
                "tax_amount_minor": int(it.tax_amount_minor),
                "line_total_minor": int(it.line_total_minor),
                "line_total": paise_to_rupees(it.line_total_minor),
            }
            for it in (items or [])
        ],
        "payments": [
            {
                "id": p.id,
                "account_id": p.account_id,
                "transaction_id": p.transaction_id,
                "amount_minor": int(p.amount_minor),
                "amount": paise_to_rupees(p.amount_minor),
                "payment_mode": p.payment_mode,
                "reference": p.reference,
                "notes": p.notes,
                "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            }
            for p in (payments or [])
        ],
    }


def _split_gst_components(tax_minor: int, supply_type: str) -> tuple[int, int, int]:
    if supply_type == "inter_state":
        return 0, 0, tax_minor
    cgst = tax_minor // 2
    sgst = tax_minor - cgst
    return cgst, sgst, 0


def _pro_rata_net_of_tax(gross_paid_minor: int, tax_minor: int, total_minor: int) -> int:
    if gross_paid_minor <= 0 or total_minor <= 0:
        return 0
    if tax_minor <= 0:
        return gross_paid_minor
    tax_portion = int(
        ((Decimal(gross_paid_minor) * Decimal(tax_minor)) / Decimal(total_minor)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    return max(0, gross_paid_minor - tax_portion)


async def _resolve_business_account(
    db: AsyncSession,
    *,
    workspace_id: str,
    account_id: Optional[str],
) -> Account:
    if account_id:
        return await _fetch_account_locked(db, account_id=account_id, workspace_id=workspace_id)
    stmt = (
        select(Account)
        .where(Account.workspace_id == workspace_id, Account.is_active == True)
        .order_by(Account.created_at.asc())
    )
    if not _is_sqlite(db):
        stmt = stmt.with_for_update()
    accounts = (await db.execute(stmt)).scalars().all()
    if not accounts:
        raise LedgerServiceError(
            status_code=422,
            code="NO_ACTIVE_ACCOUNT",
            message="No active business account found in this workspace to post ledger funds.",
        )
    return accounts[0]


async def _post_business_ledger_entry(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    account_id: str,
    amount_minor: int,
    direction: str,
    source: str,
    payee_merchant: str,
    description: str,
    txn_date: datetime,
    dedupe_seed: str,
    enforce_available: bool = True,
) -> tuple[Transaction, int]:
    if amount_minor <= 0:
        raise LedgerServiceError(422, "INVALID_AMOUNT", "Ledger amount must be positive.")

    acc = await _fetch_account_locked(db, account_id=account_id, workspace_id=workspace_id)
    delta = amount_minor if direction == "credit" else -amount_minor
    req_avail = amount_minor if (direction == "debit" and enforce_available and acc.account_type != "credit_card") else None
    _, new_posted = await _apply_atomic_balance_delta(
        db,
        account_id=account_id,
        workspace_id=workspace_id,
        delta_minor=delta,
        require_sufficient_available=req_avail,
    )

    tx_id = str(uuid.uuid4())
    dedupe_hash = hashlib.sha256(f"{dedupe_seed}:{tx_id}".encode("utf-8")).hexdigest()
    tx = Transaction(
        id=tx_id,
        workspace_id=workspace_id,
        user_id=user_id,
        account_id=account_id,
        amount_minor=amount_minor,
        direction=direction,
        txn_type=direction,
        currency=acc.currency or "INR",
        balance_after_minor=new_posted,
        date=txn_date,
        payee_merchant=payee_merchant[:255],
        description=description,
        source=source,
        confidence=1.0,
        needs_review=False,
        category_review_status="auto",
        status="succeeded",
        dedupe_hash=dedupe_hash,
    )
    db.add(tx)
    await db.flush()

    ledger = LedgerEntry(
        workspace_id=workspace_id,
        account_id=account_id,
        transaction_id=tx.id,
        entry_type="credit" if direction == "credit" else "debit",
        amount_minor=delta,
        balance_after_minor=new_posted,
        currency=acc.currency or "INR",
    )
    db.add(ledger)
    await db.flush()
    return tx, new_posted


# ==============================================================================
# MODULE 2: INVENTORY MANAGEMENT
# ==============================================================================


async def list_inventory_items(
    db: AsyncSession,
    workspace_id: str,
    *,
    search: Optional[str] = None,
    stock_filter: Optional[str] = None,
    include_inactive: bool = False,
) -> dict[str, Any]:
    stmt = select(InventoryItem).where(InventoryItem.workspace_id == workspace_id)
    if not include_inactive:
        stmt = stmt.where(InventoryItem.is_active == True)
    items = (await db.execute(stmt.order_by(InventoryItem.name.asc()))).scalars().all()

    serialized = [serialize_inventory_item(item) for item in items]
    if search:
        q = search.strip().lower()
        serialized = [
            it
            for it in serialized
            if q in it["name"].lower()
            or q in it["sku"].lower()
            or q in (it.get("description") or "").lower()
        ]
    if stock_filter in {"healthy", "low_stock", "out_of_stock"}:
        serialized = [it for it in serialized if it["stock_status"] == stock_filter]

    active_items = [it for it in items if it.is_active]
    total_cost_minor = sum(int(i.quantity_on_hand) * int(i.unit_cost_minor) for i in active_items)
    total_retail_minor = sum(int(i.quantity_on_hand) * int(i.selling_price_minor) for i in active_items)
    low_stock_count = sum(1 for i in active_items if 0 < i.quantity_on_hand <= i.reorder_level)
    out_of_stock_count = sum(1 for i in active_items if i.quantity_on_hand <= 0)

    return {
        "items": serialized,
        "summary": {
            "total_skus": len(active_items),
            "total_units": sum(int(i.quantity_on_hand) for i in active_items),
            "cost_valuation_minor": total_cost_minor,
            "cost_valuation": paise_to_rupees(total_cost_minor),
            "retail_valuation_minor": total_retail_minor,
            "retail_valuation": paise_to_rupees(total_retail_minor),
            "potential_margin_minor": max(0, total_retail_minor - total_cost_minor),
            "low_stock_count": low_stock_count,
            "out_of_stock_count": out_of_stock_count,
        },
    }


async def create_inventory_item(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    sku: str,
    name: str,
    description: Optional[str],
    unit: str,
    unit_cost_minor: int,
    selling_price_minor: int,
    gst_rate_bps: int,
    quantity_on_hand: int,
    reorder_level: int,
) -> dict[str, Any]:
    clean_sku = sku.strip().upper()
    clean_name = name.strip()
    if not clean_sku or not clean_name:
        raise LedgerServiceError(422, "INVALID_SKU", "SKU and product name are required.")
    if unit_cost_minor < 0 or selling_price_minor < 0 or quantity_on_hand < 0 or reorder_level < 0 or gst_rate_bps < 0:
        raise LedgerServiceError(422, "NEGATIVE_VALUE", "Prices, stock quantities, and GST rates cannot be negative.")

    async def _op():
        existing = (
            await db.execute(
                select(InventoryItem).where(
                    InventoryItem.workspace_id == workspace_id,
                    InventoryItem.sku == clean_sku,
                )
            )
        ).scalars().first()
        if existing:
            raise LedgerServiceError(409, "DUPLICATE_SKU", f"SKU '{clean_sku}' already exists in this workspace.")

        item = InventoryItem(
            workspace_id=workspace_id,
            sku=clean_sku,
            name=clean_name,
            description=description.strip() if description else None,
            unit=(unit or "pcs").strip()[:20],
            unit_cost_minor=unit_cost_minor,
            selling_price_minor=selling_price_minor,
            gst_rate_bps=gst_rate_bps,
            quantity_on_hand=quantity_on_hand,
            reorder_level=reorder_level,
            is_active=True,
        )
        db.add(item)
        await db.flush()

        if quantity_on_hand > 0:
            db.add(
                InventoryMovement(
                    workspace_id=workspace_id,
                    item_id=item.id,
                    movement_type="stock_in",
                    quantity_delta=quantity_on_hand,
                    unit_cost_minor=unit_cost_minor,
                    reference_type="opening_stock",
                    reference_id=item.id,
                    notes="Initial inventory creation",
                )
            )
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="inventory.create",
                entity_type="inventory_item",
                entity_id=item.id,
                new_values={"sku": clean_sku, "quantity_on_hand": quantity_on_hand},
            )
        )
        return 201, {"item": serialize_inventory_item(item)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def update_inventory_item(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    item_id: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    unit: Optional[str] = None,
    unit_cost_minor: Optional[int] = None,
    selling_price_minor: Optional[int] = None,
    gst_rate_bps: Optional[int] = None,
    reorder_level: Optional[int] = None,
    is_active: Optional[bool] = None,
) -> dict[str, Any]:
    async def _op():
        stmt = select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.workspace_id == workspace_id)
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        item = (await db.execute(stmt)).scalars().first()
        if not item:
            raise LedgerServiceError(404, "ITEM_NOT_FOUND", "Inventory item not found.")

        if name is not None:
            if not name.strip():
                raise LedgerServiceError(422, "INVALID_NAME", "Product name cannot be empty.")
            item.name = name.strip()
        if description is not None:
            item.description = description.strip() or None
        if unit is not None:
            item.unit = unit.strip()[:20] or item.unit
        if unit_cost_minor is not None:
            if unit_cost_minor < 0:
                raise LedgerServiceError(422, "NEGATIVE_VALUE", "Unit cost cannot be negative.")
            item.unit_cost_minor = unit_cost_minor
        if selling_price_minor is not None:
            if selling_price_minor < 0:
                raise LedgerServiceError(422, "NEGATIVE_VALUE", "Selling price cannot be negative.")
            item.selling_price_minor = selling_price_minor
        if gst_rate_bps is not None:
            if gst_rate_bps < 0:
                raise LedgerServiceError(422, "NEGATIVE_VALUE", "GST rate cannot be negative.")
            item.gst_rate_bps = gst_rate_bps
        if reorder_level is not None:
            if reorder_level < 0:
                raise LedgerServiceError(422, "NEGATIVE_VALUE", "Reorder level cannot be negative.")
            item.reorder_level = reorder_level
        if is_active is not None:
            item.is_active = bool(is_active)

        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="inventory.update",
                entity_type="inventory_item",
                entity_id=item.id,
                new_values={"sku": item.sku},
            )
        )
        await db.flush()
        return 200, {"item": serialize_inventory_item(item)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def adjust_inventory_stock(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    item_id: str,
    quantity_delta: int,
    movement_type: str = "adjustment",
    unit_cost_minor: Optional[int] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    if quantity_delta == 0:
        raise LedgerServiceError(422, "INVALID_QUANTITY", "Quantity delta must be non-zero.")
    if movement_type not in VALID_MOVEMENT_TYPES:
        raise LedgerServiceError(422, "INVALID_MOVEMENT_TYPE", f"Unsupported movement_type: {movement_type}")
    if movement_type == "stock_in" and quantity_delta < 0:
        raise LedgerServiceError(422, "INVALID_QUANTITY", "stock_in requires a positive quantity_delta.")

    async def _op():
        stmt = select(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.workspace_id == workspace_id)
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        item = (await db.execute(stmt)).scalars().first()
        if not item:
            raise LedgerServiceError(404, "ITEM_NOT_FOUND", "Inventory item not found.")

        update_stmt = update(InventoryItem).where(
            InventoryItem.id == item_id,
            InventoryItem.workspace_id == workspace_id,
        )
        if quantity_delta < 0:
            update_stmt = update_stmt.where(InventoryItem.quantity_on_hand >= abs(quantity_delta))
        update_stmt = update_stmt.values(
            quantity_on_hand=InventoryItem.quantity_on_hand + quantity_delta,
            updated_at=datetime.now(timezone.utc),
        )
        res = await db.execute(update_stmt)
        if res.rowcount != 1:
            raise LedgerServiceError(
                409,
                "INSUFFICIENT_STOCK",
                f"Insufficient stock for {item.sku}: available {item.quantity_on_hand}, requested {abs(quantity_delta)}.",
            )

        effective_cost = item.unit_cost_minor if unit_cost_minor is None else unit_cost_minor
        if effective_cost < 0:
            raise LedgerServiceError(422, "NEGATIVE_VALUE", "Unit cost cannot be negative.")
        if movement_type == "stock_in" and unit_cost_minor is not None and unit_cost_minor >= 0:
            item.unit_cost_minor = unit_cost_minor

        mv = InventoryMovement(
            workspace_id=workspace_id,
            item_id=item.id,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            unit_cost_minor=effective_cost,
            reference_type="manual_adjustment",
            reference_id=item.id,
            notes=notes.strip() if notes else None,
        )
        db.add(mv)
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="inventory.stock_adjust",
                entity_type="inventory_item",
                entity_id=item.id,
                new_values={"delta": quantity_delta, "movement_type": movement_type},
            )
        )
        await db.flush()
        await db.refresh(item)
        return 200, {"item": serialize_inventory_item(item), "movement": serialize_movement(mv, item)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def list_inventory_movements(
    db: AsyncSession,
    workspace_id: str,
    *,
    item_id: Optional[str] = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    stmt = select(InventoryMovement).where(InventoryMovement.workspace_id == workspace_id)
    if item_id:
        stmt = stmt.where(InventoryMovement.item_id == item_id)
    movements = (
        await db.execute(stmt.order_by(InventoryMovement.created_at.desc()).limit(min(limit, 500)))
    ).scalars().all()
    item_ids = {m.item_id for m in movements}
    items_map: dict[str, InventoryItem] = {}
    if item_ids:
        rows = (await db.execute(select(InventoryItem).where(InventoryItem.id.in_(list(item_ids))))).scalars().all()
        items_map = {r.id: r for r in rows}
    return [serialize_movement(m, items_map.get(m.item_id)) for m in movements]


# ==============================================================================
# MODULE 1: BUSINESS SALES MANAGEMENT
# ==============================================================================


async def record_business_sale(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    items: list[dict[str, Any]],
    party_id: Optional[str] = None,
    account_id: Optional[str] = None,
    payment_mode: str = "upi",
    payment_status: str = "paid",
    paid_amount_minor: Optional[int] = None,
    discount_amount_minor: int = 0,
    create_invoice: bool = False,
    supply_type: str = "intra_state",
    sold_at: Optional[datetime] = None,
    notes: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    if not items:
        raise LedgerServiceError(422, "EMPTY_SALE", "A business sale must include at least one item line.")
    if discount_amount_minor < 0:
        raise LedgerServiceError(422, "INVALID_DISCOUNT", "Discount amount cannot be negative.")
    mode_clean = (payment_mode or "upi").strip().lower()
    if mode_clean not in VALID_PAYMENT_MODES:
        raise LedgerServiceError(422, "INVALID_PAYMENT_MODE", f"Unsupported payment mode: {mode_clean}")
    status_clean = (payment_status or "paid").strip().lower()
    if status_clean not in {"paid", "partial", "unpaid"}:
        raise LedgerServiceError(422, "INVALID_PAYMENT_STATUS", "payment_status must be paid, partial, or unpaid.")
    if supply_type not in VALID_SUPPLY_TYPES:
        raise LedgerServiceError(422, "INVALID_SUPPLY_TYPE", "supply_type must be intra_state or inter_state.")

    sale_ts = _as_utc(sold_at) or datetime.now(timezone.utc)
    req_hash = canonical_request_hash(
        {
            "workspace_id": workspace_id,
            "party_id": party_id,
            "account_id": account_id,
            "payment_mode": mode_clean,
            "payment_status": status_clean,
            "paid_amount_minor": paid_amount_minor,
            "discount_amount_minor": discount_amount_minor,
            "create_invoice": create_invoice,
            "items": items,
        }
    )

    async def _op():
        party: Optional[BusinessParty] = None
        if party_id:
            party = (
                await db.execute(
                    select(BusinessParty).where(
                        BusinessParty.id == party_id,
                        BusinessParty.workspace_id == workspace_id,
                        BusinessParty.is_active == True,
                    )
                )
            ).scalars().first()
            if not party:
                raise LedgerServiceError(404, "PARTY_NOT_FOUND", "Active customer/supplier party not found.")

        inv_ids = sorted({str(it["inventory_item_id"]) for it in items if it.get("inventory_item_id")})
        inv_map: dict[str, InventoryItem] = {}
        if inv_ids:
            stmt = select(InventoryItem).where(
                InventoryItem.workspace_id == workspace_id,
                InventoryItem.id.in_(inv_ids),
            ).order_by(InventoryItem.id.asc())
            if not _is_sqlite(db):
                stmt = stmt.with_for_update()
            rows = (await db.execute(stmt)).scalars().all()
            inv_map = {r.id: r for r in rows}
            for iid in inv_ids:
                if iid not in inv_map or not inv_map[iid].is_active:
                    raise LedgerServiceError(404, "ITEM_NOT_FOUND", f"Active inventory item '{iid}' not found.")

        # Aggregate stock deductions per SKU so multi-line references to same SKU check atomically
        qty_by_item: dict[str, int] = {}
        computed_lines: list[dict[str, Any]] = []
        gross_minor = 0
        line_discount_total = 0

        for line in items:
            qty = int(line.get("quantity", 0))
            if qty <= 0:
                raise LedgerServiceError(422, "INVALID_QUANTITY", "Each sale line quantity must be greater than zero.")
            line_disc = int(line.get("discount_minor", 0) or 0)
            if line_disc < 0:
                raise LedgerServiceError(422, "INVALID_DISCOUNT", "Line discount cannot be negative.")

            iid = line.get("inventory_item_id")
            if iid:
                inv = inv_map[str(iid)]
                qty_by_item[inv.id] = qty_by_item.get(inv.id, 0) + qty
                unit_price = int(
                    inv.selling_price_minor if line.get("unit_price_minor") is None else line["unit_price_minor"]
                )
                unit_cost = int(inv.unit_cost_minor)
                gst_bps = int(inv.gst_rate_bps if line.get("gst_rate_bps") is None else line["gst_rate_bps"])
                item_name = str(line.get("item_name") or inv.name)
                sku = inv.sku
            else:
                if line.get("unit_price_minor") is None:
                    raise LedgerServiceError(422, "MISSING_PRICE", "unit_price_minor is required for ad-hoc sale items.")
                unit_price = int(line["unit_price_minor"])
                unit_cost = int(line.get("unit_cost_minor", 0) or 0)
                gst_bps = int(line.get("gst_rate_bps", 0) if line.get("gst_rate_bps") is not None else 0)
                item_name = str(line.get("item_name") or "Direct Sale Item").strip()
                sku = line.get("sku")

            if unit_price < 0 or unit_cost < 0 or gst_bps < 0:
                raise LedgerServiceError(422, "NEGATIVE_VALUE", "Unit price, unit cost, and GST rate cannot be negative.")

            line_gross = qty * unit_price
            if line_disc > line_gross:
                raise LedgerServiceError(422, "INVALID_DISCOUNT", "Line discount cannot exceed line subtotal.")
            gross_minor += line_gross
            line_discount_total += line_disc
            computed_lines.append(
                {
                    "inventory_item_id": str(iid) if iid else None,
                    "item_name": item_name[:200],
                    "sku": sku,
                    "quantity": qty,
                    "unit_price_minor": unit_price,
                    "unit_cost_minor": unit_cost,
                    "discount_minor": line_disc,
                    "line_gross": line_gross,
                    "gst_bps": gst_bps,
                }
            )

        total_discount = line_discount_total + discount_amount_minor
        if total_discount > gross_minor:
            raise LedgerServiceError(422, "INVALID_DISCOUNT", "Total discount cannot exceed gross sale amount.")

        # Apply order-level discount proportionally across lines so tax aligns to the last paisa
        after_line_disc = gross_minor - line_discount_total
        remaining_order_disc = discount_amount_minor
        tax_minor = 0
        cogs_minor = 0

        for idx, cl in enumerate(computed_lines):
            line_base = cl["line_gross"] - cl["discount_minor"]
            if discount_amount_minor > 0 and after_line_disc > 0:
                if idx == len(computed_lines) - 1:
                    alloc_order_disc = remaining_order_disc
                else:
                    alloc_order_disc = int(
                        (
                            Decimal(discount_amount_minor) * Decimal(line_base) / Decimal(after_line_disc)
                        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    )
                    alloc_order_disc = min(alloc_order_disc, remaining_order_disc)
                    remaining_order_disc -= alloc_order_disc
            else:
                alloc_order_disc = 0

            line_taxable = max(0, line_base - alloc_order_disc)
            line_tax = apply_bps(line_taxable, cl["gst_bps"]) if cl["gst_bps"] > 0 else 0
            cl["tax_minor"] = line_tax
            cl["line_total_minor"] = line_taxable + line_tax
            tax_minor += line_tax
            cogs_minor += cl["quantity"] * cl["unit_cost_minor"]

        taxable_total_minor = gross_minor - total_discount
        net_minor = taxable_total_minor + tax_minor

        if status_clean == "paid":
            effective_paid = net_minor
        elif status_clean == "unpaid":
            effective_paid = 0
        else:
            if paid_amount_minor is None or paid_amount_minor <= 0 or paid_amount_minor >= net_minor:
                raise LedgerServiceError(
                    422,
                    "INVALID_PARTIAL_PAYMENT",
                    "Partial payment requires 0 < paid_amount_minor < net_amount_minor.",
                )
            effective_paid = int(paid_amount_minor)

        unpaid_minor = net_minor - effective_paid
        if unpaid_minor > 0 and party is None:
            raise LedgerServiceError(
                422,
                "PARTY_REQUIRED_FOR_CREDIT_SALE",
                "Customer party_id is required when recording an unpaid or partially paid credit sale.",
            )

        # Atomic conditional stock deduction in deterministic sorted SKU order
        for iid in sorted(qty_by_item.keys()):
            req_qty = qty_by_item[iid]
            res = await db.execute(
                update(InventoryItem)
                .where(
                    InventoryItem.id == iid,
                    InventoryItem.workspace_id == workspace_id,
                    InventoryItem.is_active == True,
                    InventoryItem.quantity_on_hand >= req_qty,
                )
                .values(
                    quantity_on_hand=InventoryItem.quantity_on_hand - req_qty,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            if res.rowcount != 1:
                inv = inv_map[iid]
                raise LedgerServiceError(
                    409,
                    "INSUFFICIENT_STOCK",
                    f"Insufficient stock for SKU '{inv.sku}' ({inv.name}); available={inv.quantity_on_hand}, requested={req_qty}.",
                )

        # Post paid cash/UPI/bank inflows atomically to the workspace ledger
        tx: Optional[Transaction] = None
        resolved_account_id: Optional[str] = account_id
        if effective_paid > 0:
            acc = await _resolve_business_account(db, workspace_id=workspace_id, account_id=account_id)
            resolved_account_id = acc.id
            tx, _ = await _post_business_ledger_entry(
                db,
                workspace_id=workspace_id,
                user_id=user_id,
                account_id=acc.id,
                amount_minor=effective_paid,
                direction="credit",
                source="business_sale",
                payee_merchant=(party.name if party else "Walk-in Customer"),
                description=f"Business sale ({mode_clean})",
                txn_date=sale_ts,
                dedupe_seed=f"biz_sale:{workspace_id}",
            )

        if unpaid_minor > 0 and party is not None:
            party.net_balance_minor = int(party.net_balance_minor or 0) + unpaid_minor

        sale_id = str(uuid.uuid4())
        sale_num = f"SALE-{sale_ts.strftime('%Y%m%d')}-{sale_id[:6].upper()}"
        sale = BusinessSale(
            id=sale_id,
            workspace_id=workspace_id,
            party_id=party.id if party else None,
            account_id=resolved_account_id,
            transaction_id=tx.id if tx else None,
            sale_number=sale_num,
            gross_amount_minor=gross_minor,
            discount_amount_minor=total_discount,
            tax_amount_minor=tax_minor,
            net_amount_minor=net_minor,
            paid_amount_minor=effective_paid,
            cogs_minor=cogs_minor,
            payment_mode=mode_clean,
            payment_status=status_clean,
            status="completed",
            idempotency_key=idempotency_key,
            notes=notes.strip() if notes else None,
            sold_at=sale_ts,
        )
        db.add(sale)
        await db.flush()

        sale_item_objs: list[BusinessSaleItem] = []
        for cl in computed_lines:
            si = BusinessSaleItem(
                workspace_id=workspace_id,
                sale_id=sale.id,
                inventory_item_id=cl["inventory_item_id"],
                item_name=cl["item_name"],
                sku=cl["sku"],
                quantity=cl["quantity"],
                unit_price_minor=cl["unit_price_minor"],
                unit_cost_minor=cl["unit_cost_minor"],
                discount_minor=cl["discount_minor"],
                tax_minor=cl["tax_minor"],
                line_total_minor=cl["line_total_minor"],
            )
            db.add(si)
            sale_item_objs.append(si)

            if cl["inventory_item_id"]:
                db.add(
                    InventoryMovement(
                        workspace_id=workspace_id,
                        item_id=cl["inventory_item_id"],
                        movement_type="sale_out",
                        quantity_delta=-cl["quantity"],
                        unit_cost_minor=cl["unit_cost_minor"],
                        reference_type="sale",
                        reference_id=sale.id,
                        notes=f"Sale {sale_num}",
                    )
                )

        if create_invoice and party is not None:
            inv_num = f"INV-{sale_ts.strftime('%Y%m%d')}-{sale.id[:6].upper()}"
            cgst, sgst, igst = _split_gst_components(tax_minor, supply_type)
            eff_bps = (
                int((Decimal(tax_minor) * Decimal("10000") / Decimal(taxable_total_minor)).quantize(Decimal("1")))
                if taxable_total_minor > 0
                else 0
            )
            inv_status = (
                "paid" if status_clean == "paid" else ("partially_paid" if status_clean == "partial" else "issued")
            )
            inv = BusinessInvoice(
                workspace_id=workspace_id,
                user_id=user_id,
                party_id=party.id,
                invoice_number=inv_num,
                invoice_type="receivable",
                subtotal_minor=gross_minor,
                discount_amount_minor=total_discount,
                gst_rate_bps=eff_bps,
                tax_amount_minor=tax_minor,
                cgst_minor=cgst,
                sgst_minor=sgst,
                igst_minor=igst,
                supply_type=supply_type,
                total_amount_minor=net_minor,
                paid_amount_minor=effective_paid,
                paid_transaction_id=tx.id if tx else None,
                sale_id=sale.id,
                due_date=sale_ts + timedelta(days=15),
                issued_at=sale_ts,
                status=inv_status,
                notes=notes.strip() if notes else f"Auto-generated from {sale_num}",
            )
            db.add(inv)
            await db.flush()
            sale.invoice_id = inv.id
            for cl in computed_lines:
                db.add(
                    BusinessInvoiceItem(
                        invoice_id=inv.id,
                        inventory_item_id=cl["inventory_item_id"],
                        description=cl["item_name"],
                        quantity=cl["quantity"],
                        unit_price_minor=cl["unit_price_minor"],
                        discount_minor=cl["discount_minor"],
                        gst_rate_bps=cl["gst_bps"],
                        tax_amount_minor=cl["tax_minor"],
                        line_total_minor=cl["line_total_minor"],
                    )
                )
            if effective_paid > 0:
                db.add(
                    BusinessInvoicePayment(
                        workspace_id=workspace_id,
                        invoice_id=inv.id,
                        account_id=resolved_account_id,
                        transaction_id=tx.id if tx else None,
                        party_id=party.id,
                        amount_minor=effective_paid,
                        payment_mode=mode_clean,
                        notes=f"Initial settlement from {sale_num}",
                        paid_at=sale_ts,
                    )
                )

        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.sale.create",
                entity_type="business_sale",
                entity_id=sale.id,
                new_values={"sale_number": sale_num, "net_minor": net_minor, "cogs_minor": cogs_minor},
            )
        )
        await db.flush()
        return 201, {
            "sale": serialize_sale(
                sale,
                items=sale_item_objs,
                party_name=party.name if party else None,
            )
        }

    return await _run_atomic(
        db,
        _op,
        workspace_id=workspace_id,
        operation="business_sale_create",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def list_sales(
    db: AsyncSession,
    workspace_id: str,
    *,
    payment_status: Optional[str] = None,
    status_filter: Optional[str] = None,
    party_id: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    stmt = select(BusinessSale).where(BusinessSale.workspace_id == workspace_id)
    if payment_status:
        stmt = stmt.where(BusinessSale.payment_status == payment_status)
    if status_filter:
        stmt = stmt.where(BusinessSale.status == status_filter)
    if party_id:
        stmt = stmt.where(BusinessSale.party_id == party_id)
    if start_date:
        stmt = stmt.where(BusinessSale.sold_at >= _as_utc(start_date))
    if end_date:
        stmt = stmt.where(BusinessSale.sold_at <= _as_utc(end_date))

    sales = (
        await db.execute(stmt.order_by(BusinessSale.sold_at.desc(), BusinessSale.created_at.desc()).limit(min(limit, 500)))
    ).scalars().all()
    if not sales:
        return []

    sale_ids = [s.id for s in sales]
    party_ids = {s.party_id for s in sales if s.party_id}
    item_rows = (
        await db.execute(select(BusinessSaleItem).where(BusinessSaleItem.sale_id.in_(sale_ids)))
    ).scalars().all()
    items_by_sale: dict[str, list[BusinessSaleItem]] = {}
    for row in item_rows:
        items_by_sale.setdefault(row.sale_id, []).append(row)

    parties_map: dict[str, BusinessParty] = {}
    if party_ids:
        party_rows = (
            await db.execute(select(BusinessParty).where(BusinessParty.id.in_(list(party_ids))))
        ).scalars().all()
        parties_map = {p.id: p for p in party_rows}

    result = [
        serialize_sale(
            s,
            items=items_by_sale.get(s.id, []),
            party_name=parties_map[s.party_id].name if s.party_id in parties_map else None,
        )
        for s in sales
    ]
    if search:
        q = search.strip().lower()
        result = [
            row
            for row in result
            if q in (row.get("sale_number") or "").lower()
            or q in (row.get("party_name") or "").lower()
            or any(q in it["item_name"].lower() or q in (it.get("sku") or "").lower() for it in row["items"])
        ]
    return result


async def get_sale_detail(db: AsyncSession, workspace_id: str, sale_id: str) -> dict[str, Any]:
    sale = (
        await db.execute(
            select(BusinessSale).where(BusinessSale.id == sale_id, BusinessSale.workspace_id == workspace_id)
        )
    ).scalars().first()
    if not sale:
        raise LedgerServiceError(404, "SALE_NOT_FOUND", "Business sale not found.")
    items = (await db.execute(select(BusinessSaleItem).where(BusinessSaleItem.sale_id == sale.id))).scalars().all()
    party = (
        (await db.execute(select(BusinessParty).where(BusinessParty.id == sale.party_id))).scalars().first()
        if sale.party_id
        else None
    )
    return serialize_sale(sale, items=list(items), party_name=party.name if party else None)


async def get_sales_report(
    db: AsyncSession,
    workspace_id: str,
    *,
    granularity: str = "daily",
    days: int = 30,
    reference_now: Optional[datetime] = None,
) -> dict[str, Any]:
    gran = granularity.lower()
    if gran not in {"daily", "weekly", "monthly"}:
        raise LedgerServiceError(422, "INVALID_GRANULARITY", "granularity must be daily, weekly, or monthly.")

    now = reference_now or datetime.now(timezone.utc)
    start_dt = now - timedelta(days=max(1, min(days, 365)))
    sales = (
        await db.execute(
            select(BusinessSale)
            .where(
                BusinessSale.workspace_id == workspace_id,
                BusinessSale.sold_at >= start_dt,
            )
            .order_by(BusinessSale.sold_at.asc())
        )
    ).scalars().all()

    completed = [s for s in sales if s.status != "reversed"]
    reversed_sales = [s for s in sales if s.status == "reversed"]

    buckets: dict[str, dict[str, int]] = {}
    for s in completed:
        dt = _as_utc(s.sold_at) or now
        if gran == "daily":
            label = dt.strftime("%Y-%m-%d")
        elif gran == "weekly":
            iso_year, iso_week, _ = dt.isocalendar()
            label = f"{iso_year}-W{iso_week:02d}"
        else:
            label = dt.strftime("%Y-%m")
        b = buckets.setdefault(label, {"gross": 0, "tax": 0, "net": 0, "paid": 0, "cogs": 0, "count": 0})
        b["gross"] += int(s.gross_amount_minor) - int(s.discount_amount_minor)
        b["tax"] += int(s.tax_amount_minor)
        b["net"] += int(s.net_amount_minor)
        b["paid"] += int(s.paid_amount_minor)
        b["cogs"] += int(s.cogs_minor)
        b["count"] += 1

    line_series = [
        {
            "period": k,
            "taxable_revenue_minor": v["gross"],
            "taxable_revenue": paise_to_rupees(v["gross"]),
            "net_sales_minor": v["net"],
            "net_sales": paise_to_rupees(v["net"]),
            "cogs_minor": v["cogs"],
            "cogs": paise_to_rupees(v["cogs"]),
            "gross_profit_minor": v["gross"] - v["cogs"],
            "gross_profit": paise_to_rupees(v["gross"] - v["cogs"]),
            "orders": v["count"],
        }
        for k, v in sorted(buckets.items())
    ]

    total_taxable = sum(max(0, int(s.gross_amount_minor) - int(s.discount_amount_minor)) for s in completed)
    total_tax = sum(int(s.tax_amount_minor) for s in completed)
    total_net = sum(int(s.net_amount_minor) for s in completed)
    total_paid = sum(int(s.paid_amount_minor) for s in completed)
    total_cogs = sum(int(s.cogs_minor) for s in completed)

    return {
        "granularity": gran,
        "summary": {
            "completed_orders": len(completed),
            "reversed_orders": len(reversed_sales),
            "taxable_revenue_minor": total_taxable,
            "taxable_revenue": paise_to_rupees(total_taxable),
            "tax_collected_minor": total_tax,
            "tax_collected": paise_to_rupees(total_tax),
            "net_sales_minor": total_net,
            "net_sales": paise_to_rupees(total_net),
            "collected_minor": total_paid,
            "collected": paise_to_rupees(total_paid),
            "receivable_minor": max(0, total_net - total_paid),
            "receivable": paise_to_rupees(max(0, total_net - total_paid)),
            "cogs_minor": total_cogs,
            "cogs": paise_to_rupees(total_cogs),
            "gross_profit_minor": total_taxable - total_cogs,
            "gross_profit": paise_to_rupees(total_taxable - total_cogs),
        },
        "line_series": line_series,
    }


async def reverse_business_sale(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    sale_id: str,
    reason: Optional[str] = None,
) -> dict[str, Any]:
    async def _op():
        stmt = select(BusinessSale).where(BusinessSale.id == sale_id, BusinessSale.workspace_id == workspace_id)
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        sale = (await db.execute(stmt)).scalars().first()
        if not sale:
            raise LedgerServiceError(404, "SALE_NOT_FOUND", "Business sale not found.")
        if sale.status == "reversed":
            raise LedgerServiceError(409, "ALREADY_REVERSED", "This business sale has already been reversed.")

        sale_items = (
            await db.execute(select(BusinessSaleItem).where(BusinessSaleItem.sale_id == sale.id))
        ).scalars().all()

        # Restore inventory in sorted SKU order
        restore_qty: dict[str, int] = {}
        cost_map: dict[str, int] = {}
        for si in sale_items:
            if si.inventory_item_id:
                restore_qty[si.inventory_item_id] = restore_qty.get(si.inventory_item_id, 0) + int(si.quantity)
                cost_map[si.inventory_item_id] = int(si.unit_cost_minor)
        for iid in sorted(restore_qty.keys()):
            qty = restore_qty[iid]
            await db.execute(
                update(InventoryItem)
                .where(InventoryItem.id == iid, InventoryItem.workspace_id == workspace_id)
                .values(
                    quantity_on_hand=InventoryItem.quantity_on_hand + qty,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            db.add(
                InventoryMovement(
                    workspace_id=workspace_id,
                    item_id=iid,
                    movement_type="return_in",
                    quantity_delta=qty,
                    unit_cost_minor=cost_map[iid],
                    reference_type="sale_reversal",
                    reference_id=sale.id,
                    notes=reason.strip() if reason else f"Reversal of {sale.sale_number}",
                )
            )

        # Reverse any cash/ledger receipt tied to this sale (+ any linked invoice payments)
        reversal_total_paid = int(sale.paid_amount_minor)
        if sale.transaction_id:
            orig_tx = (
                await db.execute(select(Transaction).where(Transaction.id == sale.transaction_id))
            ).scalars().first()
            if orig_tx and orig_tx.account_id and orig_tx.status != "reversed":
                _, new_posted = await _apply_atomic_balance_delta(
                    db,
                    account_id=orig_tx.account_id,
                    workspace_id=workspace_id,
                    delta_minor=-int(orig_tx.amount_minor),
                    require_sufficient_available=int(orig_tx.amount_minor),
                )
                orig_tx.status = "reversed"
                rev_tx = Transaction(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    account_id=orig_tx.account_id,
                    parent_transaction_id=orig_tx.id,
                    amount_minor=orig_tx.amount_minor,
                    direction="debit",
                    txn_type="debit",
                    currency=orig_tx.currency,
                    balance_after_minor=new_posted,
                    date=datetime.now(timezone.utc),
                    payee_merchant=orig_tx.payee_merchant,
                    description=f"Reversal of {sale.sale_number}",
                    source="reversal",
                    confidence=1.0,
                    needs_review=False,
                    category_review_status="auto",
                    status="succeeded",
                    dedupe_hash=hashlib.sha256(f"rev:{orig_tx.id}:{uuid.uuid4()}".encode()).hexdigest(),
                )
                db.add(rev_tx)
                await db.flush()
                db.add(
                    LedgerEntry(
                        workspace_id=workspace_id,
                        account_id=orig_tx.account_id,
                        transaction_id=rev_tx.id,
                        entry_type="reversal",
                        amount_minor=-int(orig_tx.amount_minor),
                        balance_after_minor=new_posted,
                        currency=orig_tx.currency,
                    )
                )

        unpaid_minor = max(0, int(sale.net_amount_minor) - reversal_total_paid)
        if unpaid_minor > 0 and sale.party_id:
            party = (
                await db.execute(select(BusinessParty).where(BusinessParty.id == sale.party_id))
            ).scalars().first()
            if party:
                party.net_balance_minor = int(party.net_balance_minor or 0) - unpaid_minor

        if sale.invoice_id:
            inv = (
                await db.execute(select(BusinessInvoice).where(BusinessInvoice.id == sale.invoice_id))
            ).scalars().first()
            if inv:
                inv.status = "cancelled"

        sale.status = "reversed"
        sale.payment_status = "reversed"
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.sale.reverse",
                entity_type="business_sale",
                entity_id=sale.id,
                new_values={"sale_number": sale.sale_number, "reason": reason},
            )
        )
        await db.flush()
        party_name = None
        if sale.party_id:
            p = (await db.execute(select(BusinessParty).where(BusinessParty.id == sale.party_id))).scalars().first()
            party_name = p.name if p else None
        return 200, {"sale": serialize_sale(sale, items=list(sale_items), party_name=party_name)}

    _, body, _ = await _run_atomic(db, _op)
    return body


# ==============================================================================
# MODULE 4: CUSTOMER & SUPPLIER PARTIES
# ==============================================================================


async def list_parties(
    db: AsyncSession,
    workspace_id: str,
    *,
    party_type: Optional[str] = None,
    search: Optional[str] = None,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    stmt = select(BusinessParty).where(BusinessParty.workspace_id == workspace_id)
    if not include_archived:
        stmt = stmt.where(BusinessParty.is_active == True)
    if party_type in VALID_PARTY_TYPES:
        stmt = stmt.where(BusinessParty.party_type == party_type)
    parties = (await db.execute(stmt.order_by(BusinessParty.name.asc()))).scalars().all()
    if search:
        q = search.strip().lower()
        parties = [
            p
            for p in parties
            if q in p.name.lower()
            or q in (p.phone or "").lower()
            or q in (p.gstin or "").lower()
            or q in (p.email or "").lower()
        ]
    return [serialize_party(p) for p in parties]


async def create_party(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    name: str,
    party_type: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    gstin: Optional[str] = None,
    address: Optional[str] = None,
) -> dict[str, Any]:
    clean_name = name.strip()
    ptype = party_type.strip().lower()
    if not clean_name:
        raise LedgerServiceError(422, "INVALID_NAME", "Party name is required.")
    if ptype not in VALID_PARTY_TYPES:
        raise LedgerServiceError(422, "INVALID_PARTY_TYPE", "party_type must be customer or supplier.")

    async def _op():
        party = BusinessParty(
            workspace_id=workspace_id,
            user_id=user_id,
            name=clean_name[:255],
            party_type=ptype,
            phone=phone.strip()[:20] if phone else None,
            email=email.strip()[:100] if email else None,
            gstin=gstin.strip().upper()[:20] if gstin else None,
            address=address.strip()[:255] if address else None,
            net_balance_minor=0,
            is_active=True,
        )
        db.add(party)
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.party.create",
                entity_type="business_party",
                entity_id=party.id,
                new_values={"name": party.name, "party_type": ptype},
            )
        )
        await db.flush()
        return 201, {"party": serialize_party(party)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def update_party(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    party_id: str,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    gstin: Optional[str] = None,
    address: Optional[str] = None,
) -> dict[str, Any]:
    async def _op():
        party = (
            await db.execute(
                select(BusinessParty).where(BusinessParty.id == party_id, BusinessParty.workspace_id == workspace_id)
            )
        ).scalars().first()
        if not party:
            raise LedgerServiceError(404, "PARTY_NOT_FOUND", "Business party not found.")
        if name is not None:
            if not name.strip():
                raise LedgerServiceError(422, "INVALID_NAME", "Party name cannot be empty.")
            party.name = name.strip()[:255]
        if phone is not None:
            party.phone = phone.strip()[:20] or None
        if email is not None:
            party.email = email.strip()[:100] or None
        if gstin is not None:
            party.gstin = gstin.strip().upper()[:20] or None
        if address is not None:
            party.address = address.strip()[:255] or None

        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.party.update",
                entity_type="business_party",
                entity_id=party.id,
                new_values={"name": party.name},
            )
        )
        await db.flush()
        return 200, {"party": serialize_party(party)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def archive_party(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    party_id: str,
) -> dict[str, Any]:
    async def _op():
        party = (
            await db.execute(
                select(BusinessParty).where(BusinessParty.id == party_id, BusinessParty.workspace_id == workspace_id)
            )
        ).scalars().first()
        if not party:
            raise LedgerServiceError(404, "PARTY_NOT_FOUND", "Business party not found.")
        if int(party.net_balance_minor or 0) != 0:
            raise LedgerServiceError(
                409,
                "PARTY_HAS_OPEN_BALANCE",
                "Cannot archive a customer/supplier with an unsettled receivable or payable balance.",
            )
        party.is_active = False
        party.archived_at = datetime.now(timezone.utc)
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.party.archive",
                entity_type="business_party",
                entity_id=party.id,
                new_values={"name": party.name},
            )
        )
        await db.flush()
        return 200, {"party": serialize_party(party)}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def get_party_ledger(db: AsyncSession, workspace_id: str, party_id: str) -> dict[str, Any]:
    party = (
        await db.execute(
            select(BusinessParty).where(BusinessParty.id == party_id, BusinessParty.workspace_id == workspace_id)
        )
    ).scalars().first()
    if not party:
        raise LedgerServiceError(404, "PARTY_NOT_FOUND", "Business party not found.")

    invoices = (
        await db.execute(
            select(BusinessInvoice)
            .where(BusinessInvoice.workspace_id == workspace_id, BusinessInvoice.party_id == party.id)
            .order_by(BusinessInvoice.created_at.desc())
        )
    ).scalars().all()
    sales = (
        await db.execute(
            select(BusinessSale)
            .where(BusinessSale.workspace_id == workspace_id, BusinessSale.party_id == party.id)
            .order_by(BusinessSale.sold_at.desc())
        )
    ).scalars().all()
    payments = (
        await db.execute(
            select(BusinessInvoicePayment)
            .where(BusinessInvoicePayment.workspace_id == workspace_id, BusinessInvoicePayment.party_id == party.id)
            .order_by(BusinessInvoicePayment.paid_at.desc())
        )
    ).scalars().all()

    return {
        "party": serialize_party(party),
        "invoices": [serialize_invoice(inv, party=party) for inv in invoices],
        "sales": [serialize_sale(s, party_name=party.name) for s in sales],
        "payments": [
            {
                "id": p.id,
                "invoice_id": p.invoice_id,
                "amount_minor": int(p.amount_minor),
                "amount": paise_to_rupees(p.amount_minor),
                "payment_mode": p.payment_mode,
                "reference": p.reference,
                "notes": p.notes,
                "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            }
            for p in payments
        ],
    }


# ==============================================================================
# MODULE 3: INVOICING & PAYMENTS
# ==============================================================================


async def create_invoice(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    invoice_number: str,
    invoice_type: str,
    due_date: datetime,
    party_id: Optional[str] = None,
    party_name: Optional[str] = None,
    party_type: Optional[str] = None,
    gstin: Optional[str] = None,
    items: Optional[list[dict[str, Any]]] = None,
    subtotal_minor: Optional[int] = None,
    discount_amount_minor: int = 0,
    gst_rate_bps: int = 1800,
    supply_type: str = "intra_state",
    status: str = "issued",
    notes: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    inv_num = invoice_number.strip()
    itype = invoice_type.strip().lower()
    stype = (supply_type or "intra_state").strip().lower()
    st_clean = (status or "issued").strip().lower()
    if not inv_num:
        raise LedgerServiceError(422, "INVALID_INVOICE_NUMBER", "Invoice number is required.")
    if itype not in VALID_INVOICE_TYPES:
        raise LedgerServiceError(422, "INVALID_INVOICE_TYPE", "invoice_type must be receivable or payable.")
    if stype not in VALID_SUPPLY_TYPES:
        raise LedgerServiceError(422, "INVALID_SUPPLY_TYPE", "supply_type must be intra_state or inter_state.")
    if st_clean not in {"draft", "issued", "pending"}:
        raise LedgerServiceError(422, "INVALID_STATUS", "New invoice status must be draft, issued, or pending.")
    if discount_amount_minor < 0 or gst_rate_bps < 0:
        raise LedgerServiceError(422, "NEGATIVE_VALUE", "Discount and GST rate cannot be negative.")

    due_utc = _as_utc(due_date) or datetime.now(timezone.utc)
    req_hash = canonical_request_hash(
        {
            "workspace_id": workspace_id,
            "invoice_number": inv_num,
            "invoice_type": itype,
            "party_id": party_id,
            "items": items or [],
            "subtotal_minor": subtotal_minor,
            "discount_amount_minor": discount_amount_minor,
            "gst_rate_bps": gst_rate_bps,
            "supply_type": stype,
            "status": st_clean,
        }
    )

    async def _op():
        dup = (
            await db.execute(
                select(BusinessInvoice).where(
                    BusinessInvoice.workspace_id == workspace_id,
                    BusinessInvoice.invoice_number == inv_num,
                )
            )
        ).scalars().first()
        if dup:
            raise LedgerServiceError(
                409,
                "DUPLICATE_INVOICE_NUMBER",
                f"Invoice number '{inv_num}' already exists in this workspace.",
            )

        party: Optional[BusinessParty] = None
        if party_id:
            party = (
                await db.execute(
                    select(BusinessParty).where(
                        BusinessParty.id == party_id,
                        BusinessParty.workspace_id == workspace_id,
                        BusinessParty.is_active == True,
                    )
                )
            ).scalars().first()
            if not party:
                raise LedgerServiceError(404, "PARTY_NOT_FOUND", "Active customer/supplier party not found.")
        elif party_name and party_name.strip():
            inferred_type = (party_type or ("customer" if itype == "receivable" else "supplier")).strip().lower()
            if inferred_type not in VALID_PARTY_TYPES:
                inferred_type = "customer" if itype == "receivable" else "supplier"
            party = BusinessParty(
                workspace_id=workspace_id,
                user_id=user_id,
                name=party_name.strip()[:255],
                party_type=inferred_type,
                gstin=gstin.strip().upper()[:20] if gstin else None,
                net_balance_minor=0,
                is_active=True,
            )
            db.add(party)
            await db.flush()
        else:
            raise LedgerServiceError(422, "PARTY_REQUIRED", "party_id (or party_name) is required to create an invoice.")

        line_records: list[dict[str, Any]] = []
        raw_subtotal = 0
        line_disc_total = 0
        if items:
            for line in items:
                qty = int(line.get("quantity", 1))
                uprice = int(line.get("unit_price_minor", 0))
                ldisc = int(line.get("discount_minor", 0) or 0)
                lbps = int(gst_rate_bps if line.get("gst_rate_bps") is None else line["gst_rate_bps"])
                if qty <= 0 or uprice < 0 or ldisc < 0 or lbps < 0:
                    raise LedgerServiceError(422, "INVALID_LINE_ITEM", "Invalid quantity, price, discount, or GST rate.")
                line_gross = qty * uprice
                if ldisc > line_gross:
                    raise LedgerServiceError(422, "INVALID_DISCOUNT", "Line discount cannot exceed line amount.")
                raw_subtotal += line_gross
                line_disc_total += ldisc
                line_records.append(
                    {
                        "inventory_item_id": line.get("inventory_item_id"),
                        "description": str(line.get("description") or "Invoice Line Item")[:255],
                        "quantity": qty,
                        "unit_price_minor": uprice,
                        "discount_minor": ldisc,
                        "gst_bps": lbps,
                        "line_gross": line_gross,
                    }
                )
        elif subtotal_minor is not None and subtotal_minor >= 0:
            raw_subtotal = int(subtotal_minor)
            line_records.append(
                {
                    "inventory_item_id": None,
                    "description": (notes or f"{itype.title()} Invoice {inv_num}")[:255],
                    "quantity": 1,
                    "unit_price_minor": raw_subtotal,
                    "discount_minor": 0,
                    "gst_bps": gst_rate_bps,
                    "line_gross": raw_subtotal,
                }
            )
        else:
            raise LedgerServiceError(422, "EMPTY_INVOICE", "Provide invoice items or a valid subtotal_minor.")

        total_discount = line_disc_total + discount_amount_minor
        if total_discount > raw_subtotal:
            raise LedgerServiceError(422, "INVALID_DISCOUNT", "Discount cannot exceed invoice subtotal.")

        after_line_disc = raw_subtotal - line_disc_total
        rem_order_disc = discount_amount_minor
        tax_total = 0
        for idx, lr in enumerate(line_records):
            lbase = lr["line_gross"] - lr["discount_minor"]
            if discount_amount_minor > 0 and after_line_disc > 0:
                if idx == len(line_records) - 1:
                    alloc = rem_order_disc
                else:
                    alloc = int(
                        (
                            Decimal(discount_amount_minor) * Decimal(lbase) / Decimal(after_line_disc)
                        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    )
                    alloc = min(alloc, rem_order_disc)
                    rem_order_disc -= alloc
            else:
                alloc = 0
            ltaxable = max(0, lbase - alloc)
            ltax = apply_bps(ltaxable, lr["gst_bps"]) if lr["gst_bps"] > 0 else 0
            lr["tax_amount_minor"] = ltax
            lr["line_total_minor"] = ltaxable + ltax
            tax_total += ltax

        taxable_total = raw_subtotal - total_discount
        total_amount = taxable_total + tax_total
        cgst, sgst, igst = _split_gst_components(tax_total, stype)

        now_dt = datetime.now(timezone.utc)
        inv = BusinessInvoice(
            workspace_id=workspace_id,
            user_id=user_id,
            party_id=party.id,
            invoice_number=inv_num,
            invoice_type=itype,
            subtotal_minor=raw_subtotal,
            discount_amount_minor=total_discount,
            gst_rate_bps=gst_rate_bps,
            tax_amount_minor=tax_total,
            cgst_minor=cgst,
            sgst_minor=sgst,
            igst_minor=igst,
            supply_type=stype,
            total_amount_minor=total_amount,
            paid_amount_minor=0,
            due_date=due_utc,
            issued_at=now_dt if st_clean in {"issued", "pending"} else None,
            status=st_clean,
            idempotency_key=idempotency_key,
            notes=notes.strip()[:255] if notes else None,
        )
        db.add(inv)
        await db.flush()

        item_objs: list[BusinessInvoiceItem] = []
        for lr in line_records:
            bii = BusinessInvoiceItem(
                invoice_id=inv.id,
                inventory_item_id=lr["inventory_item_id"],
                description=lr["description"],
                quantity=lr["quantity"],
                unit_price_minor=lr["unit_price_minor"],
                discount_minor=lr["discount_minor"],
                gst_rate_bps=lr["gst_bps"],
                tax_amount_minor=lr["tax_amount_minor"],
                line_total_minor=lr["line_total_minor"],
            )
            db.add(bii)
            item_objs.append(bii)

        if st_clean in {"issued", "pending"}:
            if itype == "receivable":
                party.net_balance_minor = int(party.net_balance_minor or 0) + total_amount
            else:
                party.net_balance_minor = int(party.net_balance_minor or 0) - total_amount

        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.invoice.create",
                entity_type="business_invoice",
                entity_id=inv.id,
                new_values={"invoice_number": inv_num, "total_minor": total_amount, "status": st_clean},
            )
        )
        await db.flush()
        return 201, {"invoice": serialize_invoice(inv, party=party, items=item_objs, payments=[])}

    return await _run_atomic(
        db,
        _op,
        workspace_id=workspace_id,
        operation="business_invoice_create",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def list_invoices(
    db: AsyncSession,
    workspace_id: str,
    *,
    invoice_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    party_id: Optional[str] = None,
    search: Optional[str] = None,
) -> list[dict[str, Any]]:
    stmt = select(BusinessInvoice).where(BusinessInvoice.workspace_id == workspace_id)
    if invoice_type in VALID_INVOICE_TYPES:
        stmt = stmt.where(BusinessInvoice.invoice_type == invoice_type)
    if party_id:
        stmt = stmt.where(BusinessInvoice.party_id == party_id)
    invoices = (await db.execute(stmt.order_by(BusinessInvoice.created_at.desc()))).scalars().all()
    if not invoices:
        return []

    inv_ids = [i.id for i in invoices]
    party_ids = {i.party_id for i in invoices}
    parties = (await db.execute(select(BusinessParty).where(BusinessParty.id.in_(list(party_ids))))).scalars().all()
    parties_map = {p.id: p for p in parties}

    item_rows = (
        await db.execute(select(BusinessInvoiceItem).where(BusinessInvoiceItem.invoice_id.in_(inv_ids)))
    ).scalars().all()
    items_map: dict[str, list[BusinessInvoiceItem]] = {}
    for row in item_rows:
        items_map.setdefault(row.invoice_id, []).append(row)

    pay_rows = (
        await db.execute(select(BusinessInvoicePayment).where(BusinessInvoicePayment.invoice_id.in_(inv_ids)))
    ).scalars().all()
    pay_map: dict[str, list[BusinessInvoicePayment]] = {}
    for row in pay_rows:
        pay_map.setdefault(row.invoice_id, []).append(row)

    now = datetime.now(timezone.utc)
    result = [
        serialize_invoice(
            inv,
            party=parties_map.get(inv.party_id),
            items=items_map.get(inv.id, []),
            payments=pay_map.get(inv.id, []),
            now=now,
        )
        for inv in invoices
    ]
    if status_filter:
        sf = status_filter.strip().lower()
        result = [r for r in result if r["status"] == sf or r["stored_status"] == sf]
    if search:
        q = search.strip().lower()
        result = [
            r
            for r in result
            if q in r["invoice_number"].lower() or q in (r.get("party_name") or "").lower()
        ]
    return result


async def get_invoice_detail(db: AsyncSession, workspace_id: str, invoice_id: str) -> dict[str, Any]:
    inv = (
        await db.execute(
            select(BusinessInvoice).where(
                BusinessInvoice.id == invoice_id,
                BusinessInvoice.workspace_id == workspace_id,
            )
        )
    ).scalars().first()
    if not inv:
        raise LedgerServiceError(404, "INVOICE_NOT_FOUND", "Business invoice not found.")
    party = (await db.execute(select(BusinessParty).where(BusinessParty.id == inv.party_id))).scalars().first()
    items = (await db.execute(select(BusinessInvoiceItem).where(BusinessInvoiceItem.invoice_id == inv.id))).scalars().all()
    payments = (
        await db.execute(
            select(BusinessInvoicePayment)
            .where(BusinessInvoicePayment.invoice_id == inv.id)
            .order_by(BusinessInvoicePayment.paid_at.asc())
        )
    ).scalars().all()
    return serialize_invoice(inv, party=party, items=list(items), payments=list(payments))


async def update_invoice_status(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    invoice_id: str,
    new_status: str,
) -> dict[str, Any]:
    st_clean = new_status.strip().lower()
    if st_clean not in {"issued", "cancelled", "overdue"}:
        raise LedgerServiceError(422, "INVALID_STATUS", "Status transition only supports issued, overdue, or cancelled.")

    async def _op():
        stmt = select(BusinessInvoice).where(
            BusinessInvoice.id == invoice_id,
            BusinessInvoice.workspace_id == workspace_id,
        )
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        inv = (await db.execute(stmt)).scalars().first()
        if not inv:
            raise LedgerServiceError(404, "INVOICE_NOT_FOUND", "Business invoice not found.")
        if inv.status == "cancelled":
            raise LedgerServiceError(409, "ALREADY_CANCELLED", "Cancelled invoices cannot be modified.")
        if st_clean == "cancelled" and int(inv.paid_amount_minor) > 0:
            raise LedgerServiceError(
                409,
                "INVOICE_HAS_PAYMENTS",
                "Cannot cancel an invoice that already has recorded payments.",
            )

        party = (await db.execute(select(BusinessParty).where(BusinessParty.id == inv.party_id))).scalars().first()
        if st_clean == "issued" and inv.status == "draft":
            inv.issued_at = datetime.now(timezone.utc)
            if party:
                delta = int(inv.total_amount_minor) if inv.invoice_type == "receivable" else -int(inv.total_amount_minor)
                party.net_balance_minor = int(party.net_balance_minor or 0) + delta
        elif st_clean == "cancelled" and inv.status != "draft":
            rem = max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
            if party and rem > 0:
                delta = -rem if inv.invoice_type == "receivable" else rem
                party.net_balance_minor = int(party.net_balance_minor or 0) + delta

        inv.status = st_clean
        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.invoice.status",
                entity_type="business_invoice",
                entity_id=inv.id,
                new_values={"status": st_clean},
            )
        )
        await db.flush()
        items = (
            await db.execute(select(BusinessInvoiceItem).where(BusinessInvoiceItem.invoice_id == inv.id))
        ).scalars().all()
        payments = (
            await db.execute(select(BusinessInvoicePayment).where(BusinessInvoicePayment.invoice_id == inv.id))
        ).scalars().all()
        return 200, {"invoice": serialize_invoice(inv, party=party, items=list(items), payments=list(payments))}

    _, body, _ = await _run_atomic(db, _op)
    return body


async def record_invoice_payment(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    invoice_id: str,
    amount_minor: int,
    account_id: Optional[str] = None,
    payment_mode: str = "upi",
    reference: Optional[str] = None,
    notes: Optional[str] = None,
    paid_at: Optional[datetime] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    if amount_minor <= 0:
        raise LedgerServiceError(422, "INVALID_AMOUNT", "Payment amount must be positive.")
    mode_clean = (payment_mode or "upi").strip().lower()
    if mode_clean not in VALID_PAYMENT_MODES:
        raise LedgerServiceError(422, "INVALID_PAYMENT_MODE", f"Unsupported payment mode: {mode_clean}")
    paid_ts = _as_utc(paid_at) or datetime.now(timezone.utc)
    req_hash = canonical_request_hash(
        {
            "workspace_id": workspace_id,
            "invoice_id": invoice_id,
            "amount_minor": amount_minor,
            "account_id": account_id,
            "payment_mode": mode_clean,
            "reference": reference,
        }
    )

    async def _op():
        stmt = select(BusinessInvoice).where(
            BusinessInvoice.id == invoice_id,
            BusinessInvoice.workspace_id == workspace_id,
        )
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        inv = (await db.execute(stmt)).scalars().first()
        if not inv:
            raise LedgerServiceError(404, "INVOICE_NOT_FOUND", "Business invoice not found.")
        if inv.status in {"draft", "cancelled"}:
            raise LedgerServiceError(409, "INVOICE_NOT_PAYABLE", f"Cannot record payments on {inv.status} invoices.")

        remaining_minor = int(inv.total_amount_minor) - int(inv.paid_amount_minor)
        if remaining_minor <= 0 or inv.status == "paid":
            raise LedgerServiceError(409, "INVOICE_ALREADY_PAID", "This invoice is already fully paid.")
        if amount_minor > remaining_minor:
            raise LedgerServiceError(
                422,
                "OVERPAYMENT_NOT_ALLOWED",
                f"Payment ({amount_minor}) exceeds remaining balance ({remaining_minor}).",
            )

        party = (await db.execute(select(BusinessParty).where(BusinessParty.id == inv.party_id))).scalars().first()
        acc = await _resolve_business_account(db, workspace_id=workspace_id, account_id=account_id)
        direction = "credit" if inv.invoice_type == "receivable" else "debit"
        tx, _ = await _post_business_ledger_entry(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=acc.id,
            amount_minor=amount_minor,
            direction=direction,
            source="invoice_payment",
            payee_merchant=(party.name if party else inv.invoice_number),
            description=f"Invoice {inv.invoice_number} payment ({mode_clean})",
            txn_date=paid_ts,
            dedupe_seed=f"inv_pay:{inv.id}",
        )

        pay = BusinessInvoicePayment(
            workspace_id=workspace_id,
            invoice_id=inv.id,
            account_id=acc.id,
            transaction_id=tx.id,
            party_id=inv.party_id,
            amount_minor=amount_minor,
            payment_mode=mode_clean,
            reference=reference.strip()[:120] if reference else None,
            idempotency_key=idempotency_key,
            notes=notes.strip()[:255] if notes else None,
            paid_at=paid_ts,
        )
        db.add(pay)

        inv.paid_amount_minor = int(inv.paid_amount_minor) + amount_minor
        inv.paid_transaction_id = tx.id
        inv.status = "paid" if inv.paid_amount_minor >= inv.total_amount_minor else "partially_paid"

        if party:
            bal_delta = -amount_minor if inv.invoice_type == "receivable" else amount_minor
            party.net_balance_minor = int(party.net_balance_minor or 0) + bal_delta

        # Keep linked BusinessSale in sync so receivables and paid status never drift
        if inv.sale_id:
            sale = (
                await db.execute(select(BusinessSale).where(BusinessSale.id == inv.sale_id))
            ).scalars().first()
            if sale:
                sale.paid_amount_minor = min(int(sale.net_amount_minor), int(sale.paid_amount_minor) + amount_minor)
                sale.payment_status = "paid" if sale.paid_amount_minor >= sale.net_amount_minor else "partial"

        db.add(
            AuditLog(
                workspace_id=workspace_id,
                user_id=user_id,
                action="business.invoice.payment",
                entity_type="business_invoice",
                entity_id=inv.id,
                new_values={"amount_minor": amount_minor, "status": inv.status, "transaction_id": tx.id},
            )
        )
        await db.flush()
        items = (
            await db.execute(select(BusinessInvoiceItem).where(BusinessInvoiceItem.invoice_id == inv.id))
        ).scalars().all()
        payments = (
            await db.execute(
                select(BusinessInvoicePayment)
                .where(BusinessInvoicePayment.invoice_id == inv.id)
                .order_by(BusinessInvoicePayment.paid_at.asc())
            )
        ).scalars().all()
        return 200, {"invoice": serialize_invoice(inv, party=party, items=list(items), payments=list(payments))}

    return await _run_atomic(
        db,
        _op,
        workspace_id=workspace_id,
        operation="business_invoice_payment",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def get_aging_report(db: AsyncSession, workspace_id: str, *, reference_now: Optional[datetime] = None) -> dict[str, Any]:
    now = reference_now or datetime.now(timezone.utc)
    invoices = (
        await db.execute(
            select(BusinessInvoice).where(
                BusinessInvoice.workspace_id == workspace_id,
                BusinessInvoice.status.notin_(["draft", "cancelled", "paid"]),
            )
        )
    ).scalars().all()
    party_ids = {i.party_id for i in invoices}
    parties_map: dict[str, BusinessParty] = {}
    if party_ids:
        rows = (await db.execute(select(BusinessParty).where(BusinessParty.id.in_(list(party_ids))))).scalars().all()
        parties_map = {p.id: p for p in rows}

    rec_buckets = {"current": 0, "0_30": 0, "31_60": 0, "61_90": 0, "90_plus": 0}
    pay_buckets = {"current": 0, "0_30": 0, "31_60": 0, "61_90": 0, "90_plus": 0}
    rec_items: list[dict[str, Any]] = []
    pay_items: list[dict[str, Any]] = []

    for inv in invoices:
        rem = max(0, int(inv.total_amount_minor) - int(inv.paid_amount_minor))
        if rem <= 0:
            continue
        due = _as_utc(inv.due_date) or now
        overdue_days = (now.date() - due.date()).days
        if overdue_days <= 0:
            bucket = "current"
        elif overdue_days <= 30:
            bucket = "0_30"
        elif overdue_days <= 60:
            bucket = "31_60"
        elif overdue_days <= 90:
            bucket = "61_90"
        else:
            bucket = "90_plus"

        entry = {
            "invoice_id": inv.id,
            "invoice_number": inv.invoice_number,
            "party_id": inv.party_id,
            "party_name": parties_map[inv.party_id].name if inv.party_id in parties_map else None,
            "due_date": inv.due_date.isoformat() if inv.due_date else None,
            "days_overdue": max(0, overdue_days),
            "bucket": bucket,
            "balance_due_minor": rem,
            "balance_due": paise_to_rupees(rem),
        }
        if inv.invoice_type == "receivable":
            rec_buckets[bucket] += rem
            rec_items.append(entry)
        else:
            pay_buckets[bucket] += rem
            pay_items.append(entry)

    return {
        "receivables_buckets_minor": rec_buckets,
        "payables_buckets_minor": pay_buckets,
        "receivables_aging": sorted(rec_items, key=lambda x: x["days_overdue"], reverse=True),
        "payables_aging": sorted(pay_items, key=lambda x: x["days_overdue"], reverse=True),
    }


async def export_gst_csv_rows(db: AsyncSession, workspace_id: str) -> list[list[Any]]:
    invoices = (
        await db.execute(
            select(BusinessInvoice)
            .where(
                BusinessInvoice.workspace_id == workspace_id,
                BusinessInvoice.invoice_type == "receivable",
                BusinessInvoice.status.notin_(["draft", "cancelled"]),
            )
            .order_by(BusinessInvoice.created_at.asc())
        )
    ).scalars().all()
    party_ids = {i.party_id for i in invoices}
    parties_map: dict[str, BusinessParty] = {}
    if party_ids:
        rows = (await db.execute(select(BusinessParty).where(BusinessParty.id.in_(list(party_ids))))).scalars().all()
        parties_map = {p.id: p for p in rows}

    csv_rows: list[list[Any]] = []
    for inv in invoices:
        p = parties_map.get(inv.party_id)
        taxable_minor = max(0, int(inv.subtotal_minor) - int(inv.discount_amount_minor))
        inv_date = (inv.issued_at or inv.created_at).strftime("%Y-%m-%d")
        csv_rows.append(
            [
                p.gstin or "" if p else "",
                p.name if p else "",
                inv.invoice_number,
                inv_date,
                f"{paise_to_rupees(inv.total_amount_minor):.2f}",
                f"{paise_to_rupees(taxable_minor):.2f}",
                f"{paise_to_rupees(inv.igst_minor):.2f}",
                f"{paise_to_rupees(inv.cgst_minor):.2f}",
                f"{paise_to_rupees(inv.sgst_minor):.2f}",
            ]
        )
    return csv_rows
