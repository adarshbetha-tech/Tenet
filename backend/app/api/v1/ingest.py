import io
import json
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, delete
from pydantic import BaseModel

from app.db.session import get_db
from app.api.deps import get_current_user
from app.models.entities import User, Account, RawIngest, Transaction, Category, AuditLog
from app.services.parsers.bank_parsers import parse_bank_statement
from app.services.integrations.account_aggregator import aa_service
from app.services.integrations.webhooks import process_razorpay_webhook_payload
from app.services.parsers.base import generate_dedupe_hash

router = APIRouter(prefix="/ingest", tags=["Ingest Center"])

class ManualEntryRequest(BaseModel):
    account_id: Optional[str] = None
    date: str
    payee_merchant: str
    amount: float
    txn_type: str # debit, credit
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Parses bank statements (CSV/XLSX) for SBI, HDFC, ICICI, Axis, Indian Bank,
    or generic formats. Supports dry-run preview and stores raw payload.
    """
    contents = await file.read()
    file_name = file.filename or "statement.csv"
    ext = file_name.split(".")[-1].lower()

    if ext not in ["csv", "xlsx", "xls"]:
        raise HTTPException(status_code=400, detail="Only CSV and Excel (.xlsx, .xls) files are supported")

    # If no account specified, find or create default account
    target_account_id = account_id
    if not target_account_id:
        acc_res = await db.execute(select(Account).where(Account.user_id == current_user.id))
        acc = acc_res.scalars().first()
        if not acc:
            acc = Account(
                user_id=current_user.id,
                account_number_mask="XX-PRIMARY",
                bank_name="Default Account",
                account_type="savings",
                balance=0.0,
            )
            db.add(acc)
            await db.flush()
        target_account_id = acc.id

    # Parse rows
    try:
        detected_bank, parsed_rows = parse_bank_statement(
            file_bytes=contents,
            file_type="csv" if ext == "csv" else "excel",
            user_id=current_user.id,
            account_id=target_account_id,
            bank_override=bank_override,
        )
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse statement: {str(e)}")

    if not parsed_rows:
        raise HTTPException(status_code=400, detail="No valid transaction rows found in file")

    # Pre-fetch existing dedupe hashes to detect duplicates
    hashes = [r.dedupe_hash for r in parsed_rows]
    existing_hashes_res = await db.execute(
        select(Transaction.dedupe_hash).where(
            Transaction.user_id == current_user.id,
            Transaction.dedupe_hash.in_(hashes),
            Transaction.is_deleted == False,
        )
    )
    existing_hashes = set(existing_hashes_res.scalars().all())

    new_rows = [r for r in parsed_rows if r.dedupe_hash not in existing_hashes]
    duplicate_rows = [r for r in parsed_rows if r.dedupe_hash in existing_hashes]

    # Dry-run summary returns diff without database commit
    if dry_run:
        return {
            "dry_run": True,
            "detected_bank": detected_bank,
            "total_rows": len(parsed_rows),
            "new_rows_count": len(new_rows),
            "duplicate_rows_count": len(duplicate_rows),
            "sample_new_rows": [r.dict() for r in new_rows[:5]],
            "sample_duplicates": [r.dict() for r in duplicate_rows[:3]],
        }

    # Store raw ingested payload
    raw_ingest = RawIngest(
        user_id=current_user.id,
        account_id=target_account_id,
        file_name=file_name,
        file_type=ext,
        bank_detected=detected_bank,
        raw_content=contents.decode("utf-8", errors="ignore")[:200000], # Store raw snippet/text
        row_count=len(new_rows),
        status="processed",
    )
    db.add(raw_ingest)
    await db.flush()

    # Pre-fetch default categories for automatic mapping
    cat_res = await db.execute(select(Category))
    categories = {c.name.lower(): c.id for c in cat_res.scalars().all()}
    fallback_cat_id = categories.get("food & dining") or list(categories.values())[0] if categories else None

    # Insert transactions
    inserted_txs = []
    for row in new_rows:
        # Determine category
        cat_id = None
        if row.suggested_category and row.suggested_category.lower() in categories:
            cat_id = categories[row.suggested_category.lower()]
        else:
            cat_id = fallback_cat_id

        tx = Transaction(
            user_id=current_user.id,
            account_id=target_account_id,
            category_id=cat_id,
            raw_ingest_id=raw_ingest.id,
            amount=row.amount,
            txn_type=row.txn_type,
            date=row.date,
            payee_merchant=row.payee_merchant,
            upi_ref=row.upi_ref,
            vpa=row.vpa,
            description=row.description,
            balance_after=row.balance_after,
            source="rule" if row.vpa else "keyword",
            confidence=row.confidence,
            status="verified",
            dedupe_hash=row.dedupe_hash,
            is_deleted=False,
        )
        db.add(tx)
        inserted_txs.append(tx)

    # Log to audit log
    audit = AuditLog(
        user_id=current_user.id,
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
    db.add(audit)
    await db.commit()

    return {
        "success": True,
        "ingest_id": raw_ingest.id,
        "bank_detected": detected_bank,
        "total_parsed": len(parsed_rows),
        "inserted_count": len(inserted_txs),
        "duplicate_count": len(duplicate_rows),
        "message": f"Successfully imported {len(inserted_txs)} transactions from {detected_bank} statement.",
    }

@router.get("/history")
async def get_ingest_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns import history with row counts and undo capability"""
    result = await db.execute(
        select(RawIngest)
        .where(RawIngest.user_id == current_user.id)
        .order_by(RawIngest.created_at.desc())
    )
    ingests = result.scalars().all()
    return [
        {
            "id": ing.id,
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Rollback an imported statement batch and soft-delete all associated transactions"""
    ingest_res = await db.execute(
        select(RawIngest).where(RawIngest.id == ingest_id, RawIngest.user_id == current_user.id)
    )
    raw_ingest = ingest_res.scalars().first()
    if not raw_ingest:
        raise HTTPException(status_code=404, detail="Ingest batch not found")

    if raw_ingest.status == "rolled_back":
        raise HTTPException(status_code=400, detail="This statement import has already been rolled back")

    # Soft delete transactions
    await db.execute(
        update(Transaction)
        .where(Transaction.raw_ingest_id == ingest_id, Transaction.user_id == current_user.id)
        .values(is_deleted=True)
    )

    raw_ingest.status = "rolled_back"

    audit = AuditLog(
        user_id=current_user.id,
        action="UNDO_IMPORT",
        entity_type="raw_ingest",
        entity_id=ingest_id,
        new_values={"status": "rolled_back"},
    )
    db.add(audit)
    await db.commit()

    return {"success": True, "message": f"Statement import '{raw_ingest.file_name}' was rolled back successfully."}

@router.post("/account-aggregator/connect")
async def connect_account_aggregator(
    phone: str = Query("+91-9876543210"),
    current_user: User = Depends(get_current_user),
):
    """
    Account Aggregator Interface (Sandbox / Coming Soon)
    """
    return await aa_service.create_consent_request(user_id=current_user.id, phone=phone)

@router.post("/account-aggregator/fetch")
async def fetch_account_aggregator_feed(
    consent_id: str = Query(...),
    account_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Simulates fetching financial feed through Account Aggregator Sandbox
    """
    target_account_id = account_id
    if not target_account_id:
        acc_res = await db.execute(select(Account).where(Account.user_id == current_user.id))
        acc = acc_res.scalars().first()
        target_account_id = acc.id if acc else "aa_acc_default"

    rows = await aa_service.fetch_financial_data(consent_id, current_user.id, target_account_id)

    # Categories
    cat_res = await db.execute(select(Category))
    categories = {c.name.lower(): c.id for c in cat_res.scalars().all()}
    fallback_cat_id = list(categories.values())[0] if categories else None

    inserted = 0
    for r in rows:
        existing = await db.execute(select(Transaction).where(Transaction.dedupe_hash == r.dedupe_hash))
        if existing.scalars().first():
            continue

        cat_id = categories.get(r.suggested_category.lower(), fallback_cat_id) if r.suggested_category else fallback_cat_id
        tx = Transaction(
            user_id=current_user.id,
            account_id=target_account_id,
            category_id=cat_id,
            amount=r.amount,
            txn_type=r.txn_type,
            date=r.date,
            payee_merchant=r.payee_merchant,
            upi_ref=r.upi_ref,
            vpa=r.vpa,
            description=r.description,
            source="aa_mock",
            confidence=0.99,
            status="verified",
            dedupe_hash=r.dedupe_hash,
            is_deleted=False,
        )
        db.add(tx)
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
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """
    Public Webhook endpoint receiving Razorpay-style payment events.
    Stored and mapped to Business module sales.
    """
    # For demo webhook, map to first active business user or default demo user
    user_res = await db.execute(select(User).where(User.role.in_(["business", "personal"])))
    user = user_res.scalars().first()
    if not user:
        return {"status": "skipped", "reason": "No active user configured for webhook"}

    acc_res = await db.execute(select(Account).where(Account.user_id == user.id))
    acc = acc_res.scalars().first()
    account_id = acc.id if acc else "default_biz_acc"

    try:
        success, event_type, parsed_row = process_razorpay_webhook_payload(payload, user.id, account_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Check dedupe
    existing = await db.execute(select(Transaction).where(Transaction.dedupe_hash == parsed_row.dedupe_hash))
    if existing.scalars().first():
        return {"status": "ignored", "reason": "Duplicate webhook event already processed"}

    # Get business category
    cat_res = await db.execute(select(Category).where(Category.name == "Business Sales"))
    cat = cat_res.scalars().first()
    cat_id = cat.id if cat else None

    tx = Transaction(
        user_id=user.id,
        account_id=account_id,
        category_id=cat_id,
        amount=parsed_row.amount,
        txn_type="credit",
        date=parsed_row.date,
        payee_merchant=parsed_row.payee_merchant,
        upi_ref=parsed_row.upi_ref,
        vpa=parsed_row.vpa,
        description=parsed_row.description,
        source="webhook",
        confidence=1.0,
        status="verified",
        dedupe_hash=parsed_row.dedupe_hash,
        is_deleted=False,
    )
    db.add(tx)
    await db.commit()

    return {"status": "success", "event": event_type, "amount_inr": parsed_row.amount}

@router.post("/manual")
async def manual_transaction_entry(
    req: ManualEntryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manual & Cash entry"""
    target_account_id = req.account_id
    if not target_account_id:
        acc_res = await db.execute(select(Account).where(Account.user_id == current_user.id))
        acc = acc_res.scalars().first()
        target_account_id = acc.id if acc else "cash_acc"

    try:
        tx_date = datetime.strptime(req.date, "%Y-%m-%d")
    except ValueError:
        tx_date = datetime.utcnow()

    net_amount = abs(req.amount) if req.txn_type == "credit" else -abs(req.amount)
    dedupe = generate_dedupe_hash(
        user_id=current_user.id,
        account_id=target_account_id,
        date=tx_date,
        amount=net_amount,
        upi_ref=req.upi_ref,
        payee=req.payee_merchant,
    )

    tx = Transaction(
        user_id=current_user.id,
        account_id=target_account_id,
        category_id=req.category_id,
        amount=net_amount,
        txn_type=req.txn_type,
        date=tx_date,
        payee_merchant=req.payee_merchant,
        upi_ref=req.upi_ref,
        vpa=req.vpa,
        description=f"Manual Entry: {req.payee_merchant}",
        source="manual",
        confidence=1.0,
        status="verified",
        dedupe_hash=dedupe,
        notes=req.notes,
        is_deleted=False,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)

    return {"success": True, "transaction_id": tx.id}
