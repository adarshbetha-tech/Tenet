from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import AuditLog, Category, MerchantRule
from app.services.categorization.service import (
    classify_with_context,
    load_workspace_categorization_context,
)

router = APIRouter(prefix="/categories", tags=["Categories & Rules"])


class CreateCategoryRequest(BaseModel):
    name: str
    icon: Optional[str] = "tag"
    color: Optional[str] = "#6366F1"
    monthly_budget: Optional[float] = 0.0
    parent_id: Optional[str] = None


class CreateRuleRequest(BaseModel):
    match_pattern: str
    match_type: str = "contains"
    category_id: str
    priority: int = 10


class TestRuleRequest(BaseModel):
    payee_merchant: str
    vpa: Optional[str] = None
    description: Optional[str] = ""
    direction: Optional[str] = None


@router.get("/")
async def get_categories_tree(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """Returns system defaults + categories scoped strictly to the authorized workspace."""
    result = await db.execute(
        select(Category)
        .where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
        .order_by(Category.name.asc())
    )
    categories = result.scalars().all()
    return [
        {
            "id": c.id,
            "workspace_id": c.workspace_id,
            "name": c.name,
            "slug": c.slug,
            "icon": c.icon,
            "color": c.color,
            "is_income": c.is_income,
            "monthly_budget_minor": c.monthly_budget_minor,
            "monthly_budget": paise_to_rupees(c.monthly_budget_minor),
            "parent_id": c.parent_id,
            "is_system": c.is_system,
        }
        for c in categories
    ]


@router.post("/")
async def create_category(
    req: CreateCategoryRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create categories")

    slug = req.name.strip().lower().replace(" ", "-").replace("&", "and")
    existing = await db.execute(
        select(Category).where(
            ((Category.workspace_id == ctx.workspace.id) | (Category.workspace_id == None)),
            Category.slug == slug,
        )
    )
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="Category already exists")

    cat = Category(
        workspace_id=ctx.workspace.id,
        name=req.name.strip(),
        slug=slug,
        icon=req.icon or "tag",
        color=req.color or "#6366F1",
        monthly_budget_minor=rupees_to_paise(req.monthly_budget or 0.0),
        parent_id=req.parent_id,
        is_system=False,
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return {
        "id": cat.id,
        "workspace_id": cat.workspace_id,
        "name": cat.name,
        "slug": cat.slug,
        "monthly_budget_minor": cat.monthly_budget_minor,
        "monthly_budget": paise_to_rupees(cat.monthly_budget_minor),
    }


@router.get("/rules")
async def list_user_rules(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MerchantRule)
        .where(MerchantRule.workspace_id == ctx.workspace.id)
        .order_by(MerchantRule.priority.asc(), MerchantRule.created_at.desc())
    )
    rules = result.scalars().all()

    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c.name for c in cat_res.scalars().all()}

    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "match_pattern": r.match_pattern,
            "match_type": r.match_type,
            "category_id": r.category_id,
            "category_name": cat_map.get(r.category_id, "Unknown"),
            "priority": r.priority,
            "created_at": r.created_at.isoformat(),
        }
        for r in rules
    ]


@router.post("/rules")
async def create_merchant_rule(
    req: CreateRuleRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create rules")

    target_cat = (
        await db.execute(
            select(Category).where(
                Category.id == req.category_id,
                (Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id),
            )
        )
    ).scalars().first()
    if not target_cat:
        raise HTTPException(status_code=404, detail="Category not found in active workspace")

    rule = MerchantRule(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        match_pattern=req.match_pattern.strip(),
        match_type=req.match_type,
        category_id=req.category_id,
        priority=req.priority,
    )
    db.add(rule)
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="CREATE_MERCHANT_RULE",
            entity_type="merchant_rule",
            new_values={"pattern": req.match_pattern, "category_id": req.category_id},
        )
    )
    await db.commit()
    await db.refresh(rule)
    return {"success": True, "rule_id": rule.id}


@router.delete("/rules/{rule_id}")
async def delete_merchant_rule(
    rule_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MerchantRule).where(
            MerchantRule.id == rule_id,
            MerchantRule.workspace_id == ctx.workspace.id,
        )
    )
    rule = result.scalars().first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    await db.delete(rule)
    await db.commit()
    return {"success": True, "message": "Rule deleted"}


@router.post("/test-rule")
async def test_rule_sandbox(
    req: TestRuleRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    cat_ctx = await load_workspace_categorization_context(db, ctx.workspace.id)
    return classify_with_context(
        cat_ctx,
        payee_merchant=req.payee_merchant,
        vpa=req.vpa,
        description=req.description or "",
        direction=req.direction,
    )


@router.post("/suggest")
async def suggest_category(
    req: TestRuleRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    cat_ctx = await load_workspace_categorization_context(db, ctx.workspace.id)
    return classify_with_context(
        cat_ctx,
        payee_merchant=req.payee_merchant,
        vpa=req.vpa,
        description=req.description or "",
        direction=req.direction,
    )
