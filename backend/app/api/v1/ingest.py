import hashlib
import hmac
from datetime import datetime, timedelta, timezone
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
from app.models.entities import (
    Account,
    AuditLog,
    BankConsent,
    Category,
    LedgerEntry,
    RawIngest,
    Transaction,
    Workspace,
)
from app.services.anomaly.service import evaluate_and_record_transaction_anomaly
from app.services.categorization.service import (
    classify_with_context,
    load_workspace_categorization_context,
)
from app.services.import_service import create_import_preview
from app.services.integrations.account_aggregator import aa_service, get_aa_provider, mask_account_number
from app.services.integrations.webhooks import process_razorpay_webhook_payload
from app.services.ledger_service import (
    LedgerServiceError,
    commit_import_batch,
    reverse_import_batch,
    serialize_account,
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


class AADiscoverRequest(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_type: str = Field("savings", max_length=50)


class AAConsentInitiateRequest(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=100)
    account_type: str = Field("savings", max_length=50)
    selected_account_ref: Optional[str] = Field(None, max_length=120)
    selected_account_mask: Optional[str] = Field(None, max_length=50)
    account_holder_name: Optional[str] = Field(None, max_length=150)
    ifsc_code: Optional[str] = Field(None, max_length=20)
    nickname: Optional[str] = Field(None, max_length=100)
    account_id: Optional[str] = None
    phone_number: Optional[str] = None


class AAConsentDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected", "expired", "failed"]
    selected_account_ref: Optional[str] = Field(None, max_length=120)
    selected_account_mask: Optional[str] = Field(None, max_length=50)
    reason: Optional[str] = Field(None, max_length=255)


def _serialize_consent(c: BankConsent) -> dict[str, Any]:
    return {
        "id": c.id,
        "workspace_id": c.workspace_id,
        "account_id": c.account_id,
        "provider_name": c.provider_name,
        "is_simulated": c.is_simulated,
        "bank_name": c.bank_name,
        "account_type": c.account_type,
        "account_holder_name": c.account_holder_name,
        "ifsc_code": c.ifsc_code,
        "nickname": c.nickname,
        "consent_handle": c.consent_handle,
        "redirect_url": c.redirect_url,
        "discovered_accounts": c.discovered_accounts or [],
        "selected_account_ref": c.selected_account_ref,
        "selected_account_mask": c.selected_account_mask,
        "status": c.status,
        "error_reason": c.error_reason,
        "last_synced_at": c.last_synced_at.isoformat() if c.last_synced_at else None,
        "expires_at": c.expires_at.isoformat() if c.expires_at else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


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


@router.post("/account-aggregator/discover")
async def discover_aa_accounts(
    req: AADiscoverRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot discover bank accounts")
    accounts = await aa_service.discover_accounts(
        user_id=ctx.user.id,
        bank_name=req.bank_name,
        account_type=req.account_type,
        workspace_type=ctx.workspace.workspace_type,
    )
    return {
        "provider_name": aa_service.provider_name,
        "is_simulated": True,
        "notice": "Simulated Account Aggregator Sandbox discovery. No live bank credentials are requested or stored.",
        "accounts": accounts,
    }


@router.get("/account-aggregator/consents")
async def list_aa_consents(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(BankConsent)
            .where(BankConsent.workspace_id == ctx.workspace.id)
            .order_by(BankConsent.created_at.desc())
        )
    ).scalars().all()
    return [_serialize_consent(c) for c in rows]


@router.post("/account-aggregator/consent", status_code=status.HTTP_201_CREATED)
async def initiate_aa_consent(
    req: AAConsentInitiateRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot initiate bank consent")

    phone = req.phone_number or ctx.user.phone_number or "+919876543210"
    discovered = await aa_service.discover_accounts(
        user_id=ctx.user.id,
        bank_name=req.bank_name,
        account_type=req.account_type,
        workspace_type=ctx.workspace.workspace_type,
    )
    sbx = await aa_service.create_consent_request(user_id=ctx.user.id, phone=phone)
    chosen = next(
        (d for d in discovered if req.selected_account_ref and d["account_ref"] == req.selected_account_ref),
        discovered[0] if discovered else None,
    )
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=int(sbx.get("expires_in_hours", 720)))

    consent = BankConsent(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        account_id=req.account_id,
        provider_name=sbx["provider"],
        is_simulated=True,
        bank_name=req.bank_name.strip(),
        account_type=req.account_type.strip().lower(),
        account_holder_name=req.account_holder_name.strip() if req.account_holder_name else ctx.user.full_name,
        ifsc_code=req.ifsc_code.strip().upper() if req.ifsc_code else (chosen["ifsc_code"] if chosen else None),
        nickname=req.nickname.strip() if req.nickname else None,
        consent_handle=sbx["consent_id"],
        redirect_url=sbx["redirect_url"],
        discovered_accounts=discovered,
        selected_account_ref=chosen["account_ref"] if chosen else req.selected_account_ref,
        selected_account_mask=mask_account_number(req.selected_account_mask or (chosen["masked_number"] if chosen else None)),
        status="pending",
        expires_at=expires_at,
    )
    db.add(consent)
    await db.flush()
    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="AA_CONSENT_INITIATED",
            entity_type="bank_consent",
            entity_id=consent.id,
            new_values={"bank_name": consent.bank_name, "status": consent.status, "is_simulated": True},
        )
    )
    await db.commit()
    await db.refresh(consent)
    return _serialize_consent(consent)


@router.post("/account-aggregator/consent/{consent_id}/decision")
async def decide_aa_consent(
    consent_id: str,
    req: AAConsentDecisionRequest,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    consent = (
        await db.execute(
            select(BankConsent).where(BankConsent.id == consent_id, BankConsent.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not consent:
        raise HTTPException(status_code=404, detail="Bank consent session not found in active workspace")

    if consent.status == "revoked":
        raise HTTPException(status_code=409, detail="Revoked consents cannot be modified; initiate a new consent.")

    now = datetime.now(timezone.utc)
    exp = consent.expires_at if consent.expires_at.tzinfo else consent.expires_at.replace(tzinfo=timezone.utc)
    if now >= exp and req.decision == "approved":
        consent.status = "expired"
        consent.error_reason = "Consent handle expired before approval."
        consent.updated_at = now
        await db.commit()
        raise HTTPException(status_code=400, detail="Consent session has expired.")

    if req.selected_account_ref:
        consent.selected_account_ref = req.selected_account_ref
    if req.selected_account_mask:
        consent.selected_account_mask = mask_account_number(req.selected_account_mask)

    consent.status = req.decision
    consent.error_reason = req.reason if req.decision in {"rejected", "expired", "failed"} else None
    consent.updated_at = now

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="AA_CONSENT_DECISION",
            entity_type="bank_consent",
            entity_id=consent.id,
            new_values={"decision": req.decision, "reason": req.reason},
        )
    )
    await db.commit()
    await db.refresh(consent)
    return _serialize_consent(consent)


@router.post("/account-aggregator/consent/{consent_id}/revoke")
async def revoke_aa_consent(
    consent_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    consent = (
        await db.execute(
            select(BankConsent).where(BankConsent.id == consent_id, BankConsent.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not consent:
        raise HTTPException(status_code=404, detail="Bank consent session not found")

    now = datetime.now(timezone.utc)
    consent.status = "revoked"
    consent.error_reason = "Revoked by user"
    consent.updated_at = now

    if consent.account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == consent.account_id, Account.workspace_id == ctx.workspace.id)
            )
        ).scalars().first()
        if acc:
            acc.connection_status = "revoked"
            acc.updated_at = now

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="AA_CONSENT_REVOKED",
            entity_type="bank_consent",
            entity_id=consent.id,
        )
    )
    await db.commit()
    await db.refresh(consent)
    return _serialize_consent(consent)


@router.post("/account-aggregator/consent/{consent_id}/sync")
async def sync_aa_consent_transactions(
    consent_id: str,
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.membership.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot sync bank feeds")

    consent = (
        await db.execute(
            select(BankConsent).where(BankConsent.id == consent_id, BankConsent.workspace_id == ctx.workspace.id)
        )
    ).scalars().first()
    if not consent:
        raise HTTPException(status_code=404, detail="Bank consent session not found")

    now = datetime.now(timezone.utc)
    exp = consent.expires_at if consent.expires_at.tzinfo else consent.expires_at.replace(tzinfo=timezone.utc)
    if now >= exp and consent.status in {"pending", "approved"}:
        consent.status = "expired"
        consent.updated_at = now
        await db.commit()
        raise HTTPException(status_code=400, detail="Consent has expired and must be renewed before syncing.")

    if consent.status != "approved":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot sync bank transactions while consent status is '{consent.status}'.",
        )

    acc: Optional[Account] = None
    if consent.account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == consent.account_id, Account.workspace_id == ctx.workspace.id)
            )
        ).scalars().first()
    if not acc:
        acc_label = consent.nickname or f"{consent.bank_name} ({consent.account_type.replace('_', ' ').title()})"
        acc = Account(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            account_name=acc_label,
            account_number_mask=consent.selected_account_mask or "XX1001",
            bank_name=consent.bank_name,
            account_type=consent.account_type,
            available_balance_minor=0,
            posted_balance_minor=0,
            currency=ctx.workspace.currency,
            is_simulated=True,
            is_active=True,
            nickname=consent.nickname,
            account_holder_name=consent.account_holder_name,
            ifsc_code=consent.ifsc_code,
            connection_source="aa_sandbox",
            connection_status="connected",
            provider_account_ref=consent.selected_account_ref,
        )
        db.add(acc)
        await db.flush()
        consent.account_id = acc.id
    else:
        acc.connection_source = "aa_sandbox"
        acc.connection_status = "connected"
        acc.provider_account_ref = consent.selected_account_ref or acc.provider_account_ref

    rows, opening_balance_minor = await aa_service.fetch_account_dataset(
        consent_id=consent.id,
        user_id=ctx.user.id,
        account_id=acc.id,
        bank_name=consent.bank_name,
        account_type=consent.account_type,
        workspace_type=ctx.workspace.workspace_type,
        selected_account_ref=consent.selected_account_ref,
    )

    # Check if this account needs initial opening balance entry on first sync
    existing_ledger_cnt = (
        await db.execute(
            select(LedgerEntry.id).where(LedgerEntry.account_id == acc.id).limit(1)
        )
    ).scalars().first()
    running_posted = int(acc.posted_balance_minor)
    running_avail = int(acc.available_balance_minor)
    if existing_ledger_cnt is None and opening_balance_minor > 0:
        running_posted += opening_balance_minor
        running_avail += opening_balance_minor
        db.add(
            LedgerEntry(
                workspace_id=ctx.workspace.id,
                account_id=acc.id,
                transaction_id=None,
                entry_type="credit",
                amount_minor=opening_balance_minor,
                balance_after_minor=running_posted,
                currency=acc.currency,
                created_at=now - timedelta(days=30),
            )
        )

    existing_txs = (
        await db.execute(
            select(Transaction.dedupe_hash, Transaction.upi_ref).where(
                Transaction.workspace_id == ctx.workspace.id,
                Transaction.is_deleted == False,
                Transaction.status != "reversed",
            )
        )
    ).all()
    seen_hashes = {h for h, _ in existing_txs if h}
    seen_refs = {r for _, r in existing_txs if r}

    cat_ctx = await load_workspace_categorization_context(db, ctx.workspace.id)

    ingest_batch = RawIngest(
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        account_id=acc.id,
        bank_consent_id=consent.id,
        sync_source="aa_sandbox",
        file_name=f"aa_sync_{consent.consent_handle}.json",
        file_type="aa_sandbox",
        bank_detected=consent.bank_name,
        apply_to_balance=True,
        total_rows=len(rows),
        row_count=0,
        duplicate_count=0,
        ambiguous_count=0,
        status="confirmed",
        confirmed_at=now,
    )
    db.add(ingest_batch)
    await db.flush()

    inserted = 0
    duplicates = 0
    needs_review_cnt = 0
    created_txs: list[Transaction] = []

    for r in rows:
        if r.dedupe_hash in seen_hashes or (r.upi_ref and r.upi_ref in seen_refs):
            duplicates += 1
            continue
        seen_hashes.add(r.dedupe_hash)
        if r.upi_ref:
            seen_refs.add(r.upi_ref)

        amt_minor = abs(rupees_to_paise(r.amount))
        direction = "credit" if r.txn_type == "credit" else "debit"
        signed_delta = amt_minor if direction == "credit" else -amt_minor
        running_posted += signed_delta
        running_avail += signed_delta

        cat_res = classify_with_context(
            cat_ctx,
            payee_merchant=r.payee_merchant,
            vpa=r.vpa,
            description=r.description or "",
            direction=direction,
        )
        if cat_res["needs_review"]:
            needs_review_cnt += 1

        tx_date = r.date if r.date.tzinfo else r.date.replace(tzinfo=timezone.utc)
        tx = Transaction(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            account_id=acc.id,
            category_id=cat_res["category_id"],
            suggested_category_id=cat_res["suggested_category_id"],
            raw_ingest_id=ingest_batch.id,
            amount_minor=amt_minor,
            direction=direction,
            txn_type=direction,
            currency=acc.currency,
            balance_after_minor=running_posted,
            date=tx_date,
            payee_merchant=r.payee_merchant,
            upi_ref=r.upi_ref,
            vpa=r.vpa,
            description=r.description,
            source="aa_sandbox",
            confidence=float(cat_res["confidence"]),
            needs_review=bool(cat_res["needs_review"]),
            category_review_status=cat_res["review_status"],
            category_alternatives=cat_res["alternatives"],
            explanation_text=cat_res["explanation"],
            status="succeeded",
            dedupe_hash=r.dedupe_hash,
            is_deleted=False,
        )
        db.add(tx)
        await db.flush()
        created_txs.append(tx)

        db.add(
            LedgerEntry(
                workspace_id=ctx.workspace.id,
                account_id=acc.id,
                transaction_id=tx.id,
                entry_type="credit" if direction == "credit" else "debit",
                amount_minor=signed_delta,
                balance_after_minor=running_posted,
                currency=acc.currency,
                created_at=now,
            )
        )
        inserted += 1

    acc.posted_balance_minor = running_posted
    acc.available_balance_minor = running_avail
    acc.last_synced_at = now
    acc.updated_at = now

    ingest_batch.row_count = inserted
    ingest_batch.duplicate_count = duplicates

    consent.last_synced_at = now
    consent.updated_at = now

    for tx in created_txs:
        await evaluate_and_record_transaction_anomaly(
            db,
            tx=tx,
            workspace_id=ctx.workspace.id,
            workspace_type=ctx.workspace.workspace_type,
            is_historical_import=True,
        )

    db.add(
        AuditLog(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            action="AA_SANDBOX_SYNC",
            entity_type="bank_consent",
            entity_id=consent.id,
            new_values={
                "account_id": acc.id,
                "inserted": inserted,
                "duplicates": duplicates,
                "posted_balance_minor": running_posted,
            },
        )
    )
    await db.commit()
    await db.refresh(acc)
    await db.refresh(consent)

    return {
        "success": True,
        "provider": consent.provider_name,
        "is_simulated": True,
        "ingest_id": ingest_batch.id,
        "inserted_count": inserted,
        "duplicate_count": duplicates,
        "needs_review_count": needs_review_cnt,
        "account": serialize_account(acc),
        "consent": _serialize_consent(consent),
        "message": f"Synced {inserted} transactions ({duplicates} duplicates skipped) from {consent.bank_name} Sandbox.",
    }


@router.get("/account-aggregator/provider-status")
async def get_aa_provider_status(
    ctx: WorkspaceContext = Depends(get_active_workspace_context),
):
    _ = ctx
    provider = get_aa_provider()
    if hasattr(provider, "provider_info"):
        return provider.provider_info()
    return {
        "provider": settings.AA_PROVIDER,
        "mode": "sandbox",
        "synthetic_demo": True,
        "message": "Synthetic Account Aggregator sandbox active (no live bank feeds).",
    }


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
