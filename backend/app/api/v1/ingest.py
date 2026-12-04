import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.config import settings
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import Account, Category, RawIngest, Transaction, Workspace
from app.services.import_service import create_import_preview
from app.services.integrations.account_aggregator import aa_service
from app.services.integrations.webhooks import process_razorpay_webhook_payload
from app.services.ledger_service import (
    LedgerServiceError,
    commit_import_batch,
    reverse_import_batch,
    serialize_transaction,
)
from app.services.parent_minor_policy import evaluate_minor_spending_policy
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/ingest", tags=["Ingest Center"])


class ConfirmImportRequest(BaseModel):
    apply_to_balance: Optional[bool] = None
    skip_exact_duplicates: bool = True
    ambiguous_decisions: Dict[str, Literal["include", "skip"]] = Field(default_factory=dict)


class ReverseImportRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class ManualEntryRequest(BaseModel):
    account_id: Optional[str] = None
    date: str
    payee_merchant: str
    amount: float
    txn_type: str  # debit, credit
    category_id: Optional[str] = None
    upi_ref: Optional[str] = None
    vpa: Optional[str] = None
    notes: Optional[str] = None


def _handle_ledger_err(exc: LedgerServiceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message, "details": exc.details},
    )


@router.post("/upload")
async def upload_statement(
    file: UploadFile = File(...),
    account_id: Optional[str] = Form(None),
    bank_override: Optional[str] = Form(None),
    dry_run: bool = Form(True),
    apply_to_balance: Optional[bool] = Form(None),
    skip_exact_duplicates: bool = Form(True),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot ingest statements")
    if not dry_run and ctx.membership.role == "minor_member" and apply_to_balance:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Minor members cannot directly mutate ledger balances via statement imports.",
        )

    contents = await file.read()
    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None

    try:
        preview = await create_import_preview(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            file_name=file.filename,
            file_bytes=contents,
            account_id=account_id,
            bank_override=bank_override,
        )
    except LedgerServiceError as exc:
        raise _handle_ledger_err(exc) from exc

    if dry_run:
        return preview

    try:
        status_code, body, replayed = await commit_import_batch(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            ingest_id=preview["ingest_id"],
            apply_to_balance=apply_to_balance,
            skip_exact_duplicates=skip_exact_duplicates,
            idempotency_key=clean_key,
        )
    except LedgerServiceError as exc:
        raise _handle_ledger_err(exc) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{ingest_id}/confirm")
async def confirm_import(
    ingest_id: str,
    req: ConfirmImportRequest = Body(default_factory=ConfirmImportRequest),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot confirm statement imports")
    if ctx.membership.role == "minor_member" and req.apply_to_balance:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Minor members cannot directly mutate ledger balances via statement imports.",
        )

    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    try:
        status_code, body, replayed = await commit_import_batch(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            ingest_id=ingest_id,
            apply_to_balance=req.apply_to_balance,
            skip_exact_duplicates=req.skip_exact_duplicates,
            ambiguous_decisions=req.ambiguous_decisions,
            idempotency_key=clean_key,
        )
    except LedgerServiceError as exc:
        raise _handle_ledger_err(exc) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/history")
async def get_ingest_history(
    account_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RawIngest).where(RawIngest.workspace_id == ctx.workspace.id)
    if account_id:
        stmt = stmt.where(RawIngest.account_id == account_id)
    if status_filter:
        stmt = stmt.where(RawIngest.status == status_filter.strip().lower())

    ingests = (await db.execute(stmt.order_by(RawIngest.created_at.desc()))).scalars().all()
    return [
        {
            "id": ing.id,
            "workspace_id": ing.workspace_id,
            "account_id": ing.account_id,
            "file_name": ing.file_name,
            "file_type": ing.file_type,
            "file_sha256": ing.file_sha256,
            "bank_detected": ing.bank_detected,
            "apply_to_balance": ing.apply_to_balance,
            "total_rows": ing.total_rows,
            "row_count": ing.row_count,
            "duplicate_count": ing.duplicate_count,
            "ambiguous_count": ing.ambiguous_count,
            "status": ing.status,
            "confirmed_at": ing.confirmed_at.isoformat() if ing.confirmed_at else None,
            "reversed_at": ing.reversed_at.isoformat() if ing.reversed_at else None,
            "created_at": ing.created_at.isoformat(),
        }
        for ing in ingests
    ]


@router.get("/duplicates")
async def list_duplicate_candidates(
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


@router.get("/{ingest_id}")
async def get_ingest_detail(
    ingest_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    ing = (
        await db.execute(
            select(RawIngest).where(RawIngest.id == ingest_id, RawIngest.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingest batch not found")

    txs = (
        await db.execute(
            select(Transaction)
            .where(Transaction.raw_ingest_id == ing.id, Transaction.workspace_id == ctx.workspace.id)
            .order_by(Transaction.date.asc(), Transaction.created_at.asc())
        )
    ).scalars().all()

    return {
        "id": ing.id,
        "workspace_id": ing.workspace_id,
        "account_id": ing.account_id,
        "file_name": ing.file_name,
        "file_type": ing.file_type,
        "file_sha256": ing.file_sha256,
        "bank_detected": ing.bank_detected,
        "apply_to_balance": ing.apply_to_balance,
        "total_rows": ing.total_rows,
        "row_count": ing.row_count,
        "duplicate_count": ing.duplicate_count,
        "ambiguous_count": ing.ambiguous_count,
        "status": ing.status,
        "confirmed_at": ing.confirmed_at.isoformat() if ing.confirmed_at else None,
        "reversed_at": ing.reversed_at.isoformat() if ing.reversed_at else None,
        "created_at": ing.created_at.isoformat(),
        "preview_rows": ing.preview_rows if ing.status == "preview" else [],
        "transactions": [serialize_transaction(t) for t in txs],
    }


async def _reverse_import_handler(
    ingest_id: str,
    reason: Optional[str],
    idempotency_key: Optional[str],
    ctx: WorkspaceContext,
    db: AsyncSession,
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot reverse imports")
    if ctx.membership.role == "minor_member":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Minor members cannot reverse import batches")

    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    try:
        status_code, body, replayed = await reverse_import_batch(
            db,
            workspace=ctx.workspace,
            user_id=ctx.user.id,
            membership_role=ctx.membership.role,
            ingest_id=ingest_id,
            reason=reason,
            idempotency_key=clean_key,
        )
    except LedgerServiceError as exc:
        raise _handle_ledger_err(exc) from exc

    headers = {"X-Idempotent-Replay": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{ingest_id}/reverse")
async def reverse_import(
    ingest_id: str,
    req: ReverseImportRequest = Body(default_factory=ReverseImportRequest),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await _reverse_import_handler(ingest_id, req.reason, idempotency_key, ctx, db)


@router.post("/undo/{ingest_id}")
async def undo_import(
    ingest_id: str,
    req: ReverseImportRequest = Body(default_factory=ReverseImportRequest),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    return await _reverse_import_handler(ingest_id, req.reason, idempotency_key, ctx, db)


@router.post("/account-aggregator/connect")
async def connect_account_aggregator(
    phone: str = Query("+91-9876543210"),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    return await aa_service.create_consent_request(user_id=ctx.user.id, phone=phone)


@router.post("/account-aggregator/fetch")
async def fetch_account_aggregator_feed(
    consent_id: str = Query(...),
    account_id: Optional[str] = Query(None),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot ingest feeds")

    target_account_id = account_id
    if not target_account_id:
        acc = (await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id))).scalars().first()
        if not acc:
            acc = Account(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                account_name="AA Sandbox Account",
                account_number_mask="XX-AA",
                bank_name="AA Sandbox",
                account_type="savings",
                available_balance_minor=0,
                posted_balance_minor=0,
                is_simulated=True,
            )
            db.add(acc)
            await db.flush()
        target_account_id = acc.id

    rows = await aa_service.fetch_financial_data(consent_id, ctx.user.id, target_account_id)
    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    categories = {c.name.lower(): c.id for c in cat_res.scalars().all()}
    fallback_cat_id = list(categories.values())[0] if categories else None

    inserted = 0
    for r in rows:
        existing = await db.execute(
            select(Transaction).where(Transaction.workspace_id == ctx.workspace.id, Transaction.dedupe_hash == r.dedupe_hash)
        )
        if existing.scalars().first():
            continue

        cat_id = categories.get(r.suggested_category.lower(), fallback_cat_id) if r.suggested_category else fallback_cat_id
        signed_minor = rupees_to_paise(r.amount)
        direction = "credit" if signed_minor >= 0 else "debit"
        tx_date = r.date if r.date.tzinfo else r.date.replace(tzinfo=timezone.utc)

        db.add(
            Transaction(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                account_id=target_account_id,
                category_id=cat_id,
                amount_minor=abs(signed_minor),
                direction=direction,
                txn_type=direction,
                currency="INR",
                date=tx_date,
                payee_merchant=r.payee_merchant,
                upi_ref=r.upi_ref,
                vpa=r.vpa,
                description=r.description,
                source="aa_mock",
                confidence=0.99,
                status="succeeded",
                dedupe_hash=r.dedupe_hash,
                is_deleted=False,
            )
        )
        inserted += 1

    await db.commit()
    return {
        "success": True,
        "provider": "Account Aggregator (Sandbox)",
        "inserted_count": inserted,
        "message": f"Synced {inserted} transactions from Account Aggregator Sandbox.",
    }


@router.post("/webhook/razorpay")
async def razorpay_business_webhook(
    request: Request,
    payload: Dict[str, Any],
    workspace_id: Optional[str] = Query(None),
    x_razorpay_signature: Optional[str] = Header(default=None, alias="X-Razorpay-Signature"),
    db: AsyncSession = Depends(get_db),
):
    """
    HMAC-verified webhook endpoint. Never accepts unsigned events or attributes
    payloads to arbitrary users.
    """
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not x_razorpay_signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Webhook signature verification required",
        )

    raw_body = await request.body()
    expected_sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, x_razorpay_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    target_ws_id = workspace_id or payload.get("workspace_id")
    if not target_ws_id:
        raise HTTPException(status_code=400, detail="Explicit target business workspace_id required")

    ws = (
        await db.execute(
            select(Workspace).where(
                Workspace.id == target_ws_id,
                Workspace.workspace_type == "business",
                Workspace.is_active == True,
            )
        )
    ).scalars().first()
    if not ws:
        raise HTTPException(status_code=404, detail="Target business workspace not found")

    acc = (await db.execute(select(Account).where(Account.workspace_id == ws.id))).scalars().first()
    if not acc:
        raise HTTPException(status_code=404, detail="No account configured for business workspace")

    try:
        _, event_type, parsed_row = process_razorpay_webhook_payload(payload, ws.owner_user_id, acc.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    existing = await db.execute(
        select(Transaction).where(Transaction.workspace_id == ws.id, Transaction.dedupe_hash == parsed_row.dedupe_hash)
    )
    if existing.scalars().first():
        return {"status": "ignored", "reason": "Duplicate webhook event already processed"}

    cat = (await db.execute(select(Category).where(Category.name == "Business Sales"))).scalars().first()
    amt_minor = abs(rupees_to_paise(parsed_row.amount))
    tx_date = parsed_row.date if parsed_row.date.tzinfo else parsed_row.date.replace(tzinfo=timezone.utc)

    db.add(
        Transaction(
            workspace_id=ws.id,
            user_id=ws.owner_user_id,
            account_id=acc.id,
            category_id=cat.id if cat else None,
            amount_minor=amt_minor,
            direction="credit",
            txn_type="credit",
            currency="INR",
            date=tx_date,
            payee_merchant=parsed_row.payee_merchant,
            upi_ref=parsed_row.upi_ref,
            vpa=parsed_row.vpa,
            description=parsed_row.description,
            source="webhook",
            confidence=1.0,
            status="succeeded",
            dedupe_hash=parsed_row.dedupe_hash,
            is_deleted=False,
        )
    )
    await db.commit()
    return {"status": "success", "event": event_type, "amount_minor": amt_minor, "amount_inr": paise_to_rupees(amt_minor)}


@router.post("/manual")
async def manual_transaction_entry(
    req: ManualEntryRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create transactions")

    if req.txn_type not in {"credit", "debit"}:
        raise HTTPException(status_code=422, detail="txn_type must be 'credit' or 'debit'")

    target_account_id = req.account_id
    if target_account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == target_account_id, Account.workspace_id == ctx.workspace.id)
            )
        ).scalars().first()
        if not acc:
            raise HTTPException(status_code=403, detail="Account does not belong to active workspace")
    else:
        acc = (await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id))).scalars().first()
        if not acc:
            acc = Account(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                account_name="Cash / Primary Account",
                account_number_mask="XX-CASH",
                bank_name="Simulated Ledger",
                account_type="cash",
                available_balance_minor=0,
                posted_balance_minor=0,
                is_simulated=True,
            )
            db.add(acc)
            await db.flush()
        target_account_id = acc.id

    try:
        tx_date = datetime.strptime(req.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        tx_date = datetime.now(timezone.utc)

    amt_minor = abs(rupees_to_paise(req.amount))
    if ctx.workspace.workspace_type == "minor" and req.txn_type == "debit":
        policy = await evaluate_minor_spending_policy(
            db,
            minor_workspace_id=ctx.workspace.id,
            amount_minor=amt_minor,
            payee_merchant=req.payee_merchant.strip(),
            vpa=req.vpa,
            description=f"Manual Entry: {req.payee_merchant}",
            category_id=req.category_id,
        )
        if not policy.allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": policy.violation_code or "SPENDING_POLICY_VIOLATION",
                    "message": policy.violation_message or "Blocked by parental spending policy.",
                    "details": policy.limits_snapshot,
                },
            )
        if policy.requires_approval:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "APPROVAL_REQUIRED",
                    "message": "Payments exceeding parental approval threshold must be submitted via /minor/payments.",
                    "details": {"approval_threshold_minor": policy.effective_threshold_minor},
                },
            )
    signed_rupees = paise_to_rupees(amt_minor if req.txn_type == "credit" else -amt_minor)
    dedupe = generate_dedupe_hash(
        user_id=ctx.user.id,
        account_id=target_account_id,
        date=tx_date.replace(tzinfo=None),
        amount=signed_rupees,
        upi_ref=req.upi_ref,
        payee=req.payee_merchant,
    )

    tx = Transaction(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        account_id=target_account_id,
        category_id=req.category_id,
        amount_minor=amt_minor,
        direction=req.txn_type,
        txn_type=req.txn_type,
        currency=ctx.workspace.currency,
        date=tx_date,
        payee_merchant=req.payee_merchant,
        upi_ref=req.upi_ref,
        vpa=req.vpa,
        description=f"Manual Entry: {req.payee_merchant}",
        source="manual",
        confidence=1.0,
        status="succeeded",
        dedupe_hash=dedupe,
        notes=req.notes,
        is_deleted=False,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)
    return {"success": True, "transaction_id": tx.id, "amount_minor": tx.amount_minor}
