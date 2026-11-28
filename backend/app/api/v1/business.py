import io
import csv
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, BusinessParty, BusinessInvoice, AuditLog

router = APIRouter(prefix="/business", tags=["Small Business Module"])

class CreateInvoiceRequest(BaseModel):
    party_name: str
    party_type: str # customer, supplier
    gstin: Optional[str] = None
    invoice_number: str
    invoice_type: str # receivable, payable
    amount: float
    tax_rate_pct: float = 18.0
    due_date: str # YYYY-MM-DD
    notes: Optional[str] = None

class MarkPaidRequest(BaseModel):
    payment_method: str = "upi"

@router.get("/overview")
async def get_business_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Kirana & MSME Shop Overview:
    - Monthly Sales & Collections
    - Inventory Costs & Vendor Payouts
    - Pending Receivables (Customer Udhar)
    - Pending Payables (Supplier dues)
    """
    return {
        "business_name": "Sharma Kirana & General Store",
        "gstin": "29ABCDE1234F1Z5",
        "kpis": {
            "monthly_sales": 284500.0,
            "monthly_expenses": 192000.0,
            "net_profit": 92500.0,
            "pending_receivables": 68400.0, # Udhar from customers
            "pending_payables": 45200.0, # Due to FMCG distributors
        },
        "aging_summary": {
            "current_0_30": 48200.0,
            "overdue_31_60": 14200.0,
            "critical_60_plus": 6000.0,
        },
    }

@router.get("/invoices")
async def list_business_invoices(
    invoice_type: Optional[str] = Query(None), # receivable, payable
    status: Optional[str] = Query(None), # pending, paid, overdue
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List sales and purchase invoices with aging status
    """
    invoices = [
        {
            "id": "inv_01",
            "invoice_number": "INV-2026-110",
            "party_name": "Metro Cash & Carry (Wholesale)",
            "party_type": "supplier",
            "invoice_type": "payable",
            "amount": 25000.0,
            "tax_amount": 4500.0,
            "total_amount": 29500.0,
            "due_date": "2026-12-05",
            "status": "pending",
            "aging_days": 7,
            "notes": "Bulk pulses, edible oil, and spices restock",
        },
        {
            "id": "inv_02",
            "invoice_number": "INV-2026-108",
            "party_name": "Hotel Shanti Sagar (Customer)",
            "party_type": "customer",
            "invoice_type": "receivable",
            "amount": 32000.0,
            "tax_amount": 5760.0,
            "total_amount": 37760.0,
            "due_date": "2026-11-20",
            "status": "overdue",
            "aging_days": 38,
            "notes": "Dairy and morning provisions weekly credit",
        },
        {
            "id": "inv_03",
            "invoice_number": "INV-2026-104",
            "party_name": "Hindustan Unilever Distributor",
            "party_type": "supplier",
            "invoice_type": "payable",
            "amount": 18000.0,
            "tax_amount": 3240.0,
            "total_amount": 21240.0,
            "due_date": "2026-11-15",
            "status": "paid",
            "aging_days": 0,
            "notes": "Soaps and detergents delivery",
        },
        {
            "id": "inv_04",
            "invoice_number": "INV-2026-099",
            "party_name": "Ramesh Kumar (Monthly Udhar)",
            "party_type": "customer",
            "invoice_type": "receivable",
            "amount": 4500.0,
            "tax_amount": 0.0,
            "total_amount": 4500.0,
            "due_date": "2026-10-15",
            "status": "overdue",
            "aging_days": 74,
            "notes": "Customer ledger account credit",
        },
    ]

    if invoice_type:
        invoices = [i for i in invoices if i["invoice_type"] == invoice_type]
    if status:
        invoices = [i for i in invoices if i["status"] == status]

    return invoices

@router.post("/invoices")
async def create_invoice(
    req: CreateInvoiceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Creates a new sales or vendor invoice with GST calculation"""
    tax_amt = round(req.amount * (req.tax_rate_pct / 100.0), 2)
    total_amt = round(req.amount + tax_amt, 2)

    return {
        "success": True,
        "invoice_id": f"inv_{int(datetime.utcnow().timestamp())}",
        "invoice_number": req.invoice_number,
        "taxable_value": req.amount,
        "tax_amount": tax_amt,
        "total_amount": total_amt,
        "message": f"Invoice {req.invoice_number} created successfully.",
    }

@router.get("/aging-report")
async def get_aging_report(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Overdue Aging Report grouped into 0-30, 31-60, and 60+ days brackets
    """
    return {
        "receivables_aging": [
            {"bracket": "0 - 30 Days (Current)", "amount": 48200.0, "invoice_count": 6, "status": "safe"},
            {"bracket": "31 - 60 Days (Overdue)", "amount": 14200.0, "invoice_count": 2, "status": "warning"},
            {"bracket": "60+ Days (Critical)", "amount": 6000.0, "invoice_count": 1, "status": "danger"},
        ],
        "payables_aging": [
            {"bracket": "0 - 30 Days (Current)", "amount": 29500.0, "invoice_count": 3, "status": "safe"},
            {"bracket": "31 - 60 Days (Overdue)", "amount": 12500.0, "invoice_count": 1, "status": "warning"},
            {"bracket": "60+ Days (Critical)", "amount": 3200.0, "invoice_count": 1, "status": "danger"},
        ],
    }

@router.get("/cashflow-projection")
async def get_business_cashflow_projection(
    current_user: User = Depends(get_current_user),
):
    """
    Cash-flow forecast for small business across 30, 60, and 90-day horizons
    """
    return [
        {
            "horizon": "Next 30 Days",
            "projected_inflow": 284500.0,
            "projected_outflow": 192000.0,
            "net_cashflow": 92500.0,
            "status": "Healthy Surplus",
        },
        {
            "horizon": "Next 60 Days",
            "projected_inflow": 570000.0,
            "projected_outflow": 388000.0,
            "net_cashflow": 182000.0,
            "status": "Healthy Surplus",
        },
        {
            "horizon": "Next 90 Days",
            "projected_inflow": 860000.0,
            "projected_outflow": 590000.0,
            "net_cashflow": 270000.0,
            "status": "Healthy Surplus",
        },
    ]

@router.get("/export-gst-csv")
async def export_gst_csv(
    period: str = Query("Nov-2026"),
    current_user: User = Depends(get_current_user),
):
    """
    Exports GST-Ready CSV for GSTR-1 / GSTR-3B filing assistance
    """
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "GSTIN of Recipient",
        "Receiver Name",
        "Invoice Number",
        "Invoice Date",
        "Invoice Value",
        "Place of Supply",
        "Reverse Charge",
        "Invoice Type",
        "Rate (%)",
        "Taxable Value",
        "Integrated Tax (IGST)",
        "Central Tax (CGST)",
        "State/UT Tax (SGST)",
        "Cess Amount",
    ])

    sample_rows = [
        ["29ABCDE1234F1Z5", "Hotel Shanti Sagar", "INV-2026-108", "20/11/2026", "37760.00", "29-Karnataka", "N", "Regular", "18", "32000.00", "0.00", "2880.00", "2880.00", "0.00"],
        ["29AABCS1429B1Z1", "Sharma Caterers", "INV-2026-112", "25/11/2026", "14160.00", "29-Karnataka", "N", "Regular", "18", "12000.00", "0.00", "1080.00", "1080.00", "0.00"],
    ]

    for row in sample_rows:
        writer.writerow(row)

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=gst_sales_export_{period}.csv"},
    )
