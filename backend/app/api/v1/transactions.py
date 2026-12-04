import csv
import io
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import AuditLog, Category, MerchantRule, Transaction

router = APIRouter(prefix="/transactions", tags=["Transactions"])


class UpdateTransactionRequest(BaseModel):
    category_id: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    remember_rule: Optional[bool] = False


class BulkUpdateRequest(BaseModel):
    transaction_ids: List[str]
    category_id: str


class SplitItem(BaseModel):
    category_id: str
    amount: float
    notes: Optional[str] = None


class SplitTransactionRequest(BaseModel):
    splits: List[SplitItem]


@router.get("/categories")
async def list_categories(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Category)
        .where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
        .order_by(Category.name.asc())
    )
    categories = result.scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "color": c.color,
            "icon": c.icon,
            "is_income": c.is_income,
            "monthly_budget_minor": c.monthly_budget_minor,
            "monthly_budget": paise_to_rupees(c.monthly_budget_minor),
        }
        for c in categories
    ]


@router.get("/")
async def get_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    category_id: Optional[str] = Query(None),
    merchant: Optional[str] = Query(None),
    is_flagged: Optional[bool] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    txn_type: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    query = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.is_deleted == False,
    )

    if search:
        s = f"%{search.strip()}%"
        query = query.where(
            (Transaction.payee_merchant.ilike(s))
            | (Transaction.vpa.ilike(s))
            | (Transaction.description.ilike(s))
            | (Transaction.upi_ref.ilike(s))
        )

    if category_id:
        query = query.where(Transaction.category_id == category_id)
    if merchant:
        query = query.where(Transaction.payee_merchant.ilike(f"%{merchant}%"))
    if is_flagged is not None:
        query = query.where(Transaction.is_flagged == is_flagged)
    if txn_type:
        query = query.where(Transaction.direction == txn_type)

    if start_date:
        try:
            dt = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            query = query.where(Transaction.date >= dt)
        except ValueError:
            pass
    if end_date:
        try:
            dt = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            query = query.where(Transaction.date <= dt)
        except ValueError:
            pass

    count_query = select(func.count()).select_from(query.subquery())
    total_count = (await db.execute(count_query)).scalar() or 0

    offset = (page - 1) * limit
    paged_query = query.order_by(Transaction.date.desc(), Transaction.created_at.desc()).offset(offset).limit(limit)
    transactions = (await db.execute(paged_query)).scalars().all()

    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c for c in cat_res.scalars().all()}

    items = []
    for tx in transactions:
        cat = cat_map.get(tx.category_id)
        signed_minor = tx.signed_amount_minor
        items.append(
            {
                "id": tx.id,
                "workspace_id": tx.workspace_id,
                "date": tx.date.isoformat(),
                "amount_minor": tx.amount_minor,
                "signed_amount_minor": signed_minor,
                "amount": paise_to_rupees(signed_minor),
                "direction": tx.direction,
                "currency": tx.currency,
                "txn_type": tx.txn_type,
                "payee_merchant": tx.payee_merchant,
                "upi_ref": tx.upi_ref,
                "vpa": tx.vpa,
                "description": tx.description,
                "source": tx.source,
                "confidence": tx.confidence,
                "needs_review": tx.needs_review,
                "status": tx.status,
                "is_flagged": tx.is_flagged,
                "flag_reason": tx.flag_reason,
                "notes": tx.notes,
                "category": (
                    {
                        "id": cat.id,
                        "name": cat.name,
                        "color": cat.color,
                        "icon": cat.icon,
                    }
                    if cat
                    else None
                ),
            }
        )

    return {
        "items": items,
        "total": total_count,
        "page": page,
        "limit": limit,
        "pages": (total_count + limit - 1) // limit if limit > 0 else 1,
    }


@router.patch("/{transaction_id}")
async def update_transaction(
    transaction_id: str,
    req: UpdateTransactionRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot modify transactions")

    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.id == transaction_id,
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    old_cat_id = tx.category_id
    if req.category_id:
        tx.category_id = req.category_id
        tx.source = "user"
        tx.confidence = 1.0
        tx.needs_review = False

        if req.remember_rule and (tx.payee_merchant or tx.vpa):
            match_pattern = tx.vpa if tx.vpa else tx.payee_merchant
            match_type = "vpa" if tx.vpa else "contains"
            rule = (
                await db.execute(
                    select(MerchantRule).where(
                        MerchantRule.workspace_id == ctx.workspace.id,
                        MerchantRule.match_pattern == match_pattern,
                    )
                )
            ).scalars().first()
            if rule:
                rule.category_id = req.category_id
            else:
                db.add(
                    MerchantRule(
                        workspace_id=ctx.workspace.id,
                        user_id=ctx.user.id,
                        match_pattern=match_pattern,
                        match_type=match_type,
                        category_id=req.category_id,
                        priority=1,
                    )
                )

    if req.notes is not None:
        tx.notes = req.notes
    if req.tags is not None:
        tx.tags = req.tags

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="EDIT_TRANSACTION",
            entity_type="transaction",
            entity_id=tx.id,
            old_values={"category_id": old_cat_id},
            new_values={"category_id": req.category_id, "remember_rule": req.remember_rule},
        )
    )
    await db.commit()
    return {"success": True, "message": "Transaction updated successfully"}


@router.post("/bulk-update")
async def bulk_update_transactions(
    req: BulkUpdateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot bulk-update transactions")
    if not req.transaction_ids:
        raise HTTPException(status_code=400, detail="No transaction IDs provided")

    await db.execute(
        update(Transaction)
        .where(
            Transaction.id.in_(req.transaction_ids),
            Transaction.workspace_id == ctx.workspace.id,
            Transaction.is_deleted == False,
        )
        .values(category_id=req.category_id, source="user", confidence=1.0, needs_review=False)
    )

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="BULK_UPDATE_CATEGORY",
            entity_type="transaction",
            new_values={"category_id": req.category_id, "count": len(req.transaction_ids)},
        )
    )
    await db.commit()
    return {"success": True, "updated_count": len(req.transaction_ids)}


@router.post("/{transaction_id}/split")
async def split_transaction(
    transaction_id: str,
    req: SplitTransactionRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot split transactions")

    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.id == transaction_id,
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    split_paise_list = [abs(rupees_to_paise(s.amount)) for s in req.splits]
    if any(p <= 0 for p in split_paise_list):
        raise HTTPException(status_code=422, detail="All split amounts must be positive")
    if sum(split_paise_list) != tx.amount_minor:
        raise HTTPException(
            status_code=400,
            detail="Split amounts total does not match original transaction amount in minor units",
        )

    tx.is_deleted = True

    for idx, (split, part_minor) in enumerate(zip(req.splits, split_paise_list)):
        sub_dedupe = f"{tx.dedupe_hash}_split_{idx + 1}"
        db.add(
            Transaction(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                account_id=tx.account_id,
                category_id=split.category_id,
                raw_ingest_id=tx.raw_ingest_id,
                parent_transaction_id=tx.id,
                amount_minor=part_minor,
                direction=tx.direction,
                txn_type=tx.txn_type,
                currency=tx.currency,
                date=tx.date,
                payee_merchant=f"{tx.payee_merchant} (Split {idx + 1})",
                upi_ref=tx.upi_ref,
                vpa=tx.vpa,
                description=tx.description,
                source="user",
                confidence=1.0,
                needs_review=False,
                status=tx.status,
                dedupe_hash=sub_dedupe,
                notes=split.notes or tx.notes,
                is_deleted=False,
            )
        )

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="SPLIT_TRANSACTION",
            entity_type="transaction",
            entity_id=tx.id,
            new_values={"splits_count": len(req.splits), "amount_minor": tx.amount_minor},
        )
    )
    await db.commit()
    return {"success": True, "splits_created": len(req.splits)}


@router.get("/export")
async def export_transactions_csv(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(Transaction)
        .where(Transaction.workspace_id == ctx.workspace.id, Transaction.is_deleted == False)
        .order_by(Transaction.date.desc())
    )

    if start_date:
        try:
            query = query.where(Transaction.date >= datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc))
        except ValueError:
            pass
    if end_date:
        try:
            query = query.where(Transaction.date <= datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc))
        except ValueError:
            pass

    transactions = (await db.execute(query)).scalars().all()
    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c.name for c in cat_res.scalars().all()}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Transaction ID",
            "Date",
            "Merchant / Payee",
            "UPI Reference (RRN)",
            "VPA",
            "Category",
            "Type",
            "Amount (INR)",
            "Amount (Paise)",
            "Source",
            "Status",
            "Notes",
        ]
    )

    for tx in transactions:
        writer.writerow(
            [
                tx.id,
                tx.date.strftime("%Y-%m-%d"),
                tx.payee_merchant,
                tx.upi_ref or "",
                tx.vpa or "",
                cat_map.get(tx.category_id, "Uncategorized"),
                tx.direction,
                f"{paise_to_rupees(tx.amount_minor):.2f}",
                tx.amount_minor,
                tx.source,
                tx.status,
                tx.notes or "",
            ]
        )

    csv_data = output.getvalue()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=upi_smart_transactions_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
        },
    )
