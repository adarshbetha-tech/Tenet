import csv
import io
from datetime import datetime, timezone
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import Account, AuditLog, Category, MerchantRule, Transaction
from app.services.categorization.service import (
    categorize_uncategorized_batch,
    classify_with_context,
    load_workspace_categorization_context,
)
from app.services.ledger_service import (
    LedgerServiceError,
    review_duplicate_transaction,
    serialize_transaction,
)
from app.services.parsers.base import normalize_merchant_name

router = APIRouter(prefix="/transactions", tags=["Transactions"])


class UpdateTransactionRequest(BaseModel):
    category_id: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    remember_rule: Optional[bool] = False
    resolve_review: Optional[bool] = None


class ReviewDuplicateRequest(BaseModel):
    decision: Literal["keep", "discard"]
    notes: Optional[str] = Field(None, max_length=500)


class ReviewAnomalyRequest(BaseModel):
    decision: Literal["confirmed_expected", "acknowledged_unusual", "escalated"]
    notes: Optional[str] = Field(None, max_length=500)


class BatchCategorizeRequest(BaseModel):
    transaction_ids: Optional[List[str]] = None
    raw_ingest_id: Optional[str] = None
    include_suggested: bool = True


class ReviewCategoryRequest(BaseModel):
    action: Literal["accept_suggestion", "correct", "mark_uncategorized"]
    category_id: Optional[str] = None
    remember_rule: bool = False
    notes: Optional[str] = Field(None, max_length=500)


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


def _parse_filter_date(raw: str, *, end_of_day: bool = False) -> datetime:
    cleaned = raw.strip()
    if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
        try:
            dt = datetime.strptime(cleaned, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if end_of_day:
                return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid date format '{raw}'; expected YYYY-MM-DD.") from exc
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid date format '{raw}'; expected YYYY-MM-DD or ISO-8601.") from exc


def _build_filtered_transactions_query(
    *,
    workspace_id: str,
    account_id: Optional[str] = None,
    ownership_type: Optional[str] = None,
    account_type: Optional[str] = None,
    search: Optional[str] = None,
    category_id: Optional[str] = None,
    merchant: Optional[str] = None,
    is_flagged: Optional[bool] = None,
    needs_review: Optional[bool] = None,
    category_review_status: Optional[str] = None,
    anomaly_only: Optional[bool] = None,
    status_filter: Optional[str] = None,
    source: Optional[str] = None,
    raw_ingest_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    txn_type: Optional[str] = None,
    min_amount_minor: Optional[int] = None,
    max_amount_minor: Optional[int] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
):
    """Build a workspace-isolated Transaction query supporting account, category, review, amount, and date filters."""
    query = (
        select(Transaction)
        .outerjoin(Account, Transaction.account_id == Account.id)
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.is_deleted == False,
        )
    )

    if account_id:
        query = query.where(Transaction.account_id == account_id)

    if ownership_type and ownership_type.strip().lower() != "all":
        query = query.where(
            Account.workspace_id == workspace_id,
            Account.ownership_type == ownership_type.strip().lower(),
        )

    if account_type and account_type.strip().lower() != "all":
        query = query.where(
            Account.workspace_id == workspace_id,
            Account.account_type == account_type.strip().lower(),
        )

    if search and search.strip():
        s = f"%{search.strip()}%"
        query = query.where(
            (Transaction.payee_merchant.ilike(s))
            | (Transaction.vpa.ilike(s))
            | (Transaction.description.ilike(s))
            | (Transaction.upi_ref.ilike(s))
            | (Transaction.notes.ilike(s))
            | (Account.account_name.ilike(s))
            | (Account.bank_name.ilike(s))
            | (Account.account_number_mask.ilike(s))
        )

    if category_id:
        clean_cat = category_id.strip()
        if clean_cat.lower() == "uncategorized":
            query = query.where(Transaction.category_id.is_(None))
        else:
            query = query.where(Transaction.category_id == clean_cat)
    if merchant and merchant.strip():
        query = query.where(Transaction.payee_merchant.ilike(f"%{merchant.strip()}%"))
    if is_flagged is not None:
        query = query.where(Transaction.is_flagged == is_flagged)
    if needs_review is not None:
        query = query.where(Transaction.needs_review == needs_review)
    if category_review_status:
        query = query.where(Transaction.category_review_status == category_review_status.strip().lower())
    if anomaly_only:
        query = query.where(Transaction.anomaly_severity.isnot(None))
    if status_filter:
        query = query.where(Transaction.status == status_filter.strip().lower())
    if source:
        query = query.where(Transaction.source == source.strip().lower())
    if raw_ingest_id:
        query = query.where(Transaction.raw_ingest_id == raw_ingest_id)
    if txn_type:
        norm_type = txn_type.strip().lower()
        if norm_type == "expense":
            norm_type = "debit"
        elif norm_type == "income":
            norm_type = "credit"
        query = query.where(Transaction.direction == norm_type)

    effective_min_minor = (
        min_amount_minor
        if min_amount_minor is not None
        else (rupees_to_paise(min_amount) if min_amount is not None else None)
    )
    effective_max_minor = (
        max_amount_minor
        if max_amount_minor is not None
        else (rupees_to_paise(max_amount) if max_amount is not None else None)
    )
    if effective_min_minor is not None:
        query = query.where(Transaction.amount_minor >= effective_min_minor)
    if effective_max_minor is not None:
        query = query.where(Transaction.amount_minor <= effective_max_minor)

    if start_date:
        dt = _parse_filter_date(start_date, end_of_day=False)
        query = query.where(Transaction.date >= dt)
    if end_date:
        dt = _parse_filter_date(end_date, end_of_day=True)
        query = query.where(Transaction.date <= dt)

    return query


@router.get("/")
async def get_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    account_id: Optional[str] = Query(None),
    ownership_type: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    category_id: Optional[str] = Query(None),
    merchant: Optional[str] = Query(None),
    is_flagged: Optional[bool] = Query(None),
    needs_review: Optional[bool] = Query(None),
    category_review_status: Optional[str] = Query(None),
    anomaly_only: Optional[bool] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    source: Optional[str] = Query(None),
    raw_ingest_id: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    txn_type: Optional[str] = Query(None),
    min_amount_minor: Optional[int] = Query(None, ge=0),
    max_amount_minor: Optional[int] = Query(None, ge=0),
    min_amount: Optional[float] = Query(None, ge=0),
    max_amount: Optional[float] = Query(None, ge=0),
    sort_by: Literal["date_desc", "date_asc", "amount_desc", "amount_asc"] = Query("date_desc"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    query = _build_filtered_transactions_query(
        workspace_id=ctx.workspace.id,
        account_id=account_id,
        ownership_type=ownership_type,
        account_type=account_type,
        search=search,
        category_id=category_id,
        merchant=merchant,
        is_flagged=is_flagged,
        needs_review=needs_review,
        category_review_status=category_review_status,
        anomaly_only=anomaly_only,
        status_filter=status_filter,
        source=source,
        raw_ingest_id=raw_ingest_id,
        start_date=start_date,
        end_date=end_date,
        txn_type=txn_type,
        min_amount_minor=min_amount_minor,
        max_amount_minor=max_amount_minor,
        min_amount=min_amount,
        max_amount=max_amount,
    )

    filtered_subq = query.with_only_columns(
        Transaction.id,
        Transaction.direction,
        Transaction.amount_minor,
        Transaction.status,
    ).subquery()

    agg_row = (
        await db.execute(
            select(
                func.count(filtered_subq.c.id),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                (filtered_subq.c.direction == "debit") & (filtered_subq.c.status != "reversed"),
                                filtered_subq.c.amount_minor,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                (filtered_subq.c.direction == "credit") & (filtered_subq.c.status != "reversed"),
                                filtered_subq.c.amount_minor,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
        )
    ).first()

    total_count = int(agg_row[0] or 0) if agg_row else 0
    total_debit_minor = int(agg_row[1] or 0) if agg_row else 0
    total_credit_minor = int(agg_row[2] or 0) if agg_row else 0

    order_clauses = {
        "date_desc": (Transaction.date.desc(), Transaction.created_at.desc()),
        "date_asc": (Transaction.date.asc(), Transaction.created_at.asc()),
        "amount_desc": (Transaction.amount_minor.desc(), Transaction.date.desc()),
        "amount_asc": (Transaction.amount_minor.asc(), Transaction.date.desc()),
    }[sort_by]

    offset = (page - 1) * limit
    paged_query = query.order_by(*order_clauses).offset(offset).limit(limit)
    transactions = (await db.execute(paged_query)).scalars().all()

    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c for c in cat_res.scalars().all()}

    acc_res = await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id))
    acc_map = {a.id: a for a in acc_res.scalars().all()}

    items = []
    for tx in transactions:
        cat = cat_map.get(tx.category_id)
        sugg_cat = cat_map.get(tx.suggested_category_id)
        acc = acc_map.get(tx.account_id)
        signed_minor = tx.signed_amount_minor
        items.append(
            {
                "id": tx.id,
                "workspace_id": tx.workspace_id,
                "account_id": tx.account_id,
                "account": (
                    {
                        "id": acc.id,
                        "account_name": acc.account_name,
                        "bank_name": acc.bank_name,
                        "account_number_mask": acc.account_number_mask,
                        "account_type": acc.account_type,
                        "ownership_type": acc.ownership_type,
                    }
                    if acc
                    else None
                ),
                "raw_ingest_id": tx.raw_ingest_id,
                "date": tx.date.isoformat(),
                "amount_minor": tx.amount_minor,
                "signed_amount_minor": signed_minor,
                "amount": paise_to_rupees(signed_minor),
                "balance_after_minor": tx.balance_after_minor,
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
                "category_review_status": tx.category_review_status,
                "suggested_category_id": tx.suggested_category_id,
                "suggested_category": (
                    {
                        "id": sugg_cat.id,
                        "name": sugg_cat.name,
                        "color": sugg_cat.color,
                        "icon": sugg_cat.icon,
                    }
                    if sugg_cat
                    else None
                ),
                "category_alternatives": tx.category_alternatives,
                "explanation_text": tx.explanation_text,
                "anomaly_score": tx.anomaly_score,
                "anomaly_severity": tx.anomaly_severity,
                "anomaly_explanation": tx.anomaly_explanation,
                "anomaly_evidence": tx.anomaly_evidence,
                "anomaly_detected_at": tx.anomaly_detected_at.isoformat() if tx.anomaly_detected_at else None,
                "anomaly_review_status": tx.anomaly_review_status,
                "status": tx.status,
                "is_flagged": tx.is_flagged,
                "flag_type": tx.flag_type,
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
        "summary": {
            "total_debit_minor": total_debit_minor,
            "total_credit_minor": total_credit_minor,
            "net_minor": total_credit_minor - total_debit_minor,
        },
    }


@router.get("/category-review")
async def list_category_review_queue(
    account_id: Optional[str] = Query(None),
    review_status: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """List transactions needing category confirmation or manual review (independent of duplicate flags)."""
    stmt = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.is_deleted == False,
        Transaction.status != "reversed",
        Transaction.needs_review == True,
    )
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if review_status:
        stmt = stmt.where(Transaction.category_review_status == review_status.strip().lower())
    else:
        stmt = stmt.where(Transaction.category_review_status.in_(["suggested", "needs_review"]))

    rows = (await db.execute(stmt.order_by(Transaction.date.desc(), Transaction.created_at.desc()))).scalars().all()
    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c for c in cat_res.scalars().all()}

    items = []
    for tx in rows:
        sugg = cat_map.get(tx.suggested_category_id)
        items.append(
            {
                **serialize_transaction(tx),
                "suggested_category": (
                    {"id": sugg.id, "name": sugg.name, "color": sugg.color, "icon": sugg.icon} if sugg else None
                ),
            }
        )
    return {"workspace_id": ctx.workspace.id, "total": len(items), "items": items}


@router.post("/categorize-batch")
async def categorize_batch_endpoint(
    req: BatchCategorizeRequest = BatchCategorizeRequest(),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot batch-categorize transactions")
    return await categorize_uncategorized_batch(
        db,
        workspace=ctx.workspace,
        user_id=ctx.user.id,
        transaction_ids=req.transaction_ids,
        raw_ingest_id=req.raw_ingest_id,
        include_suggested=req.include_suggested,
    )


@router.get("/{transaction_id}/category-suggestion")
async def get_transaction_category_suggestion(
    transaction_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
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

    cat_ctx = await load_workspace_categorization_context(db, ctx.workspace.id)
    suggestion = classify_with_context(
        cat_ctx,
        payee_merchant=tx.payee_merchant,
        vpa=tx.vpa,
        description=tx.description or "",
        direction=tx.direction,
        explicit_category_id=tx.category_id if tx.source == "user" else None,
    )
    return {
        "transaction_id": tx.id,
        "workspace_id": ctx.workspace.id,
        "current_category_id": tx.category_id,
        "current_review_status": tx.category_review_status,
        **suggestion,
    }


@router.post("/{transaction_id}/review-category")
async def review_transaction_category(
    transaction_id: str,
    req: ReviewCategoryRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot review transaction categories")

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
    if tx.status == "reversed":
        raise HTTPException(status_code=409, detail="Reversed transactions cannot be recategorized")

    old_cat_id = tx.category_id
    selected_cat: Optional[Category] = None
    now = datetime.now(timezone.utc)

    if req.action == "mark_uncategorized":
        tx.category_id = None
        tx.source = "user"
        tx.confidence = 0.0
        tx.category_review_status = "needs_review"
        tx.needs_review = True
        tx.explanation_text = req.notes or "Marked uncategorized for review by user."
    else:
        target_cat_id = req.category_id or (tx.suggested_category_id if req.action == "accept_suggestion" else None)
        if not target_cat_id:
            raise HTTPException(status_code=422, detail="No category_id or pending suggestion available to confirm.")

        selected_cat = (
            await db.execute(
                select(Category).where(
                    Category.id == target_cat_id,
                    (Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id),
                )
            )
        ).scalars().first()
        if not selected_cat:
            raise HTTPException(status_code=404, detail="Category not found in active workspace")

        tx.category_id = selected_cat.id
        tx.suggested_category_id = None
        tx.source = "user"
        tx.confidence = 1.0
        tx.category_review_status = "manual"
        tx.needs_review = False
        tx.explanation_text = (
            f"User accepted AI suggestion '{selected_cat.name}'."
            if req.action == "accept_suggestion"
            else f"Manually categorized as '{selected_cat.name}' by user."
        )

        if req.remember_rule and (tx.payee_merchant or tx.vpa):
            match_pattern = tx.vpa if tx.vpa else normalize_merchant_name(tx.payee_merchant)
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
                rule.category_id = selected_cat.id
            else:
                db.add(
                    MerchantRule(
                        workspace_id=ctx.workspace.id,
                        user_id=ctx.user.id,
                        match_pattern=match_pattern,
                        match_type=match_type,
                        category_id=selected_cat.id,
                        priority=1,
                    )
                )

    if req.notes is not None:
        tx.notes = req.notes
    tx.updated_at = now

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="REVIEW_TRANSACTION_CATEGORY",
            entity_type="transaction",
            entity_id=tx.id,
            old_values={"category_id": old_cat_id},
            new_values={
                "action": req.action,
                "category_id": tx.category_id,
                "remember_rule": req.remember_rule,
            },
        )
    )
    await db.commit()
    await db.refresh(tx)
    return {
        "success": True,
        "action": req.action,
        "transaction": {
            **serialize_transaction(tx),
            "category": (
                {
                    "id": selected_cat.id,
                    "name": selected_cat.name,
                    "color": selected_cat.color,
                    "icon": selected_cat.icon,
                }
                if selected_cat
                else None
            ),
        },
    }


@router.get("/duplicates")
async def list_transaction_duplicates(
    account_id: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.is_deleted == False,
        Transaction.status != "reversed",
        Transaction.is_flagged == True,
        Transaction.flag_type == "duplicate_candidate",
    )
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    rows = (await db.execute(stmt.order_by(Transaction.date.desc(), Transaction.created_at.desc()))).scalars().all()
    return {
        "workspace_id": ctx.workspace.id,
        "total": len(rows),
        "items": [
            {
                **serialize_transaction(tx),
                "flag_type": tx.flag_type,
                "flag_reason": tx.flag_reason,
                "raw_ingest_id": tx.raw_ingest_id,
            }
            for tx in rows
        ],
    }


@router.post("/{transaction_id}/review-duplicate")
async def resolve_duplicate_candidate(
    transaction_id: str,
    req: ReviewDuplicateRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot review duplicate transactions")
    if ctx.membership.role == "minor_member" and req.decision == "discard":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Minor members cannot discard/reverse posted transactions.",
        )

    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    try:
        status_code, body, replayed = await review_duplicate_transaction(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            transaction_id=transaction_id,
            decision=req.decision,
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
    if tx.status == "reversed":
        raise HTTPException(status_code=409, detail="Reversed transactions cannot be recategorized")

    old_cat_id = tx.category_id
    selected_cat = None
    if req.category_id:
        selected_cat = (
            await db.execute(
                select(Category).where(
                    Category.id == req.category_id,
                    (Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id),
                )
            )
        ).scalars().first()
        if not selected_cat:
            raise HTTPException(status_code=404, detail="Category not found in active workspace")

        tx.category_id = selected_cat.id
        tx.suggested_category_id = None
        tx.source = "user"
        tx.confidence = 1.0
        tx.category_review_status = "manual"
        tx.needs_review = False
        tx.explanation_text = f"Manually categorized as '{selected_cat.name}' by user."

        if req.remember_rule and (tx.payee_merchant or tx.vpa):
            match_pattern = tx.vpa if tx.vpa else normalize_merchant_name(tx.payee_merchant)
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
                rule.category_id = selected_cat.id
            else:
                db.add(
                    MerchantRule(
                        workspace_id=ctx.workspace.id,
                        user_id=ctx.user.id,
                        match_pattern=match_pattern,
                        match_type=match_type,
                        category_id=selected_cat.id,
                        priority=1,
                    )
                )

    if req.resolve_review:
        # Resolve category review without silently clearing duplicate_candidate flags
        tx.needs_review = False
        if tx.category_review_status in {"suggested", "needs_review"}:
            tx.category_review_status = "manual" if tx.category_id else "auto"

    if req.notes is not None:
        tx.notes = req.notes
    if req.tags is not None:
        tx.tags = req.tags
    tx.updated_at = datetime.now(timezone.utc)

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
    await db.refresh(tx)
    return {
        "success": True,
        "message": "Transaction updated successfully",
        "transaction": {
            **serialize_transaction(tx),
            "category": (
                {
                    "id": selected_cat.id,
                    "name": selected_cat.name,
                    "color": selected_cat.color,
                    "icon": selected_cat.icon,
                }
                if selected_cat
                else None
            ),
        },
    }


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
    account_id: Optional[str] = Query(None),
    ownership_type: Optional[str] = Query(None),
    account_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    category_id: Optional[str] = Query(None),
    merchant: Optional[str] = Query(None),
    is_flagged: Optional[bool] = Query(None),
    needs_review: Optional[bool] = Query(None),
    anomaly_only: Optional[bool] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    txn_type: Optional[str] = Query(None),
    min_amount: Optional[float] = Query(None, ge=0),
    max_amount: Optional[float] = Query(None, ge=0),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    query = _build_filtered_transactions_query(
        workspace_id=ctx.workspace.id,
        account_id=account_id,
        ownership_type=ownership_type,
        account_type=account_type,
        search=search,
        category_id=category_id,
        merchant=merchant,
        is_flagged=is_flagged,
        needs_review=needs_review,
        anomaly_only=anomaly_only,
        status_filter=status_filter,
        txn_type=txn_type,
        min_amount=min_amount,
        max_amount=max_amount,
        start_date=start_date,
        end_date=end_date,
    ).order_by(Transaction.date.desc(), Transaction.created_at.desc())

    transactions = (await db.execute(query)).scalars().all()
    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    cat_map = {c.id: c.name for c in cat_res.scalars().all()}
    acc_res = await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id))
    acc_map = {a.id: a for a in acc_res.scalars().all()}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Transaction ID",
            "Date",
            "Account Name",
            "Bank Name",
            "Account Mask",
            "Account Type",
            "Ownership",
            "Merchant / Payee",
            "UPI Reference (RRN)",
            "VPA",
            "Description",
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
        acc = acc_map.get(tx.account_id)
        writer.writerow(
            [
                tx.id,
                tx.date.strftime("%Y-%m-%d"),
                acc.account_name if acc else "",
                acc.bank_name if acc else "",
                acc.account_number_mask if acc else "",
                acc.account_type if acc else "",
                acc.ownership_type if acc else "",
                tx.payee_merchant,
                tx.upi_ref or "",
                tx.vpa or "",
                tx.description or "",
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
            "Content-Disposition": f"attachment; filename=finsight_transactions_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
        },
    )


@router.post("/{tx_id}/review-anomaly")
async def review_transaction_anomaly(
    tx_id: str,
    req: ReviewAnomalyRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    """
    Resolve an automatic anomaly finding independently from category_review_status
    and duplicate_review_status. Never alters balances or classification history.
    """
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=403, detail="Viewers cannot resolve anomaly reviews.")

    tx = (
        await db.execute(
            select(Transaction).where(
                Transaction.id == tx_id,
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
            )
        )
    ).scalars().first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found in active workspace.")

    prev_status = tx.anomaly_review_status
    tx.anomaly_review_status = req.decision
    if req.notes:
        tx.notes = f"{tx.notes} | Anomaly Review: {req.notes}".strip(" |") if tx.notes else f"Anomaly Review: {req.notes}"
    tx.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="ANOMALY_REVIEW_UPDATED",
            entity_type="transaction",
            entity_id=tx.id,
            old_values={"anomaly_review_status": prev_status},
            new_values={"anomaly_review_status": req.decision, "notes": req.notes},
        )
    )
    await db.commit()
    await db.refresh(tx)
    return {
        "success": True,
        "transaction": serialize_transaction(tx),
    }
