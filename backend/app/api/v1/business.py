import csv
import io
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import rupees_to_paise
from app.db.session import get_db
from app.services.business import (
    adjust_inventory_stock,
    archive_party,
    compute_business_cash_flow,
    compute_business_dashboard,
    compute_business_intelligence,
    compute_business_pnl,
    create_inventory_item,
    create_invoice,
    create_party,
    export_gst_csv_rows,
    get_aging_report,
    get_invoice_detail,
    get_party_ledger,
    get_sale_detail,
    get_sales_report,
    list_inventory_items,
    list_inventory_movements,
    list_invoices,
    list_parties,
    list_sales,
    record_business_sale,
    record_invoice_payment,
    reverse_business_sale,
    update_inventory_item,
    update_invoice_status,
    update_party,
)
from app.services.business.erp_service import parse_iso_dt
from app.services.ledger_service import LedgerServiceError

router = APIRouter(prefix="/business", tags=["Small Business Module"])

ALLOWED_MUTATION_ROLES = {"owner", "business_manager"}


def _require_business_workspace(ctx: WorkspaceContext) -> None:
    if ctx.workspace.workspace_type != "business":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: endpoint requires an authorized business workspace",
        )


def _require_business_writer(ctx: WorkspaceContext) -> None:
    _require_business_workspace(ctx)
    if ctx.membership.role not in ALLOWED_MUTATION_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewers cannot create or modify business ERP records.",
        )


def _handle_erp_error(exc: LedgerServiceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message, "details": exc.details},
    )


# ==============================================================================
# PYDANTIC SCHEMAS
# ==============================================================================


class InventoryCreateRequest(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=255)
    unit: str = Field("pcs", max_length=20)
    unit_cost_minor: Optional[int] = Field(None, ge=0)
    unit_cost: Optional[float] = Field(None, ge=0)
    selling_price_minor: Optional[int] = Field(None, ge=0)
    selling_price: Optional[float] = Field(None, ge=0)
    gst_rate_bps: int = Field(1800, ge=0, le=5000)
    quantity_on_hand: int = Field(0, ge=0)
    reorder_level: int = Field(5, ge=0)


class InventoryUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=255)
    unit: Optional[str] = Field(None, max_length=20)
    unit_cost_minor: Optional[int] = Field(None, ge=0)
    unit_cost: Optional[float] = Field(None, ge=0)
    selling_price_minor: Optional[int] = Field(None, ge=0)
    selling_price: Optional[float] = Field(None, ge=0)
    gst_rate_bps: Optional[int] = Field(None, ge=0, le=5000)
    reorder_level: Optional[int] = Field(None, ge=0)
    is_active: Optional[bool] = None


class StockAdjustRequest(BaseModel):
    quantity_delta: int
    movement_type: str = "adjustment"
    unit_cost_minor: Optional[int] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=255)


class SaleLineItemRequest(BaseModel):
    inventory_item_id: Optional[str] = None
    item_name: Optional[str] = Field(None, max_length=200)
    sku: Optional[str] = Field(None, max_length=64)
    quantity: int = Field(..., gt=0)
    unit_price_minor: Optional[int] = Field(None, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)
    unit_cost_minor: Optional[int] = Field(None, ge=0)
    discount_minor: int = Field(0, ge=0)
    gst_rate_bps: Optional[int] = Field(None, ge=0, le=5000)


class RecordSaleRequest(BaseModel):
    party_id: Optional[str] = None
    account_id: Optional[str] = None
    items: list[SaleLineItemRequest] = Field(..., min_length=1)
    payment_mode: str = "upi"
    payment_status: str = "paid"
    paid_amount_minor: Optional[int] = Field(None, ge=0)
    paid_amount: Optional[float] = Field(None, ge=0)
    discount_amount_minor: Optional[int] = Field(None, ge=0)
    discount_amount: Optional[float] = Field(None, ge=0)
    create_invoice: bool = False
    supply_type: str = "intra_state"
    sold_at: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=255)


class ReverseSaleRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=255)


class PartyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    party_type: str
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=100)
    gstin: Optional[str] = Field(None, max_length=20)
    address: Optional[str] = Field(None, max_length=255)


class PartyUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=100)
    gstin: Optional[str] = Field(None, max_length=20)
    address: Optional[str] = Field(None, max_length=255)


class InvoiceLineItemRequest(BaseModel):
    inventory_item_id: Optional[str] = None
    description: str = Field(..., min_length=1, max_length=255)
    quantity: int = Field(1, gt=0)
    unit_price_minor: Optional[int] = Field(None, ge=0)
    unit_price: Optional[float] = Field(None, ge=0)
    discount_minor: int = Field(0, ge=0)
    gst_rate_bps: Optional[int] = Field(None, ge=0, le=5000)


class CreateInvoiceRequest(BaseModel):
    party_id: Optional[str] = None
    party_name: Optional[str] = None
    party_type: Optional[str] = None
    gstin: Optional[str] = None
    invoice_number: str = Field(..., min_length=1, max_length=50)
    invoice_type: str = "receivable"
    items: Optional[list[InvoiceLineItemRequest]] = None
    subtotal_minor: Optional[int] = Field(None, ge=0)
    amount: Optional[float] = Field(None, ge=0)
    discount_amount_minor: Optional[int] = Field(None, ge=0)
    gst_rate_bps: Optional[int] = Field(None, ge=0, le=5000)
    tax_rate_pct: Optional[float] = Field(None, ge=0, le=50)
    supply_type: str = "intra_state"
    due_date: str
    status: str = "issued"
    notes: Optional[str] = Field(None, max_length=255)


class InvoiceStatusRequest(BaseModel):
    status: str


class InvoicePaymentRequest(BaseModel):
    amount_minor: Optional[int] = Field(None, gt=0)
    amount: Optional[float] = Field(None, gt=0)
    account_id: Optional[str] = None
    payment_mode: str = "upi"
    reference: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = Field(None, max_length=255)
    paid_at: Optional[str] = None


def _resolve_minor(minor_val: Optional[int], rupee_val: Optional[float], *, default: Optional[int] = None) -> Optional[int]:
    if minor_val is not None:
        return int(minor_val)
    if rupee_val is not None:
        return rupees_to_paise(rupee_val)
    return default


# ==============================================================================
# DASHBOARD, P&L, CASH FLOW & INTELLIGENCE (MODULES 5-8)
# ==============================================================================


@router.get("/overview")
async def get_business_overview(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await compute_business_dashboard(db, ctx.workspace.id, business_name=ctx.workspace.name)


@router.get("/profit-loss")
async def get_business_pnl(
    period_days: int = Query(30, ge=1, le=365),
    basis: str = Query("accrual"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await compute_business_pnl(db, ctx.workspace.id, period_days=period_days, basis_mode=basis)


@router.get("/cashflow-projection")
async def get_business_cashflow_projection(
    period_days: int = Query(30, ge=1, le=365),
    reserve_threshold_minor: Optional[int] = Query(None, ge=0),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    kwargs: dict[str, Any] = {"period_days": period_days}
    if reserve_threshold_minor is not None:
        kwargs["reserve_threshold_minor"] = reserve_threshold_minor
    return await compute_business_cash_flow(db, ctx.workspace.id, **kwargs)


@router.get("/intelligence")
async def get_business_intelligence(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await compute_business_intelligence(db, ctx.workspace.id)


# ==============================================================================
# INVENTORY MANAGEMENT (MODULE 2)
# ==============================================================================


@router.get("/inventory")
async def get_inventory_items(
    search: Optional[str] = Query(None),
    stock_filter: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await list_inventory_items(
        db,
        ctx.workspace.id,
        search=search,
        stock_filter=stock_filter,
        include_inactive=include_inactive,
    )


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
async def create_inventory_sku(
    req: InventoryCreateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    unit_cost_minor = _resolve_minor(req.unit_cost_minor, req.unit_cost, default=0)
    selling_price_minor = _resolve_minor(req.selling_price_minor, req.selling_price, default=0)
    try:
        return await create_inventory_item(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            sku=req.sku,
            name=req.name,
            description=req.description,
            unit=req.unit,
            unit_cost_minor=unit_cost_minor or 0,
            selling_price_minor=selling_price_minor or 0,
            gst_rate_bps=req.gst_rate_bps,
            quantity_on_hand=req.quantity_on_hand,
            reorder_level=req.reorder_level,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.get("/inventory/movements")
async def get_inventory_movements(
    item_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return {"movements": await list_inventory_movements(db, ctx.workspace.id, item_id=item_id, limit=limit)}


@router.patch("/inventory/{item_id}")
async def patch_inventory_item(
    item_id: str,
    req: InventoryUpdateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    unit_cost_minor = _resolve_minor(req.unit_cost_minor, req.unit_cost)
    selling_price_minor = _resolve_minor(req.selling_price_minor, req.selling_price)
    try:
        return await update_inventory_item(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            item_id=item_id,
            name=req.name,
            description=req.description,
            unit=req.unit,
            unit_cost_minor=unit_cost_minor,
            selling_price_minor=selling_price_minor,
            gst_rate_bps=req.gst_rate_bps,
            reorder_level=req.reorder_level,
            is_active=req.is_active,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.post("/inventory/{item_id}/adjust")
async def post_inventory_stock_adjustment(
    item_id: str,
    req: StockAdjustRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await adjust_inventory_stock(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            item_id=item_id,
            quantity_delta=req.quantity_delta,
            movement_type=req.movement_type,
            unit_cost_minor=req.unit_cost_minor,
            notes=req.notes,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


# ==============================================================================
# BUSINESS SALES MANAGEMENT (MODULE 1)
# ==============================================================================


@router.get("/sales")
async def get_business_sales(
    payment_status: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    party_id: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    try:
        s_dt = parse_iso_dt(start_date) if start_date else None
        e_dt = parse_iso_dt(end_date) if end_date else None
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)
    sales = await list_sales(
        db,
        ctx.workspace.id,
        payment_status=payment_status,
        status_filter=status_filter,
        party_id=party_id,
        start_date=s_dt,
        end_date=e_dt,
        search=search,
    )
    return {"sales": sales}


@router.get("/sales/report")
async def get_business_sales_report(
    granularity: str = Query("daily"),
    days: int = Query(30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    try:
        return await get_sales_report(db, ctx.workspace.id, granularity=granularity, days=days)
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.post("/sales", status_code=status.HTTP_201_CREATED)
async def create_business_sale(
    req: RecordSaleRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        parsed_items = []
        for it in req.items:
            parsed_items.append(
                {
                    "inventory_item_id": it.inventory_item_id,
                    "item_name": it.item_name,
                    "sku": it.sku,
                    "quantity": it.quantity,
                    "unit_price_minor": _resolve_minor(it.unit_price_minor, it.unit_price),
                    "unit_cost_minor": it.unit_cost_minor,
                    "discount_minor": it.discount_minor,
                    "gst_rate_bps": it.gst_rate_bps,
                }
            )
        sold_dt = parse_iso_dt(req.sold_at) if req.sold_at else None
        status_code, body, replayed = await record_business_sale(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            items=parsed_items,
            party_id=req.party_id,
            account_id=req.account_id,
            payment_mode=req.payment_mode,
            payment_status=req.payment_status,
            paid_amount_minor=_resolve_minor(req.paid_amount_minor, req.paid_amount),
            discount_amount_minor=_resolve_minor(req.discount_amount_minor, req.discount_amount, default=0) or 0,
            create_invoice=req.create_invoice,
            supply_type=req.supply_type,
            sold_at=sold_dt,
            notes=req.notes,
            idempotency_key=idempotency_key,
        )
        headers = {"X-Idempotency-Replayed": "true"} if replayed else {}
        return JSONResponse(status_code=status_code, content=body, headers=headers)
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.get("/sales/{sale_id}")
async def get_business_sale_detail(
    sale_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    try:
        return {"sale": await get_sale_detail(db, ctx.workspace.id, sale_id)}
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.post("/sales/{sale_id}/reverse")
async def post_reverse_business_sale(
    sale_id: str,
    req: ReverseSaleRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await reverse_business_sale(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            sale_id=sale_id,
            reason=req.reason,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


# ==============================================================================
# INVOICING, PAYMENTS, AGING & GST CSV (MODULE 3)
# ==============================================================================


@router.get("/invoices")
async def list_business_invoices(
    invoice_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    party_id: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await list_invoices(
        db,
        ctx.workspace.id,
        invoice_type=invoice_type,
        status_filter=status_filter,
        party_id=party_id,
        search=search,
    )


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
async def create_business_invoice(
    req: CreateInvoiceRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        due_dt = parse_iso_dt(req.due_date)
        gst_bps = (
            req.gst_rate_bps
            if req.gst_rate_bps is not None
            else (rupees_to_paise(req.tax_rate_pct) if req.tax_rate_pct is not None else 1800)
        )
        parsed_items = None
        if req.items:
            parsed_items = [
                {
                    "inventory_item_id": it.inventory_item_id,
                    "description": it.description,
                    "quantity": it.quantity,
                    "unit_price_minor": _resolve_minor(it.unit_price_minor, it.unit_price, default=0),
                    "discount_minor": it.discount_minor,
                    "gst_rate_bps": it.gst_rate_bps,
                }
                for it in req.items
            ]
        status_code, body, replayed = await create_invoice(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            invoice_number=req.invoice_number,
            invoice_type=req.invoice_type,
            due_date=due_dt,
            party_id=req.party_id,
            party_name=req.party_name,
            party_type=req.party_type,
            gstin=req.gstin,
            items=parsed_items,
            subtotal_minor=_resolve_minor(req.subtotal_minor, req.amount),
            discount_amount_minor=req.discount_amount_minor or 0,
            gst_rate_bps=gst_bps,
            supply_type=req.supply_type,
            status=req.status,
            notes=req.notes,
            idempotency_key=idempotency_key,
        )
        headers = {"X-Idempotency-Replayed": "true"} if replayed else {}
        return JSONResponse(status_code=status_code, content=body, headers=headers)
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.get("/invoices/{invoice_id}")
async def get_business_invoice_detail(
    invoice_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    try:
        return {"invoice": await get_invoice_detail(db, ctx.workspace.id, invoice_id)}
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.patch("/invoices/{invoice_id}/status")
async def patch_business_invoice_status(
    invoice_id: str,
    req: InvoiceStatusRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await update_invoice_status(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            invoice_id=invoice_id,
            new_status=req.status,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.post("/invoices/{invoice_id}/payments")
async def post_invoice_payment(
    invoice_id: str,
    req: InvoicePaymentRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    amt_minor = _resolve_minor(req.amount_minor, req.amount)
    if not amt_minor or amt_minor <= 0:
        raise HTTPException(status_code=422, detail="Payment amount_minor or amount must be positive.")
    try:
        paid_dt = parse_iso_dt(req.paid_at) if req.paid_at else None
        status_code, body, replayed = await record_invoice_payment(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            invoice_id=invoice_id,
            amount_minor=amt_minor,
            account_id=req.account_id,
            payment_mode=req.payment_mode,
            reference=req.reference,
            notes=req.notes,
            paid_at=paid_dt,
            idempotency_key=idempotency_key,
        )
        headers = {"X-Idempotency-Replayed": "true"} if replayed else {}
        return JSONResponse(status_code=status_code, content=body, headers=headers)
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.get("/aging-report")
async def get_business_aging_report(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return await get_aging_report(db, ctx.workspace.id)


@router.get("/export-gst-csv")
async def export_gst_csv(
    period: str = Query("Current"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "GSTIN of Recipient",
            "Receiver Name",
            "Invoice Number",
            "Invoice Date",
            "Invoice Value",
            "Taxable Value",
            "IGST",
            "CGST",
            "SGST",
        ]
    )
    for row in await export_gst_csv_rows(db, ctx.workspace.id):
        writer.writerow(row)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=gst_sales_export_{period}.csv"},
    )


# ==============================================================================
# CUSTOMER & SUPPLIER PARTIES (MODULE 4)
# ==============================================================================


@router.get("/parties")
async def get_business_parties(
    party_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    include_archived: bool = Query(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    return {
        "parties": await list_parties(
            db,
            ctx.workspace.id,
            party_type=party_type,
            search=search,
            include_archived=include_archived,
        )
    }


@router.post("/parties", status_code=status.HTTP_201_CREATED)
async def create_business_party(
    req: PartyCreateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await create_party(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            name=req.name,
            party_type=req.party_type,
            phone=req.phone,
            email=req.email,
            gstin=req.gstin,
            address=req.address,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.patch("/parties/{party_id}")
async def patch_business_party(
    party_id: str,
    req: PartyUpdateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await update_party(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            party_id=party_id,
            name=req.name,
            phone=req.phone,
            email=req.email,
            gstin=req.gstin,
            address=req.address,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.post("/parties/{party_id}/archive")
async def post_archive_business_party(
    party_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_writer(ctx)
    try:
        return await archive_party(
            db,
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            party_id=party_id,
        )
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)


@router.get("/parties/{party_id}/ledger")
async def get_business_party_ledger(
    party_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    _require_business_workspace(ctx)
    try:
        return await get_party_ledger(db, ctx.workspace.id, party_id)
    except LedgerServiceError as exc:
        raise _handle_erp_error(exc)
