from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import (
    WorkspaceContext,
    get_path_workspace_context,
    require_workspace_role,
)
from app.db.session import get_db
from app.models.entities import LedgerEntry, Transaction
from app.services.ledger_service import (
    LedgerServiceError,
    post_transaction,
    reverse_transaction,
    serialize_ledger_entry,
    serialize_transaction,
    transfer_between_accounts,
)

router = APIRouter(prefix="/workspaces", tags=["Workspace Ledger & Transactions"])


def _require_idempotency_key(raw: Optional[str]) -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_IDEMPOTENCY_KEY",
                "message": "Idempotency-Key header is required for financial ledger mutations.",
            },
        )
    if len(cleaned) > 128:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_IDEMPOTENCY_KEY",
                "message": "Idempotency-Key header must not exceed 128 characters.",
            },
        )
    return cleaned


def _parse_optional_date(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid date format; expected YYYY-MM-DD or ISO-8601 timestamp.",
            ) from exc


class PostTransactionRequest(BaseModel):
    account_id: str
    direction: Literal["income", "expense", "credit", "debit"]
    amount_minor: int = Field(..., gt=0, description="Authoritative positive amount in paise")
    payee_merchant: str = Field(..., min_length=1, max_length=255)
    category_id: Optional[str] = None
    date: Optional[str] = None
    description: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = Field(None, max_length=1000)
    upi_ref: Optional[str] = Field(None, max_length=100)
    vpa: Optional[str] = Field(None, max_length=150)
    allow_negative_balance: bool = False


class InternalTransferRequest(BaseModel):
    from_account_id: str
    to_account_id: str
    amount_minor: int = Field(..., gt=0, description="Transfer amount in integer paise")
    notes: Optional[str] = Field(None, max_length=1000)
    date: Optional[str] = None


class ReverseTransactionRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


@router.get("/{ws_id}/transactions")
async def list_workspace_transactions(
    account_id: Optional[str] = Query(None),
    category_id: Optional[str] = Query(None),
    merchant: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    is_flagged: Optional[bool] = Query(None),
    needs_review: Optional[bool] = Query(None),
    raw_ingest_id: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    min_amount_minor: Optional[int] = Query(None, ge=0),
    max_amount_minor: Optional[int] = Query(None, ge=0),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction).where(
        Transaction.workspace_id == ctx.workspace.id,
        Transaction.is_deleted == False,
    )
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if category_id:
        stmt = stmt.where(Transaction.category_id == category_id)
    if merchant:
        stmt = stmt.where(Transaction.payee_merchant.ilike(f"%{merchant.strip()}%"))
    if direction:
        norm_dir = direction.strip().lower()
        if norm_dir == "expense":
            norm_dir = "debit"
        elif norm_dir == "income":
            norm_dir = "credit"
        stmt = stmt.where(Transaction.direction == norm_dir)
    if status_filter:
        stmt = stmt.where(Transaction.status == status_filter.strip().lower())
    if is_flagged is not None:
        stmt = stmt.where(Transaction.is_flagged == is_flagged)
    if needs_review is not None:
        stmt = stmt.where(Transaction.needs_review == needs_review)
    if raw_ingest_id:
        stmt = stmt.where(Transaction.raw_ingest_id == raw_ingest_id)
    if min_amount_minor is not None:
        stmt = stmt.where(Transaction.amount_minor >= min_amount_minor)
    if max_amount_minor is not None:
        stmt = stmt.where(Transaction.amount_minor <= max_amount_minor)
    if start_date:
        start_dt = _parse_optional_date(start_date)
        if start_dt:
            stmt = stmt.where(Transaction.date >= start_dt)
    if end_date:
        end_dt = _parse_optional_date(end_date)
        if end_dt:
            if len(end_date.strip()) == 10:
                end_dt = end_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            stmt = stmt.where(Transaction.date <= end_dt)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            Transaction.payee_merchant.ilike(pattern)
            | Transaction.description.ilike(pattern)
            | Transaction.upi_ref.ilike(pattern)
        )

    total_count = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0
    rows = (
        await db.execute(
            stmt.order_by(Transaction.date.desc(), Transaction.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).scalars().all()

    return {
        "workspace_id": ctx.workspace.id,
        "total_count": int(total_count),
        "page": page,
        "limit": limit,
        "items": [serialize_transaction(t) for t in rows],
    }


@router.post("/{ws_id}/manual-transactions", status_code=status.HTTP_201_CREATED)
async def create_workspace_manual_transaction(
    req: PostTransactionRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(
        require_workspace_role({"owner", "parent_guardian", "business_manager", "minor_member"})
    ),
    db: AsyncSession = Depends(get_db),
):
    key = _require_idempotency_key(idempotency_key)
    tx_dt = _parse_optional_date(req.date)

    # Minor members may not create self-credits or request negative balances
    if ctx.membership.role == "minor_member":
        if req.allow_negative_balance:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Minor members are not authorized to enable negative balance overdrafts.",
            )
        if req.direction in {"income", "credit"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Minor members cannot post unverified income credits; ask a Parent guardian.",
            )

    try:
        status_code, body, replayed = await post_transaction(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            account_id=req.account_id,
            direction=req.direction,
            amount_minor=req.amount_minor,
            payee_merchant=req.payee_merchant,
            category_id=req.category_id,
            tx_date=tx_dt,
            description=req.description,
            notes=req.notes,
            upi_ref=req.upi_ref,
            vpa=req.vpa,
            source="manual",
            allow_negative_balance=req.allow_negative_balance,
            idempotency_key=key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{ws_id}/transfers", status_code=status.HTTP_201_CREATED)
async def create_workspace_transfer(
    req: InternalTransferRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(
        require_workspace_role({"owner", "parent_guardian", "business_manager", "minor_member"})
    ),
    db: AsyncSession = Depends(get_db),
):
    key = _require_idempotency_key(idempotency_key)
    tx_dt = _parse_optional_date(req.date)

    try:
        status_code, body, replayed = await transfer_between_accounts(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            from_account_id=req.from_account_id,
            to_account_id=req.to_account_id,
            amount_minor=req.amount_minor,
            notes=req.notes,
            tx_date=tx_dt,
            idempotency_key=key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{ws_id}/transactions/{tx_id}/reverse")
async def reverse_workspace_transaction(
    tx_id: str,
    req: ReverseTransactionRequest = ReverseTransactionRequest(),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(
        require_workspace_role({"owner", "parent_guardian", "business_manager"})
    ),
    db: AsyncSession = Depends(get_db),
):
    key = _require_idempotency_key(idempotency_key)

    try:
        status_code, body, replayed = await reverse_transaction(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            transaction_id=tx_id,
            reason=req.reason,
            idempotency_key=key,
        )
    except LedgerServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/{ws_id}/ledger")
async def list_workspace_ledger(
    account_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_path_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(LedgerEntry).where(LedgerEntry.workspace_id == ctx.workspace.id)
    if account_id:
        stmt = stmt.where(LedgerEntry.account_id == account_id)

    total_count = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0
    rows = (
        await db.execute(
            stmt.order_by(LedgerEntry.created_at.desc()).offset((page - 1) * limit).limit(limit)
        )
    ).scalars().all()

    return {
        "workspace_id": ctx.workspace.id,
        "total_count": int(total_count),
        "page": page,
        "limit": limit,
        "entries": [serialize_ledger_entry(e) for e in rows],
    }
