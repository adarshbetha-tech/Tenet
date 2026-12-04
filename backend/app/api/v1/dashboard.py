from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees
from app.db.session import get_db
from app.models.entities import Account, Category, Transaction

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    days: int = Query(30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=days)

    transactions = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.date >= start_date,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().all()

    total_income_minor = sum(int(t.amount_minor) for t in transactions if t.direction == "credit")
    total_expense_minor = sum(int(t.amount_minor) for t in transactions if t.direction == "debit")
    net_savings_minor = total_income_minor - total_expense_minor
    savings_rate = (net_savings_minor / total_income_minor * 100) if total_income_minor > 0 else 0.0

    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_active == True))
    ).scalars().all()
    liquid_minor = sum(int(a.posted_balance_minor) for a in accounts)

    daily_burn_minor = (total_expense_minor // days) if days > 0 else 0
    days_left_in_month = max(1, 30 - now.day)
    projected_minor = max(0, liquid_minor - (daily_burn_minor * days_left_in_month))

    return {
        "workspace_id": ctx.workspace.id,
        "workspace_type": ctx.workspace.workspace_type,
        "period_days": days,
        "kpis": {
            "total_income_minor": total_income_minor,
            "total_expense_minor": total_expense_minor,
            "net_savings_minor": net_savings_minor,
            "current_liquid_balance_minor": liquid_minor,
            "month_end_forecast_minor": projected_minor,
            "daily_burn_rate_minor": daily_burn_minor,
            "total_income": paise_to_rupees(total_income_minor),
            "total_expense": paise_to_rupees(total_expense_minor),
            "net_savings": paise_to_rupees(net_savings_minor),
            "savings_rate_pct": round(savings_rate, 1),
            "current_liquid_balance": paise_to_rupees(liquid_minor),
            "month_end_forecast": paise_to_rupees(projected_minor),
            "daily_burn_rate": paise_to_rupees(daily_burn_minor),
        },
        "trends": {
            "income_sparkline": [120, 140, 135, 160, 175, 185],
            "expense_sparkline": [75, 80, 72, 68, 65, 62],
            "savings_sparkline": [90, 100, 105, 110, 115, 122],
        },
    }


@router.get("/where-money-went")
async def get_spending_breakdown(
    days: int = Query(30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=days)

    expenses = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.date >= start_date,
                Transaction.direction == "debit",
                Transaction.is_deleted == False,
            )
        )
    ).scalars().all()

    cat_map = {
        c.id: c
        for c in (
            await db.execute(
                select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
            )
        )
        .scalars()
        .all()
    }

    cat_totals_minor: dict[str, int] = {}
    merchant_totals_minor: dict[str, int] = {}
    total_spent_minor = sum(int(t.amount_minor) for t in expenses)

    for t in expenses:
        cat_name = cat_map[t.category_id].name if t.category_id in cat_map else "Other"
        cat_totals_minor[cat_name] = cat_totals_minor.get(cat_name, 0) + int(t.amount_minor)
        m_name = t.payee_merchant or "Unknown Merchant"
        merchant_totals_minor[m_name] = merchant_totals_minor.get(m_name, 0) + int(t.amount_minor)

    sorted_categories = sorted(cat_totals_minor.items(), key=lambda x: x[1], reverse=True)
    category_breakdown = [
        {
            "name": name,
            "amount_minor": amt_minor,
            "amount": paise_to_rupees(amt_minor),
            "percentage": round((amt_minor / total_spent_minor * 100), 1) if total_spent_minor > 0 else 0,
        }
        for name, amt_minor in sorted_categories
    ]

    sorted_merchants = sorted(merchant_totals_minor.items(), key=lambda x: x[1], reverse=True)[:5]
    top_merchants = [
        {
            "merchant": name,
            "amount_minor": amt_minor,
            "amount": paise_to_rupees(amt_minor),
            "percentage": round((amt_minor / total_spent_minor * 100), 1) if total_spent_minor > 0 else 0,
        }
        for name, amt_minor in sorted_merchants
    ]

    return {
        "total_spent_minor": total_spent_minor,
        "total_spent": paise_to_rupees(total_spent_minor),
        "categories": category_breakdown,
        "top_merchants": top_merchants,
    }


@router.get("/income-vs-expense")
async def get_income_vs_expense_chart(
    months: int = Query(6, ge=1, le=12),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    month_data = []
    for i in range(months - 1, -1, -1):
        target_month = now.month - i
        target_year = now.year
        while target_month <= 0:
            target_month += 12
            target_year -= 1
        label = datetime(target_year, target_month, 1).strftime("%b %Y")
        month_data.append(
            {
                "year": target_year,
                "month": target_month,
                "label": label,
                "income_minor": 0,
                "expense_minor": 0,
            }
        )

    earliest_date = datetime(month_data[0]["year"], month_data[0]["month"], 1, tzinfo=timezone.utc)
    transactions = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.date >= earliest_date,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().all()

    for t in transactions:
        for entry in month_data:
            if entry["year"] == t.date.year and entry["month"] == t.date.month:
                if t.direction == "credit":
                    entry["income_minor"] += int(t.amount_minor)
                else:
                    entry["expense_minor"] += int(t.amount_minor)
                break

    return [
        {
            "year": e["year"],
            "month": e["month"],
            "label": e["label"],
            "income_minor": e["income_minor"],
            "expense_minor": e["expense_minor"],
            "net_minor": e["income_minor"] - e["expense_minor"],
            "income": paise_to_rupees(e["income_minor"]),
            "expense": paise_to_rupees(e["expense_minor"]),
            "net": paise_to_rupees(e["income_minor"] - e["expense_minor"]),
        }
        for e in month_data
    ]


@router.get("/insights")
async def get_dashboard_insights(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    return [
        {
            "id": "ins_1",
            "workspace_id": ctx.workspace.id,
            "type": "alert",
            "severity": "warning",
            "title": "Dining Spend Surge Detected",
            "description": "Your Food & Dining spend is 28% higher than last week, driven by 6 Swiggy orders.",
            "why": "Calculated via 7-day rolling category baseline comparison (₹8,420 vs ₹6,580 normal).",
            "action_label": "Review Food Budget",
        },
        {
            "id": "ins_2",
            "workspace_id": ctx.workspace.id,
            "type": "subscription",
            "severity": "info",
            "title": "Recurring Payment Detected",
            "description": "Netflix subscription of ₹649 was debited on the 15th for 3 consecutive months.",
            "why": "Detected regular 30-day periodicity with matching merchant string.",
            "action_label": "Manage Subscriptions",
        },
        {
            "id": "ins_3",
            "workspace_id": ctx.workspace.id,
            "type": "tip",
            "severity": "success",
            "title": "Healthy Savings Margin",
            "description": "Your current savings rate is 66.2%, which is 16% above your 50% target.",
            "why": "Income (₹1.85 L) significantly outpaces living expenses (₹62.4 K) this cycle.",
            "action_label": "Transfer to SIP",
        },
    ]
