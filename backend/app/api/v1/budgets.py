from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import Account, AuditLog, Budget, Category, Goal
from app.services.intelligence.budget_service import (
    compute_adaptive_budget_suggestions,
    evaluate_workspace_budgets,
    sync_budget_notifications,
)
from app.services.intelligence.goal_service import list_workspace_goals
from app.services.ledger_service import LedgerServiceError, contribute_to_goal_ledger

router = APIRouter(prefix="/budgets", tags=["Budgets & Goals"])


class SetBudgetRequest(BaseModel):
    category_id: Optional[str] = None
    name: Optional[str] = Field(None, max_length=120)
    monthly_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit: Optional[float] = Field(None, ge=0)
    warning_threshold_pct: int = Field(80, ge=1, le=100)
    critical_threshold_pct: int = Field(100, ge=1, le=200)
    alert_threshold_80: bool = True
    alert_threshold_100: bool = True


class UpdateBudgetRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=120)
    monthly_limit_minor: Optional[int] = Field(None, ge=0)
    monthly_limit: Optional[float] = Field(None, ge=0)
    warning_threshold_pct: Optional[int] = Field(None, ge=1, le=100)
    critical_threshold_pct: Optional[int] = Field(None, ge=1, le=200)
    alert_threshold_80: Optional[bool] = None
    alert_threshold_100: Optional[bool] = None
    is_active: Optional[bool] = None


class CreateGoalRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    target_amount_minor: Optional[int] = Field(None, gt=0)
    target_amount: Optional[float] = Field(None, gt=0)
    current_amount_minor: Optional[int] = Field(None, ge=0)
    current_amount: Optional[float] = Field(0.0, ge=0)
    target_date: str
    priority: Literal["high", "medium", "low"] = "medium"
    color: Optional[str] = "#10B981"
    icon: Optional[str] = "target"


class UpdateGoalRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    target_amount_minor: Optional[int] = Field(None, gt=0)
    target_amount: Optional[float] = Field(None, gt=0)
    target_date: Optional[str] = None
    priority: Optional[Literal["high", "medium", "low"]] = None
    is_active: Optional[bool] = None


class ContributeGoalRequest(BaseModel):
    account_id: Optional[str] = None
    amount_minor: Optional[int] = Field(None, gt=0)
    amount: Optional[float] = Field(None, gt=0)
    notes: Optional[str] = Field(None, max_length=255)


@router.get("/")
async def list_category_budgets(
    include_archived: bool = Query(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    eval_data = await evaluate_workspace_budgets(db, ctx.workspace.id, include_archived=include_archived)
    alerts = await sync_budget_notifications(db, ctx.workspace.id, ctx.user.id, evaluation=eval_data)
    return {**eval_data, "alerts_triggered": alerts}


@router.post("/")
async def set_category_budget(
    req: SetBudgetRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot update budgets")

    if req.monthly_limit_minor is not None:
        limit_minor = int(req.monthly_limit_minor)
    elif req.monthly_limit is not None:
        limit_minor = rupees_to_paise(req.monthly_limit)
    else:
        raise HTTPException(status_code=422, detail="monthly_limit_minor or monthly_limit is required")

    if limit_minor < 0:
        raise HTTPException(status_code=422, detail="Budget limit cannot be negative")
    if req.critical_threshold_pct < req.warning_threshold_pct:
        raise HTTPException(status_code=422, detail="critical_threshold_pct must be >= warning_threshold_pct")

    if req.category_id is not None:
        cat = (
            await db.execute(
                select(Category).where(
                    Category.id == req.category_id,
                    (Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id),
                )
            )
        ).scalars().first()
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found in active workspace")

        existing_stmt = select(Budget).where(
            Budget.workspace_id == ctx.workspace.id,
            Budget.category_id == req.category_id,
            Budget.is_active == True,
        )
    else:
        existing_stmt = select(Budget).where(
            Budget.workspace_id == ctx.workspace.id,
            Budget.category_id.is_(None),
            Budget.is_active == True,
        )

    b = (await db.execute(existing_stmt)).scalars().first()
    now = datetime.now(timezone.utc)
    if b:
        b.monthly_limit_minor = limit_minor
        b.name = req.name.strip() if req.name is not None else b.name
        b.warning_threshold_pct = req.warning_threshold_pct
        b.critical_threshold_pct = req.critical_threshold_pct
        b.alert_threshold_80 = req.alert_threshold_80
        b.alert_threshold_100 = req.alert_threshold_100
        b.updated_at = now
        action = "UPDATE_BUDGET"
    else:
        b = Budget(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            category_id=req.category_id,
            name=req.name.strip() if req.name else ("Monthly Overall Budget" if req.category_id is None else None),
            monthly_limit_minor=limit_minor,
            warning_threshold_pct=req.warning_threshold_pct,
            critical_threshold_pct=req.critical_threshold_pct,
            alert_threshold_80=req.alert_threshold_80,
            alert_threshold_100=req.alert_threshold_100,
            is_active=True,
        )
        db.add(b)
        action = "CREATE_BUDGET"

    await db.flush()
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action=action,
            entity_type="budget",
            entity_id=b.id,
            new_values={
                "category_id": b.category_id,
                "monthly_limit_minor": b.monthly_limit_minor,
                "warning_threshold_pct": b.warning_threshold_pct,
                "critical_threshold_pct": b.critical_threshold_pct,
            },
        )
    )
    await db.commit()
    await db.refresh(b)
    alerts = await sync_budget_notifications(db, ctx.workspace.id, ctx.user.id)
    return {
        "success": True,
        "budget_id": b.id,
        "scope": "monthly" if b.category_id is None else "category",
        "category_id": b.category_id,
        "monthly_limit_minor": b.monthly_limit_minor,
        "warning_threshold_pct": b.warning_threshold_pct,
        "critical_threshold_pct": b.critical_threshold_pct,
        "alerts_triggered": alerts,
    }


@router.patch("/{budget_id}")
async def update_budget(
    budget_id: str,
    req: UpdateBudgetRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot update budgets")

    b = (
        await db.execute(select(Budget).where(Budget.id == budget_id, Budget.workspace_id == ctx.workspace.id))
    ).scalars().first()
    if not b:
        raise HTTPException(status_code=404, detail="Budget not found")

    if req.monthly_limit_minor is not None:
        b.monthly_limit_minor = int(req.monthly_limit_minor)
    elif req.monthly_limit is not None:
        b.monthly_limit_minor = rupees_to_paise(req.monthly_limit)
    if req.name is not None:
        b.name = req.name.strip()
    if req.warning_threshold_pct is not None:
        b.warning_threshold_pct = req.warning_threshold_pct
    if req.critical_threshold_pct is not None:
        b.critical_threshold_pct = req.critical_threshold_pct
    if b.critical_threshold_pct < b.warning_threshold_pct:
        raise HTTPException(status_code=422, detail="critical_threshold_pct must be >= warning_threshold_pct")
    if req.alert_threshold_80 is not None:
        b.alert_threshold_80 = req.alert_threshold_80
    if req.alert_threshold_100 is not None:
        b.alert_threshold_100 = req.alert_threshold_100
    if req.is_active is not None:
        b.is_active = req.is_active
    b.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(b)
    alerts = await sync_budget_notifications(db, ctx.workspace.id, ctx.user.id) if b.is_active else []
    return {
        "success": True,
        "id": b.id,
        "is_active": b.is_active,
        "monthly_limit_minor": b.monthly_limit_minor,
        "warning_threshold_pct": b.warning_threshold_pct,
        "critical_threshold_pct": b.critical_threshold_pct,
        "alerts_triggered": alerts,
    }


@router.post("/{budget_id}/archive")
@router.delete("/{budget_id}")
async def archive_budget(
    budget_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot archive budgets")

    b = (
        await db.execute(select(Budget).where(Budget.id == budget_id, Budget.workspace_id == ctx.workspace.id))
    ).scalars().first()
    if not b:
        raise HTTPException(status_code=404, detail="Budget not found")

    b.is_active = False
    b.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="ARCHIVE_BUDGET",
            entity_type="budget",
            entity_id=b.id,
            new_values={"is_active": False},
        )
    )
    await db.commit()
    return {"success": True, "id": b.id, "is_active": False}


@router.post("/evaluate-alerts")
async def trigger_budget_alert_evaluation(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    eval_data = await evaluate_workspace_budgets(db, ctx.workspace.id)
    created = await sync_budget_notifications(db, ctx.workspace.id, ctx.user.id, evaluation=eval_data)
    return {"success": True, "created_count": len(created), "notifications": created}


@router.get("/suggestions")
async def get_adaptive_budget_suggestions(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await compute_adaptive_budget_suggestions(db, ctx.workspace.id)


@router.get("/goals")
async def list_savings_goals(
    include_archived: bool = Query(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await list_workspace_goals(db, ctx.workspace.id, include_archived=include_archived)


@router.post("/goals")
async def create_savings_goal(
    req: CreateGoalRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create goals")

    if req.target_amount_minor is not None:
        target_minor = int(req.target_amount_minor)
    elif req.target_amount is not None:
        target_minor = rupees_to_paise(req.target_amount)
    else:
        raise HTTPException(status_code=422, detail="target_amount_minor or target_amount is required")

    if req.current_amount_minor is not None:
        current_minor = int(req.current_amount_minor)
    else:
        current_minor = rupees_to_paise(req.current_amount or 0.0)

    if target_minor <= 0 or current_minor < 0:
        raise HTTPException(status_code=422, detail="Target amount must be positive and current amount non-negative")

    try:
        t_date = datetime.strptime(req.target_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="target_date must use YYYY-MM-DD format") from exc

    goal = Goal(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        name=req.name.strip(),
        target_amount_minor=target_minor,
        current_amount_minor=current_minor,
        target_date=t_date,
        priority=req.priority,
        color=req.color or "#10B981",
        icon=req.icon or "target",
        is_achieved=current_minor >= target_minor,
        is_active=True,
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)
    return {
        "success": True,
        "goal_id": goal.id,
        "target_amount_minor": goal.target_amount_minor,
        "current_amount_minor": goal.current_amount_minor,
        "priority": goal.priority,
    }


@router.patch("/goals/{goal_id}")
async def update_savings_goal(
    goal_id: str,
    req: UpdateGoalRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot update goals")

    goal = (
        await db.execute(select(Goal).where(Goal.id == goal_id, Goal.workspace_id == ctx.workspace.id))
    ).scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    if req.name is not None:
        goal.name = req.name.strip()
    if req.target_amount_minor is not None:
        goal.target_amount_minor = int(req.target_amount_minor)
    elif req.target_amount is not None:
        goal.target_amount_minor = rupees_to_paise(req.target_amount)
    if req.target_date is not None:
        try:
            goal.target_date = datetime.strptime(req.target_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="target_date must use YYYY-MM-DD format") from exc
    if req.priority is not None:
        goal.priority = req.priority
    if req.is_active is not None:
        goal.is_active = req.is_active
    goal.is_achieved = int(goal.current_amount_minor) >= int(goal.target_amount_minor)
    goal.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(goal)
    return {
        "success": True,
        "id": goal.id,
        "priority": goal.priority,
        "is_active": goal.is_active,
        "target_amount_minor": goal.target_amount_minor,
    }


@router.post("/goals/{goal_id}/archive")
async def archive_savings_goal(
    goal_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot archive goals")

    goal = (
        await db.execute(select(Goal).where(Goal.id == goal_id, Goal.workspace_id == ctx.workspace.id))
    ).scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")

    goal.is_active = False
    goal.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"success": True, "id": goal.id, "is_active": False}


@router.post("/goals/{goal_id}/contribute")
async def contribute_to_goal(
    goal_id: str,
    req: ContributeGoalRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot contribute to goals")

    if req.amount_minor is not None:
        add_minor = int(req.amount_minor)
    elif req.amount is not None:
        add_minor = rupees_to_paise(req.amount)
    else:
        raise HTTPException(status_code=422, detail="amount_minor or amount is required")

    if add_minor <= 0:
        raise HTTPException(status_code=422, detail="Contribution must be positive")

    target_account_id = req.account_id
    if not target_account_id:
        active_accounts = (
            await db.execute(
                select(Account).where(Account.workspace_id == ctx.workspace.id, Account.is_active == True)
            )
        ).scalars().all()
        if len(active_accounts) == 1:
            target_account_id = active_accounts[0].id
        else:
            raise HTTPException(
                status_code=422,
                detail="account_id is required to fund a savings goal through the financial ledger.",
            )

    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    try:
        status_code, body, replayed = await contribute_to_goal_ledger(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            goal_id=goal_id,
            account_id=target_account_id,
            amount_minor=add_minor,
            notes=req.notes,
            idempotency_key=clean_key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)
