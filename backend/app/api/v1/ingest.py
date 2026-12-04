import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import WorkspaceContext, get_active_workspace_context
from app.core.config import settings
from app.core.money import paise_to_rupees, rupees_to_paise
from app.db.session import get_db
from app.models.entities import Account, AuditLog, Category, RawIngest, Transaction, Workspace
from app.services.integrations.account_aggregator import aa_service
from app.services.integrations.webhooks import process_razorpay_webhook_payload
from app.services.parsers.bank_parsers import parse_bank_statement
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/ingest", tags=["Ingest Center"])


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


@router.post("/upload")
async def upload_statement(
    file: UploadFile = File(...),
    account_id: Optional[str] = Form(None),
    bank_override: Optional[str] = Form(None),
    dry_run: bool = Form(False),
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot ingest statements")

    contents = await file.read()
    file_name = file.filename or "statement.csv"
    ext = file_name.split(".")[-1].lower()
    if ext not in ["csv", "xlsx", "xls"]:
        raise HTTPException(status_code=400, detail="Only CSV and Excel (.xlsx, .xls) files are supported")

    target_account_id = account_id
    if target_account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == target_account_id, Account.workspace_id == ctx.workspace.id)
            )
        ).scalars().first()
        if not acc:
            raise HTTPException(status_code=403, detail="Account does not belong to active workspace")
    else:
        acc = (
            await db.execute(select(Account).where(Account.workspace_id == ctx.workspace.id))
        ).scalars().first()
        if not acc:
            acc = Account(
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                account_name="Primary Workspace Account",
                account_number_mask="XX-PRIMARY",
                bank_name="Default Account",
                account_type="savings",
                available_balance_minor=0,
                posted_balance_minor=0,
                is_simulated=True,
            )
            db.add(acc)
            await db.flush()
        target_account_id = acc.id

    try:
        detected_bank, parsed_rows = parse_bank_statement(
            file_bytes=contents,
            file_type="csv" if ext == "csv" else "excel",
            user_id=ctx.user.id,
            account_id=target_account_id,
            bank_override=bank_override,
        )
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse statement: {str(e)}")

    if not parsed_rows:
        raise HTTPException(status_code=400, detail="No valid transaction rows found in file")

    hashes = [r.dedupe_hash for r in parsed_rows]
    existing_hashes = set(
        (
            await db.execute(
                select(Transaction.dedupe_hash).where(
                    Transaction.workspace_id == ctx.workspace.id,
                    Transaction.dedupe_hash.in_(hashes),
                    Transaction.is_deleted == False,
                )
            )
        )
        .scalars()
        .all()
    )

    new_rows = [r for r in parsed_rows if r.dedupe_hash not in existing_hashes]
    duplicate_rows = [r for r in parsed_rows if r.dedupe_hash in existing_hashes]

    if dry_run:
        return {
            "dry_run": True,
            "workspace_id": ctx.workspace.id,
            "detected_bank": detected_bank,
            "total_rows": len(parsed_rows),
            "new_rows_count": len(new_rows),
            "duplicate_rows_count": len(duplicate_rows),
            "sample_new_rows": [r.model_dump() if hasattr(r, "model_dump") else r.dict() for r in new_rows[:5]],
            "sample_duplicates": [r.model_dump() if hasattr(r, "model_dump") else r.dict() for r in duplicate_rows[:3]],
        }

    raw_ingest = RawIngest(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        account_id=target_account_id,
        file_name=file_name,
        file_type=ext,
        bank_detected=detected_bank,
        raw_content=contents.decode("utf-8", errors="ignore")[:200000],
        row_count=len(new_rows),
        status="processed",
    )
    db.add(raw_ingest)
    await db.flush()

    cat_res = await db.execute(
        select(Category).where((Category.workspace_id == None) | (Category.workspace_id == ctx.workspace.id))
    )
    categories = {c.name.lower(): c.id for c in cat_res.scalars().all()}
    fallback_cat_id = categories.get("food & dining") or (list(categories.values())[0] if categories else None)

    inserted_txs = []
    for row in new_rows:
        cat_id = (
            categories[row.suggested_category.lower()]
            if row.suggested_category and row.suggested_category.lower() in categories
            else fallback_cat_id
        )
        signed_minor = rupees_to_paise(row.amount)
        direction = "credit" if signed_minor >= 0 else "debit"
        tx_date = row.date if row.date.tzinfo else row.date.replace(tzinfo=timezone.utc)

        tx = Transaction(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            account_id=target_account_id,
            category_id=cat_id,
            raw_ingest_id=raw_ingest.id,
            amount_minor=abs(signed_minor),
            direction=direction,
            txn_type=direction,
            currency="INR",
            balance_after_minor=rupees_to_paise(row.balance_after) if row.balance_after is not None else None,
            date=tx_date,
            payee_merchant=row.payee_merchant,
            upi_ref=row.upi_ref,
            vpa=row.vpa,
            description=row.description,
            source="rule" if row.vpa else "keyword",
            confidence=row.confidence,
            needs_review=row.confidence < 0.70,
            status="succeeded",
            dedupe_hash=row.dedupe_hash,
            is_deleted=False,
        )
        db.add(tx)
        inserted_txs.append(tx)

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="IMPORT_STATEMENT",
            entity_type="raw_ingest",
            entity_id=raw_ingest.id,
            new_values={
                "file_name": file_name,
                "bank": detected_bank,
                "rows_inserted": len(inserted_txs),
                "duplicates_skipped": len(duplicate_rows),
            },
        )
    )
    await db.commit()

    return {
        "success": True,
        "workspace_id": ctx.workspace.id,
        "ingest_id": raw_ingest.id,
        "bank_detected": detected_bank,
        "total_parsed": len(parsed_rows),
        "inserted_count": len(inserted_txs),
        "duplicate_count": len(duplicate_rows),
        "message": f"Successfully imported {len(inserted_txs)} transactions from {detected_bank} statement.",
    }


@router.get("/history")
async def get_ingest_history(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    ingests = (
        await db.execute(
            select(RawIngest)
            .where(RawIngest.workspace_id == ctx.workspace.id)
            .order_by(RawIngest.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": ing.id,
            "workspace_id": ing.workspace_id,
            "file_name": ing.file_name,
            "file_type": ing.file_type,
            "bank_detected": ing.bank_detected,
            "row_count": ing.row_count,
            "status": ing.status,
            "created_at": ing.created_at.isoformat(),
        }
        for ing in ingests
    ]


@router.post("/undo/{ingest_id}")
async def undo_import(
    ingest_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot undo imports")

    raw_ingest = (
        await db.execute(
            select(RawIngest).where(RawIngest.id == ingest_id, RawIngest.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not raw_ingest:
        raise HTTPException(status_code=404, detail="Ingest batch not found")
    if raw_ingest.status == "rolled_back":
        raise HTTPException(status_code=400, detail="This statement import has already been rolled back")

    await db.execute(
        update(Transaction)
        .where(Transaction.raw_ingest_id == ingest_id, Transaction.workspace_id == ctx.workspace.id)
        .values(is_deleted=True)
    )
    raw_ingest.status = "rolled_back"

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="UNDO_IMPORT",
            entity_type="raw_ingest",
            entity_id=ingest_id,
            new_values={"status": "rolled_back"},
        )
    )
    await db.commit()
    return {"success": True, "message": f"Statement import '{raw_ingest.file_name}' was rolled back successfully."}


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
