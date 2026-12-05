from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees
from app.db.session import get_db
from app.services.intelligence.analytics_service import (
    as_utc,
    compute_workspace_analytics,
    load_settled_workspace_transactions,
    shift_month_start,
)
from app.services.intelligence.forecast_service import compute_workspace_forecast
from app.services.intelligence.recommendation_service import (
    compute_financial_health_score,
    generate_workspace_recommendations,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _parse_iso_date(raw: Optional[str], *, end_of_day: bool = False) -> Optional[datetime]:
    if not raw:
        return None
    cleaned = raw.strip()
    try:
        if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
            dt = datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if end_of_day:
                return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return as_utc(dt)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid date parameter '{raw}'.") from exc


@router.get("/analytics")
async def get_financial_analytics(
    period: Literal["daily", "weekly", "monthly", "yearly"] = Query("monthly"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    s_dt = _parse_iso_date(start_date, end_of_day=False)
    e_dt = _parse_iso_date(end_date, end_of_day=True)
    return await compute_workspace_analytics(
        db,
        ctx.workspace.id,
        period=period,
        start_date=s_dt,
        end_date=e_dt,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )


@router.get("/summary")
async def get_dashboard_summary(
    days: int = Query(30, ge=1, le=365),
    period: Optional[Literal["daily", "weekly", "monthly", "yearly"]] = Query(None),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    eff_period = period or ("daily" if days == 1 else ("weekly" if days == 7 else ("yearly" if days >= 360 else "monthly")))
    analytics = await compute_workspace_analytics(
        db,
        ctx.workspace.id,
        period=eff_period,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )
    forecast = await compute_workspace_forecast(db, ctx.workspace.id)

    month_end_minor = int(forecast.get("month_end_balance_minor", analytics["current_liquid_balance_minor"]))
    series = analytics["line_series"]

    return {
        "workspace_id": ctx.workspace.id,
        "workspace_type": ctx.workspace.workspace_type,
        "period": analytics["period"],
        "period_days": analytics["period_days"],
        "kpis": {
            "total_income_minor": analytics["total_income_minor"],
            "total_expense_minor": analytics["total_expenses_minor"],
            "net_savings_minor": analytics["savings_amount_minor"],
            "net_cash_flow_minor": analytics["net_cash_flow_minor"],
            "current_liquid_balance_minor": analytics["current_liquid_balance_minor"],
            "month_end_forecast_minor": month_end_minor,
            "daily_burn_rate_minor": analytics["average_daily_expenditure_minor"],
            "monthly_expenditure_minor": analytics["monthly_expenditure_minor"],
            "total_income": analytics["total_income"],
            "total_expense": analytics["total_expenses"],
            "net_savings": analytics["savings_amount"],
            "net_cash_flow": analytics["net_cash_flow"],
            "savings_rate_pct": analytics["savings_rate_pct"],
            "current_liquid_balance": analytics["current_liquid_balance"],
            "month_end_forecast": paise_to_rupees(month_end_minor),
            "daily_burn_rate": analytics["average_daily_expenditure"],
            "monthly_expenditure": analytics["monthly_expenditure"],
        },
        "month_over_month": analytics["month_over_month"],
        "recurring_vs_discretionary": analytics["recurring_vs_discretionary"],
        "highest_spending_categories": analytics["highest_spending_categories"],
        "trends": {
            "line_series": series,
            "income_sparkline": [p["income"] for p in series[-7:]],
            "expense_sparkline": [p["expense"] for p in series[-7:]],
            "savings_sparkline": [p["savings"] for p in series[-7:]],
        },
    }


@router.get("/where-money-went")
async def get_spending_breakdown(
    days: int = Query(30, ge=1, le=365),
    period: Optional[Literal["daily", "weekly", "monthly", "yearly"]] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    eff_period = period or ("daily" if days == 1 else ("weekly" if days == 7 else ("yearly" if days >= 360 else "monthly")))
    s_dt = _parse_iso_date(start_date, end_of_day=False)
    e_dt = _parse_iso_date(end_date, end_of_day=True)
    analytics = await compute_workspace_analytics(
        db,
        ctx.workspace.id,
        period=eff_period,
        start_date=s_dt,
        end_date=e_dt,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )
    return {
        "total_spent_minor": analytics["total_expenses_minor"],
        "total_spent": analytics["total_expenses"],
        "categories": analytics["category_breakdown"],
        "highest_spending_categories": analytics["highest_spending_categories"],
        "top_merchants": analytics["top_merchants"],
        "line_series": analytics["line_series"],
    }


@router.get("/income-vs-expense")
async def get_income_vs_expense_chart(
    months: int = Query(6, ge=1, le=12),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    month_data = []
    for i in range(months - 1, -1, -1):
        m_dt = shift_month_start(now.year, now.month, -i)
        month_data.append(
            {
                "year": m_dt.year,
                "month": m_dt.month,
                "label": m_dt.strftime("%b %Y"),
                "income_minor": 0,
                "expense_minor": 0,
            }
        )

    earliest_date = datetime(month_data[0]["year"], month_data[0]["month"], 1, tzinfo=timezone.utc)
    transactions, _, _ = await load_settled_workspace_transactions(
        db,
        ctx.workspace.id,
        start_date=earliest_date,
        end_date=now,
        ownership_type=ownership_type,
        data_scope=data_scope,
    )

    bucket_map = {(e["year"], e["month"]): e for e in month_data}
    for t in transactions:
        dt = as_utc(t.date)
        entry = bucket_map.get((dt.year, dt.month))
        if not entry:
            continue
        if t.direction == "credit":
            entry["income_minor"] += int(t.amount_minor)
        else:
            entry["expense_minor"] += int(t.amount_minor)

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
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    rec_data = await generate_workspace_recommendations(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )
    return rec_data["recommendations"]


@router.get("/health-score")
async def get_dashboard_health_score(
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await compute_financial_health_score(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )
