from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import Budget, Category, Goal, Transaction

router = APIRouter(prefix="/budgets", tags=["Budgets & Goals"])


class SetBudgetRequest(BaseModel):
    category_id: str
    monthly_limit: float
    alert_threshold_80: bool = True
    alert_threshold_100: bool = True


class CreateGoalRequest(BaseModel):
    name: str
    target_amount: float
    current_amount: Optional[float] = 0.0
    target_date: str
    color: Optional[str] = "#10B981"
    icon: Optional[str] = "target"


class ContributeGoalRequest(BaseModel):
    amount: float


@router.get("/")
async def list_category_budgets(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    first_of_month = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

    categories = (
        await db.execute(
            select(Category).where(
                Category.is_income == False,
                (Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id),
            )
        )
    ).scalars().all()

    user_budgets = {
        b.category_id: b
        for b in (
            await db.execute(select(Budget).where(Budget.workspace_id == ctx.workspace.id))
        )
        .scalars()
        .all()
    }

    tx_res = await db.execute(
        select(
            Transaction.category_id,
            func.sum(Transaction.amount_minor).label("total_spent_minor"),
        )
        .where(
            Transaction.workspace_id == ctx.workspace.id,
            Transaction.date >= first_of_month,
            Transaction.direction == "debit",
            Transaction.is_deleted == False,
        )
        .group_by(Transaction.category_id)
    )
    spend_map = {row.category_id: int(row.total_spent_minor or 0) for row in tx_res.all()}

    items = []
    total_budgeted_minor = 0
    total_spent_minor = 0

    for cat in categories:
        user_b = user_budgets.get(cat.id)
        limit_minor = user_b.monthly_limit_minor if user_b else cat.monthly_budget_minor
        spent_minor = spend_map.get(cat.id, 0)

        total_budgeted_minor += limit_minor
        total_spent_minor += spent_minor

        percentage = (spent_minor / limit_minor * 100) if limit_minor > 0 else 0.0
        status_label = "normal"
        if percentage >= 100:
            status_label = "over_budget"
        elif percentage >= 80:
            status_label = "warning_80"

        items.append(
            {
                "category_id": cat.id,
                "category_name": cat.name,
                "slug": cat.slug,
                "icon": cat.icon,
                "color": cat.color,
                "monthly_limit_minor": limit_minor,
                "current_spent_minor": spent_minor,
                "monthly_limit": paise_to_rupees(limit_minor),
                "current_spent": paise_to_rupees(spent_minor),
                "remaining": paise_to_rupees(max(0, limit_minor - spent_minor)),
                "percentage_used": round(percentage, 1),
                "status": status_label,
                "alert_80": user_b.alert_threshold_80 if user_b else True,
                "alert_100": user_b.alert_threshold_100 if user_b else True,
            }
        )

    return {
        "items": items,
        "summary": {
            "total_budgeted_minor": total_budgeted_minor,
            "total_spent_minor": total_spent_minor,
            "total_budgeted": paise_to_rupees(total_budgeted_minor),
            "total_spent": paise_to_rupees(total_spent_minor),
            "total_remaining": paise_to_rupees(max(0, total_budgeted_minor - total_spent_minor)),
            "overall_percentage": round((total_spent_minor / total_budgeted_minor * 100), 1)
            if total_budgeted_minor > 0
            else 0,
        },
    }


@router.post("/")
async def set_category_budget(
    req: SetBudgetRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot update budgets")

    limit_minor = rupees_to_paise(req.monthly_limit)
    if limit_minor < 0:
        raise HTTPException(status_code=422, detail="Budget limit cannot be negative")

    existing_res = await db.execute(
        select(Budget).where(
            Budget.workspace_id == ctx.workspace.id,
            Budget.category_id == req.category_id,
        )
    )
    b = existing_res.scalars().first()
    if b:
        b.monthly_limit_minor = limit_minor
        b.alert_threshold_80 = req.alert_threshold_80
        b.alert_threshold_100 = req.alert_threshold_100
    else:
        db.add(
            Budget(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                category_id=req.category_id,
                monthly_limit_minor=limit_minor,
                alert_threshold_80=req.alert_threshold_80,
                alert_threshold_100=req.alert_threshold_100,
            )
        )

    await db.commit()
    return {"success": True, "message": "Budget limit updated successfully", "monthly_limit_minor": limit_minor}


@router.get("/suggestions")
async def get_adaptive_budget_suggestions(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    ninety_days_ago = datetime.now(timezone.utc) - timedelta(days=90)
    transactions = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.date >= ninety_days_ago,
                Transaction.direction == "debit",
                Transaction.is_deleted == False,
            )
        )
    ).scalars().all()

    cat_map = {
        c.id: c.name
        for c in (
            await db.execute(
                select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
            )
        )
        .scalars()
        .all()
    }

    cat_totals_minor: dict[str, int] = {}
    for t in transactions:
        c_name = cat_map.get(t.category_id, "Other")
        cat_totals_minor[c_name] = cat_totals_minor.get(c_name, 0) + int(t.amount_minor)

    suggestions = []
    for name, three_month_minor in cat_totals_minor.items():
        monthly_avg_minor = three_month_minor // 3
        suggested_minor = ((monthly_avg_minor * 110) // 100)
        suggestions.append(
            {
                "category_name": name,
                "monthly_average_spent": paise_to_rupees(monthly_avg_minor),
                "suggested_budget": round(paise_to_rupees(suggested_minor), -2),
                "suggested_budget_minor": suggested_minor,
                "buffer_rationale": "Calculated from your 90-day spending baseline with a 10% emergency buffer.",
            }
        )

    return suggestions


@router.get("/goals")
async def list_savings_goals(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    goals = (
        await db.execute(
            select(Goal).where(Goal.workspace_id == ctx.workspace.id).order_by(Goal.target_date.asc())
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    items = []

    for g in goals:
        progress_pct = (g.current_amount_minor / g.target_amount_minor * 100) if g.target_amount_minor > 0 else 0.0
        remaining_minor = max(0, g.target_amount_minor - g.current_amount_minor)
        t_date = g.target_date if g.target_date.tzinfo else g.target_date.replace(tzinfo=timezone.utc)
        days_left = max(1, (t_date - now).days)
        months_left = max(1.0, days_left / 30.4)
        monthly_needed = round(paise_to_rupees(remaining_minor) / months_left, 2) if remaining_minor > 0 else 0.0

        items.append(
            {
                "id": g.id,
                "workspace_id": g.workspace_id,
                "name": g.name,
                "target_amount_minor": g.target_amount_minor,
                "current_amount_minor": g.current_amount_minor,
                "target_amount": paise_to_rupees(g.target_amount_minor),
                "current_amount": paise_to_rupees(g.current_amount_minor),
                "remaining_amount": paise_to_rupees(remaining_minor),
                "progress_percentage": round(min(100.0, progress_pct), 1),
                "target_date": g.target_date.strftime("%Y-%m-%d"),
                "days_remaining": days_left,
                "monthly_needed": monthly_needed,
                "color": g.color,
                "icon": g.icon,
                "is_achieved": g.is_achieved or progress_pct >= 100.0,
            }
        )

    return items


@router.post("/goals")
async def create_savings_goal(
    req: CreateGoalRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create goals")

    target_minor = rupees_to_paise(req.target_amount)
    current_minor = rupees_to_paise(req.current_amount or 0.0)
    if target_minor <= 0 or current_minor < 0:
        raise HTTPException(status_code=422, detail="Target amount must be positive and current amount non-negative")

    try:
        t_date = datetime.strptime(req.target_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        t_date = datetime.now(timezone.utc) + timedelta(days=180)

    goal = Goal(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        name=req.name.strip(),
        target_amount_minor=target_minor,
        current_amount_minor=current_minor,
        target_date=t_date,
        color=req.color or "#10B981",
        icon=req.icon or "target",
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)
    return {"success": True, "goal_id": goal.id, "target_amount_minor": goal.target_amount_minor}


@router.post("/goals/{goal_id}/contribute")
async def contribute_to_goal(
    goal_id: str,
    req: ContributeGoalRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot contribute to goals")

    goal = (
        await db.execute(
            select(Goal).where(Goal.id == goal_id, Goal.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    add_minor = abs(rupees_to_paise(req.amount))
    if add_minor <= 0:
        raise HTTPException(status_code=422, detail="Contribution must be positive")

    goal.current_amount_minor += add_minor
    if goal.current_amount_minor >= goal.target_amount_minor:
        goal.is_achieved = True

    await db.commit()
    return {
        "success": True,
        "new_balance_minor": goal.current_amount_minor,
        "new_balance": paise_to_rupees(goal.current_amount_minor),
        "is_achieved": goal.is_achieved,
    }
