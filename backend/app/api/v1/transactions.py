import csv
import io
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, update, and_

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, Transaction, Category, MerchantRule, AuditLog
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/transactions", tags=["Transactions"])

class UpdateTransactionRequest(BaseModel):
    category_id: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    remember_rule: Optional[bool] = False # "Remember this correction"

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
async def list_categories(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).order_by(Category.name.asc()))
    categories = result.scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "color": c.color,
            "icon": c.icon,
            "is_income": c.is_income,
            "monthly_budget": c.monthly_budget,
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Search, filter, sort and paginate transactions
    """
    query = select(Transaction).where(
        Transaction.user_id == current_user.id,
        Transaction.is_deleted == False
    )

    if search:
        s = f"%{search.strip()}%"
        query = query.where(
            (Transaction.payee_merchant.ilike(s)) |
            (Transaction.vpa.ilike(s)) |
            (Transaction.description.ilike(s)) |
            (Transaction.upi_ref.ilike(s))
        )

    if category_id:
        query = query.where(Transaction.category_id == category_id)

    if merchant:
        query = query.where(Transaction.payee_merchant.ilike(f"%{merchant}%"))

    if is_flagged is not None:
        query = query.where(Transaction.is_flagged == is_flagged)

    if txn_type:
        query = query.where(Transaction.txn_type == txn_type)

    if start_date:
        try:
            dt = datetime.strptime(start_date, "%Y-%m-%d")
            query = query.where(Transaction.date >= dt)
        except ValueError:
            pass

    if end_date:
        try:
            dt = datetime.strptime(end_date, "%Y-%m-%d")
            query = query.where(Transaction.date <= dt)
        except ValueError:
            pass

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_count = (await db.execute(count_query)).scalar() or 0

    # Paginate and order by date descending
    offset = (page - 1) * limit
    paged_query = query.order_by(Transaction.date.desc(), Transaction.created_at.desc()).offset(offset).limit(limit)
    tx_res = await db.execute(paged_query)
    transactions = tx_res.scalars().all()

    # Pre-fetch categories
    cat_res = await db.execute(select(Category))
    cat_map = {c.id: c for c in cat_res.scalars().all()}

    items = []
    for tx in transactions:
        cat = cat_map.get(tx.category_id)
        items.append({
            "id": tx.id,
            "date": tx.date.isoformat(),
            "amount": tx.amount,
            "txn_type": tx.txn_type,
            "payee_merchant": tx.payee_merchant,
            "upi_ref": tx.upi_ref,
            "vpa": tx.vpa,
            "description": tx.description,
            "source": tx.source,
            "confidence": tx.confidence,
            "status": tx.status,
            "is_flagged": tx.is_flagged,
            "flag_reason": tx.flag_reason,
            "notes": tx.notes,
            "category": {
                "id": cat.id if cat else None,
                "name": cat.name if cat else "Uncategorized",
                "color": cat.color if cat else "#6366F1",
                "icon": cat.icon if cat else "tag",
            } if cat else None,
        })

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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Inline category update, notes/tags, and "Remember this correction" rule creation
    """
    tx_res = await db.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id,
            Transaction.is_deleted == False
        )
    )
    tx = tx_res.scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    old_cat_id = tx.category_id
    if req.category_id:
        tx.category_id = req.category_id
        tx.source = "user"
        tx.confidence = 1.0
        tx.status = "verified"

        # If user checked "Remember this correction", create a merchant rule
        if req.remember_rule and (tx.payee_merchant or tx.vpa):
            match_pattern = tx.vpa if tx.vpa else tx.payee_merchant
            match_type = "vpa" if tx.vpa else "contains"

            existing_rule = await db.execute(
                select(MerchantRule).where(
                    MerchantRule.user_id == current_user.id,
                    MerchantRule.match_pattern == match_pattern
                )
            )
            rule = existing_rule.scalars().first()
            if rule:
                rule.category_id = req.category_id
            else:
                new_rule = MerchantRule(
                    user_id=current_user.id,
                    match_pattern=match_pattern,
                    match_type=match_type,
                    category_id=req.category_id,
                    priority=1,
                )
                db.add(new_rule)

    if req.notes is not None:
        tx.notes = req.notes
    if req.tags is not None:
        tx.tags = req.tags

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="EDIT_TRANSACTION",
        entity_type="transaction",
        entity_id=tx.id,
        old_values={"category_id": old_cat_id},
        new_values={"category_id": req.category_id, "remember_rule": req.remember_rule},
    )
    db.add(audit)
    await db.commit()

    return {"success": True, "message": "Transaction updated successfully"}

@router.post("/bulk-update")
async def bulk_update_transactions(
    req: BulkUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Bulk updates category across selected transactions"""
    if not req.transaction_ids:
        raise HTTPException(status_code=400, detail="No transaction IDs provided")

    await db.execute(
        update(Transaction)
        .where(
            Transaction.id.in_(req.transaction_ids),
            Transaction.user_id == current_user.id,
            Transaction.is_deleted == False
        )
        .values(
            category_id=req.category_id,
            source="user",
            confidence=1.0,
            status="verified",
        )
    )

    audit = AuditLog(
        user_id=current_user.id,
        action="BULK_UPDATE_CATEGORY",
        entity_type="transaction",
        new_values={"category_id": req.category_id, "count": len(req.transaction_ids)},
    )
    db.add(audit)
    await db.commit()

    return {"success": True, "updated_count": len(req.transaction_ids)}

@router.post("/{transaction_id}/split")
async def split_transaction(
    transaction_id: str,
    req: SplitTransactionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Splits a single transaction into multiple category items"""
    tx_res = await db.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id,
            Transaction.is_deleted == False
        )
    )
    tx = tx_res.scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    total_split_amount = sum(s.amount for s in req.splits)
    if round(abs(total_split_amount), 2) != round(abs(tx.amount), 2):
        raise HTTPException(
            status_code=400,
            detail=f"Split amounts total (₹{abs(total_split_amount)}) does not match original transaction amount (₹{abs(tx.amount)})"
        )

    # Soft delete parent
    tx.is_deleted = True

    # Create children splits
    for idx, split in enumerate(req.splits):
        sub_amt = split.amount if tx.txn_type == "credit" else -abs(split.amount)
        sub_dedupe = f"{tx.dedupe_hash}_split_{idx+1}"
        child_tx = Transaction(
            user_id=current_user.id,
            account_id=tx.account_id,
            category_id=split.category_id,
            raw_ingest_id=tx.raw_ingest_id,
            amount=sub_amt,
            txn_type=tx.txn_type,
            date=tx.date,
            payee_merchant=f"{tx.payee_merchant} (Split {idx+1})",
            upi_ref=tx.upi_ref,
            vpa=tx.vpa,
            description=tx.description,
            source="user",
            confidence=1.0,
            status="verified",
            dedupe_hash=sub_dedupe,
            notes=split.notes or tx.notes,
            is_deleted=False,
        )
        db.add(child_tx)

    await db.commit()
    return {"success": True, "splits_created": len(req.splits)}

@router.get("/export")
async def export_transactions_csv(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Exports transactions to CSV with Indian formatting"""
    query = select(Transaction).where(
        Transaction.user_id == current_user.id,
        Transaction.is_deleted == False
    ).order_by(Transaction.date.desc())

    if start_date:
        try:
            query = query.where(Transaction.date >= datetime.strptime(start_date, "%Y-%m-%d"))
        except ValueError:
            pass
    if end_date:
        try:
            query = query.where(Transaction.date <= datetime.strptime(end_date, "%Y-%m-%d"))
        except ValueError:
            pass

    tx_res = await db.execute(query)
    transactions = tx_res.scalars().all()

    cat_res = await db.execute(select(Category))
    cat_map = {c.id: c.name for c in cat_res.scalars().all()}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Transaction ID",
        "Date",
        "Merchant / Payee",
        "UPI Reference (RRN)",
        "VPA",
        "Category",
        "Type",
        "Amount (INR)",
        "Source",
        "Status",
        "Notes",
    ])

    for tx in transactions:
        writer.writerow([
            tx.id,
            tx.date.strftime("%Y-%m-%d"),
            tx.payee_merchant,
            tx.upi_ref or "",
            tx.vpa or "",
            cat_map.get(tx.category_id, "Uncategorized"),
            tx.txn_type,
            f"{abs(tx.amount):.2f}",
            tx.source,
            tx.status,
            tx.notes or "",
        ])

    csv_data = output.getvalue()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=upi_smart_transactions_{datetime.utcnow().strftime('%Y%m%d')}.csv"},
    )
