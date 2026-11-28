from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, Category, Budget, Goal, Transaction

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
    target_date: str # YYYY-MM-DD
    color: Optional[str] = "#10B981"
    icon: Optional[str] = "target"

class ContributeGoalRequest(BaseModel):
    amount: float

@router.get("/")
async def list_category_budgets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns category budgets with real-time monthly spend, percentage, and alert triggers
    """
    now = datetime.utcnow()
    first_of_month = datetime(now.year, now.month, 1)

    # Fetch all categories
    cat_res = await db.execute(select(Category).where(Category.is_income == False))
    categories = cat_res.scalars().all()

    # Fetch user budgets
    budget_res = await db.execute(select(Budget).where(Budget.user_id == current_user.id))
    user_budgets = {b.category_id: b for b in budget_res.scalars().all()}

    # Compute current month spend per category
    tx_res = await db.execute(
        select(
            Transaction.category_id,
            func.sum(Transaction.amount).label("total_spent")
        )
        .where(
            Transaction.user_id == current_user.id,
            Transaction.date >= first_of_month,
            Transaction.amount < 0,
            Transaction.is_deleted == False
        )
        .group_by(Transaction.category_id)
    )
    spend_map = {row.category_id: abs(row.total_spent) for row in tx_res.all()}

    items = []
    total_budgeted = 0.0
    total_spent = 0.0

    for cat in categories:
        user_b = user_budgets.get(cat.id)
        limit = user_b.monthly_limit if user_b else cat.monthly_budget
        spent = spend_map.get(cat.id, 0.0)

        total_budgeted += limit
        total_spent += spent

        percentage = (spent / limit * 100) if limit > 0 else 0.0
        status = "normal"
        if percentage >= 100:
            status = "over_budget"
        elif percentage >= 80:
            status = "warning_80"

        items.append({
            "category_id": cat.id,
            "category_name": cat.name,
            "slug": cat.slug,
            "icon": cat.icon,
            "color": cat.color,
            "monthly_limit": round(limit, 2),
            "current_spent": round(spent, 2),
            "remaining": round(max(0.0, limit - spent), 2),
            "percentage_used": round(percentage, 1),
            "status": status,
            "alert_80": user_b.alert_threshold_80 if user_b else True,
            "alert_100": user_b.alert_threshold_100 if user_b else True,
        })

    return {
        "items": items,
        "summary": {
            "total_budgeted": round(total_budgeted, 2),
            "total_spent": round(total_spent, 2),
            "total_remaining": round(max(0.0, total_budgeted - total_spent), 2),
            "overall_percentage": round((total_spent / total_budgeted * 100), 1) if total_budgeted > 0 else 0,
        }
    }

@router.post("/")
async def set_category_budget(
    req: SetBudgetRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Sets or updates monthly limit for a specific category"""
    existing_res = await db.execute(
        select(Budget).where(
            Budget.user_id == current_user.id,
            Budget.category_id == req.category_id
        )
    )
    b = existing_res.scalars().first()
    if b:
        b.monthly_limit = req.monthly_limit
        b.alert_threshold_80 = req.alert_threshold_80
        b.alert_threshold_100 = req.alert_threshold_100
    else:
        b = Budget(
            user_id=current_user.id,
            category_id=req.category_id,
            monthly_limit=req.monthly_limit,
            alert_threshold_80=req.alert_threshold_80,
            alert_threshold_100=req.alert_threshold_100,
        )
        db.add(b)

    await db.commit()
    return {"success": True, "message": "Budget limit updated successfully"}

@router.get("/suggestions")
async def get_adaptive_budget_suggestions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Adaptive Budget Recommendation:
    Calculates median monthly spend per category over the last 90 days
    and recommends a healthy limit with 10% safety cushion.
    """
    ninety_days_ago = datetime.utcnow() - timedelta(days=90)
    tx_res = await db.execute(
        select(Transaction).where(
            Transaction.user_id == current_user.id,
            Transaction.date >= ninety_days_ago,
            Transaction.amount < 0,
            Transaction.is_deleted == False
        )
    )
    transactions = tx_res.scalars().all()

    cat_res = await db.execute(select(Category))
    cat_map = {c.id: c.name for c in cat_res.scalars().all()}

    # Group by category
    cat_totals = {}
    for t in transactions:
        c_name = cat_map.get(t.category_id, "Other")
        cat_totals[c_name] = cat_totals.get(c_name, 0.0) + abs(t.amount)

    suggestions = []
    for name, three_month_total in cat_totals.items():
        monthly_avg = three_month_total / 3.0
        recommended_budget = round(monthly_avg * 1.10, -2) # +10% rounded to nearest hundred
        suggestions.append({
            "category_name": name,
            "monthly_average_spent": round(monthly_avg, 2),
            "suggested_budget": recommended_budget,
            "buffer_rationale": "Calculated from your 90-day spending median with a 10% emergency buffer.",
        })

    return suggestions

@router.get("/goals")
async def list_savings_goals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns savings goals with target, deadline, progress ring,
    and 'monthly amount needed' calculation.
    """
    res = await db.execute(
        select(Goal).where(Goal.user_id == current_user.id).order_by(Goal.target_date.asc())
    )
    goals = res.scalars().all()

    now = datetime.utcnow()
    items = []

    for g in goals:
        progress_pct = (g.current_amount / g.target_amount * 100) if g.target_amount > 0 else 0.0
        remaining_amt = max(0.0, g.target_amount - g.current_amount)

        # Months remaining
        days_left = max(1, (g.target_date - now).days)
        months_left = max(1.0, days_left / 30.4)
        monthly_needed = round(remaining_amt / months_left, 2) if remaining_amt > 0 else 0.0

        items.append({
            "id": g.id,
            "name": g.name,
            "target_amount": g.target_amount,
            "current_amount": g.current_amount,
            "remaining_amount": remaining_amt,
            "progress_percentage": round(min(100.0, progress_pct), 1),
            "target_date": g.target_date.strftime("%Y-%m-%d"),
            "days_remaining": days_left,
            "monthly_needed": monthly_needed,
            "color": g.color,
            "icon": g.icon,
            "is_achieved": g.is_achieved or progress_pct >= 100.0,
        })

    return items

@router.post("/goals")
async def create_savings_goal(
    req: CreateGoalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        t_date = datetime.strptime(req.target_date, "%Y-%m-%d")
    except ValueError:
        t_date = datetime.utcnow() + timedelta(days=180)

    goal = Goal(
        user_id=current_user.id,
        name=req.name,
        target_amount=req.target_amount,
        current_amount=req.current_amount or 0.0,
        target_date=t_date,
        color=req.color or "#10B981",
        icon=req.icon or "target",
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)

    return {"success": True, "goal_id": goal.id}

@router.post("/goals/{goal_id}/contribute")
async def contribute_to_goal(
    goal_id: str,
    req: ContributeGoalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == current_user.id)
    )
    goal = res.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    goal.current_amount += abs(req.amount)
    if goal.current_amount >= goal.target_amount:
        goal.is_achieved = True

    await db.commit()
    return {
        "success": True,
        "new_balance": goal.current_amount,
        "is_achieved": goal.is_achieved,
    }
