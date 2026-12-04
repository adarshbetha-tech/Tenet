import csv
import io
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import apply_bps, paise_to_rupees, rupees_to_paise

router = APIRouter(prefix="/business", tags=["Small Business Module"])


class CreateInvoiceRequest(BaseModel):
    party_name: str
    party_type: str
    gstin: Optional[str] = None
    invoice_number: str
    invoice_type: str
    amount: float
    tax_rate_pct: float = 18.0
    due_date: str
    notes: Optional[str] = None


def _require_business_workspace(ctx: WorkspaceContext) -> None:
    if ctx.workspace.workspace_type != "business":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: endpoint requires an authorized business workspace",
        )


@router.get("/overview")
async def get_business_overview(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _require_business_workspace(ctx)
    return {
        "workspace_id": ctx.workspace.id,
        "business_name": ctx.workspace.name,
        "kpis": {
            "monthly_sales_minor": 0,
            "monthly_expenses_minor": 0,
            "net_profit_minor": 0,
            "pending_receivables_minor": 0,
            "pending_payables_minor": 0,
        },
        "note": "Persistent Business Sales/Inventory/P&L API implementation scheduled in T5.1.",
    }


@router.get("/invoices")
async def list_business_invoices(
    invoice_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _require_business_workspace(ctx)
    return []


@router.post("/invoices")
async def create_invoice(
    req: CreateInvoiceRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _require_business_workspace(ctx)
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create invoices")

    subtotal_minor = rupees_to_paise(req.amount)
    gst_bps = rupees_to_paise(req.tax_rate_pct)
    tax_minor = apply_bps(subtotal_minor, gst_bps)
    total_minor = subtotal_minor + tax_minor
    return {
        "success": True,
        "invoice_id": f"inv_{int(datetime.now(timezone.utc).timestamp())}",
        "invoice_number": req.invoice_number,
        "subtotal_minor": subtotal_minor,
        "tax_amount_minor": tax_minor,
        "total_amount_minor": total_minor,
        "taxable_value": paise_to_rupees(subtotal_minor),
        "tax_amount": paise_to_rupees(tax_minor),
        "total_amount": paise_to_rupees(total_minor),
    }


@router.get("/aging-report")
async def get_aging_report(ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    _require_business_workspace(ctx)
    return {"receivables_aging": [], "payables_aging": []}


@router.get("/cashflow-projection")
async def get_business_cashflow_projection(ctx: WorkspaceContext = Depends(get_active_workspace_context)):
    _require_business_workspace(ctx)
    return []


@router.get("/export-gst-csv")
async def export_gst_csv(
    period: str = Query("Current"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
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
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=gst_sales_export_{period}.csv"},
    )
