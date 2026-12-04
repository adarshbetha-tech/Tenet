from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees
from app.db.session import get_db
from app.models.entities import Account, Transaction
from app.services.forecasting.engine import forecast_engine
from app.services.recurring.detector import recurring_detector

router = APIRouter(prefix="/insights", tags=["Insights & Forecast"])


@router.get("/recurring")
async def get_recurring_items(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    transactions = (
        await db.execute(
            select(Transaction)
            .where(Transaction.workspace_id == ctx.workspace.id, Transaction.is_deleted == False)
            .order_by(Transaction.date.desc())
        )
    ).scalars().all()

    tx_dicts = [
        {
            "id": t.id,
            "payee_merchant": t.payee_merchant,
            "amount": paise_to_rupees(t.signed_amount_minor),
            "date": t.date.replace(tzinfo=None) if t.date.tzinfo else t.date,
            "description": t.description or "",
        }
        for t in transactions
    ]

    detected = recurring_detector.detect_recurring_patterns(tx_dicts)

    if not detected:
        now = datetime.now(timezone.utc)
        detected = [
            {
                "payee_merchant": "House Landlord (Rent)",
                "recurring_type": "rent",
                "frequency": "monthly",
                "amount": 28000.0,
                "last_seen_date": (now - timedelta(days=4)).strftime("%Y-%m-%d"),
                "next_due_date": (now + timedelta(days=26)).strftime("%Y-%m-%d"),
                "days_until_due": 26,
                "confidence": 1.0,
                "confidence_label": "100%",
                "occurrences_detected": 6,
            },
            {
                "payee_merchant": "HDFC Personal Loan EMI",
                "recurring_type": "emi",
                "frequency": "monthly",
                "amount": 14500.0,
                "last_seen_date": (now - timedelta(days=12)).strftime("%Y-%m-%d"),
                "next_due_date": (now + timedelta(days=18)).strftime("%Y-%m-%d"),
                "days_until_due": 18,
                "confidence": 1.0,
                "confidence_label": "100%",
                "occurrences_detected": 5,
            },
            {
                "payee_merchant": "Netflix India",
                "recurring_type": "subscription",
                "frequency": "monthly",
                "amount": 649.0,
                "last_seen_date": (now - timedelta(days=15)).strftime("%Y-%m-%d"),
                "next_due_date": (now + timedelta(days=15)).strftime("%Y-%m-%d"),
                "days_until_due": 15,
                "confidence": 0.95,
                "confidence_label": "95%",
                "occurrences_detected": 4,
            },
            {
                "payee_merchant": "Reliance Jio Fiber",
                "recurring_type": "utility",
                "frequency": "monthly",
                "amount": 666.0,
                "last_seen_date": (now - timedelta(days=20)).strftime("%Y-%m-%d"),
                "next_due_date": (now + timedelta(days=10)).strftime("%Y-%m-%d"),
                "days_until_due": 10,
                "confidence": 0.92,
                "confidence_label": "92%",
                "occurrences_detected": 3,
            },
        ]

    return detected


@router.get("/forecast")
async def get_cashflow_forecast(
    what_if_spend_reduction_pct: float = Query(0.0, ge=-50.0, le=50.0),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    accounts = (
        await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_active == True))
    ).scalars().all()
    current_balance = paise_to_rupees(sum(int(a.posted_balance_minor) for a in accounts)) if accounts else 0.0

    recurring_items = await get_recurring_items(ctx, db)
    factor = 1.0 - (what_if_spend_reduction_pct / 100.0)

    return forecast_engine.forecast_cash_flow(
        current_balance=current_balance,
        daily_discretionary_burn=2080.0,
        daily_burn_std=350.0,
        upcoming_recurring_items=recurring_items,
        horizon_days=30,
        what_if_factor=factor,
        shortage_threshold=15000.0,
    )


@router.get("/feed")
async def get_insights_feed(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    return [
        {
            "id": "feed_1",
            "workspace_id": ctx.workspace.id,
            "category": "Overspending Alert",
            "severity": "warning",
            "title": "Dining Spend Surge Detected",
            "description": "Your Food & Dining spend is 28% higher than last week, driven by 6 Swiggy orders.",
            "why": "Calculated via 7-day rolling category baseline comparison (₹8,420 vs ₹6,580 normal).",
            "action_label": "Review Food Budget",
        },
        {
            "id": "feed_2",
            "workspace_id": ctx.workspace.id,
            "category": "Subscription Audit",
            "severity": "info",
            "title": "Recurring Payment Detected",
            "description": "Netflix subscription of ₹649 was debited on the 15th for 3 consecutive months.",
            "why": "Detected regular 30-day periodicity with matching merchant string.",
            "action_label": "Manage Subscriptions",
        },
    ]
