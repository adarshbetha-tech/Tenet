from typing import Any, Literal, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees
from app.db.session import get_db
from app.services.intelligence.analytics_service import (
    as_utc,
    detect_workspace_anomalies,
    load_settled_workspace_transactions,
)
from app.services.intelligence.forecast_service import compute_workspace_forecast
from app.services.intelligence.recommendation_service import (
    compute_financial_health_score,
    generate_workspace_recommendations,
)
from app.services.recurring.detector import recurring_detector

router = APIRouter(prefix="/insights", tags=["Insights & Forecast"])


@router.get("/recurring")
async def get_recurring_items(
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    transactions, _, _ = await load_settled_workspace_transactions(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )
    tx_dicts = [
        {
            "id": t.id,
            "payee_merchant": t.payee_merchant,
            "amount": paise_to_rupees(t.signed_amount_minor),
            "direction": t.direction,
            "date": as_utc(t.date).replace(tzinfo=None),
            "description": t.description or "",
        }
        for t in transactions
    ]
    return recurring_detector.detect_recurring_patterns(tx_dicts)


@router.get("/forecast")
async def get_cashflow_forecast(
    what_if_spend_reduction_pct: float = Query(0.0, ge=-50.0, le=50.0),
    shortage_threshold_minor: int = Query(1000000, ge=0),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await compute_workspace_forecast(
        db,
        ctx.workspace.id,
        what_if_spend_reduction_pct=what_if_spend_reduction_pct,
        shortage_threshold_minor=shortage_threshold_minor,
    )


@router.get("/anomalies")
async def get_workspace_anomalies(
    lookback_days: int = Query(30, ge=1, le=365),
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    txs, cat_map, _ = await load_settled_workspace_transactions(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )
    items = detect_workspace_anomalies(txs, cat_map, lookback_days=lookback_days)
    return {
        "workspace_id": ctx.workspace.id,
        "lookback_days": lookback_days,
        "total": len(items),
        "items": items,
    }


@router.get("/recommendations")
@router.get("/feed")
async def get_insights_feed(
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await generate_workspace_recommendations(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )


@router.get("/health-score")
async def get_insights_health_score(
    ownership_type: Optional[Literal["all", "personal", "family", "joint"]] = Query(None),
    data_scope: Optional[Literal["all", "real", "demo"]] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await compute_financial_health_score(
        db, ctx.workspace.id, ownership_type=ownership_type, data_scope=data_scope
    )
