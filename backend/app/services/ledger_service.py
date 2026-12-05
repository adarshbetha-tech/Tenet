from __future__ import annotations

import asyncio
import hashlib
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Optional, TypeVar

from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import (
    Account,
    AllowanceAllocation,
    ApprovalRequest,
    AuditLog,
    Category,
    Goal,
    GoalContribution,
    IdempotencyKey,
    LedgerEntry,
    ParentMinorLink,
    RawIngest,
    Transaction,
    Workspace,
    User,
)
from app.services.anomaly.service import evaluate_and_record_transaction_anomaly
from app.services.categorization.service import (
    classify_with_context,
    load_workspace_categorization_context,
)
from app.services.parent_minor_policy import evaluate_minor_spending_policy
from app.services.realtime.notification_service import (
    broadcast_queued_notifications,
    queue_workspace_role_notifications,
)

T = TypeVar("T")

OVERDRAFT_ELIGIBLE_ACCOUNT_TYPES = {"credit_card"}
OVERDRAFT_ALLOWED_ROLES = {"owner", "parent_guardian", "business_manager"}


class LedgerServiceError(Exception):
    """Base domain exception mapped deterministically to HTTP status codes."""

    def __init__(self, status_code: int, code: str, message: str, details: Optional[dict[str, Any]] = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def canonical_request_hash(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash over a JSON-normalized request payload."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _is_sqlite(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "sqlite"


def _is_sqlite_lock_error(exc: OperationalError) -> bool:
    msg = str(exc).lower()
    return "database is locked" in msg or "database table is locked" in msg or "busy" in msg


def serialize_account(acc: Account) -> dict[str, Any]:
    return {
        "id": acc.id,
        "workspace_id": acc.workspace_id,
        "account_name": acc.account_name,
        "bank_name": acc.bank_name,
        "account_number_mask": acc.account_number_mask,
        "account_type": acc.account_type,
        "ownership_type": getattr(acc, "ownership_type", "personal") or "personal",
        "available_balance_minor": acc.available_balance_minor,
        "posted_balance_minor": acc.posted_balance_minor,
        "balance": paise_to_rupees(acc.posted_balance_minor),
        "available_balance": paise_to_rupees(acc.available_balance_minor),
        "currency": acc.currency,
        "is_simulated": acc.is_simulated,
        "is_demo": bool(getattr(acc, "is_demo", False)),
        "integration_provider": getattr(acc, "integration_provider", None),
        "external_account_ref": getattr(acc, "external_account_ref", None),
        "last_synced_at": acc.last_synced_at.isoformat() if getattr(acc, "last_synced_at", None) else None,
        "is_active": acc.is_active,
        "nickname": getattr(acc, "nickname", None),
        "account_holder_name": getattr(acc, "account_holder_name", None),
        "ifsc_code": getattr(acc, "ifsc_code", None),
        "connection_source": getattr(acc, "connection_source", "manual"),
        "connection_status": getattr(acc, "connection_status", "connected"),
        "provider_account_ref": getattr(acc, "provider_account_ref", None),
        "last_synced_at": acc.last_synced_at.isoformat() if getattr(acc, "last_synced_at", None) else None,
        "created_at": acc.created_at.isoformat() if acc.created_at else None,
        "updated_at": acc.updated_at.isoformat() if acc.updated_at else None,
    }


def serialize_transaction(tx: Transaction) -> dict[str, Any]:
    return {
        "id": tx.id,
        "workspace_id": tx.workspace_id,
        "account_id": tx.account_id,
        "category_id": tx.category_id,
        "suggested_category_id": tx.suggested_category_id,
        "parent_transaction_id": tx.parent_transaction_id,
        "amount_minor": tx.amount_minor,
        "amount": paise_to_rupees(tx.amount_minor),
        "direction": tx.direction,
        "txn_type": tx.txn_type,
        "currency": tx.currency,
        "balance_after_minor": tx.balance_after_minor,
        "status": tx.status,
        "date": tx.date.isoformat() if tx.date else None,
        "payee_merchant": tx.payee_merchant,
        "upi_ref": tx.upi_ref,
        "vpa": tx.vpa,
        "description": tx.description,
        "source": tx.source,
        "confidence": tx.confidence,
        "needs_review": tx.needs_review,
        "category_review_status": tx.category_review_status,
        "category_alternatives": tx.category_alternatives,
        "explanation_text": tx.explanation_text,
        "is_flagged": tx.is_flagged,
        "flag_type": tx.flag_type,
        "flag_reason": tx.flag_reason,
        "anomaly_score": tx.anomaly_score,
        "anomaly_severity": tx.anomaly_severity,
        "anomaly_explanation": tx.anomaly_explanation,
        "anomaly_evidence": tx.anomaly_evidence,
        "anomaly_detected_at": tx.anomaly_detected_at.isoformat() if tx.anomaly_detected_at else None,
        "anomaly_review_status": tx.anomaly_review_status,
        "notes": tx.notes,
        "idempotency_key": tx.idempotency_key,
        "created_at": tx.created_at.isoformat() if tx.created_at else None,
    }


def serialize_ledger_entry(entry: LedgerEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "workspace_id": entry.workspace_id,
        "account_id": entry.account_id,
        "transaction_id": entry.transaction_id,
        "entry_type": entry.entry_type,
        "amount_minor": entry.amount_minor,
        "amount": paise_to_rupees(entry.amount_minor),
        "balance_after_minor": entry.balance_after_minor,
        "balance_after": paise_to_rupees(entry.balance_after_minor),
        "currency": entry.currency,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


async def _run_atomic(
    db: AsyncSession,
    operation_fn: Callable[[], Awaitable[tuple[int, dict[str, Any]]]],
    *,
    workspace_id: Optional[str] = None,
    operation: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    request_hash: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Execute an atomic DB transaction compatible with both SQLite and PostgreSQL.
    - Ends any prior read-only dependency transaction before starting a clean write lock.
    - On SQLite, explicitly issues BEGIN IMMEDIATE with bounded retry on lock contention
      to prevent DEFERRED read->write upgrade deadlocks under concurrent asyncio calls.
    - Handles idempotency replay and race conflicts via unique constraint (ws, op, key).
    Returns (status_code, response_body, replayed).
    """
    sqlite_mode = _is_sqlite(db)
    max_attempts = 10 if sqlite_mode else 2

    for attempt in range(max_attempts):
        # Clear any implicit DEFERRED transaction opened by FastAPI auth dependencies
        if db.in_transaction():
            await db.rollback()

        try:
            if sqlite_mode:
                await db.execute(text("BEGIN IMMEDIATE"))

            if idempotency_key and workspace_id and operation and request_hash:
                existing = (
                    await db.execute(
                        select(IdempotencyKey).where(
                            IdempotencyKey.workspace_id == workspace_id,
                            IdempotencyKey.operation == operation,
                            IdempotencyKey.key == idempotency_key,
                        )
                    )
                ).scalars().first()
                if existing:
                    if existing.request_hash != request_hash:
                        await db.rollback()
                        raise LedgerServiceError(
                            status_code=409,
                            code="IDEMPOTENCY_CONFLICT",
                            message="Idempotency-Key was already used with a different request payload.",
                        )
                    replay_status = int(existing.response_status)
                    body = dict(existing.response_body or {})
                    await db.rollback()
                    return replay_status, body, True

            status_code, response_body = await operation_fn()
            ws_events = response_body.pop("_ws_events", []) if isinstance(response_body, dict) else []

            if idempotency_key and workspace_id and operation and request_hash and 200 <= status_code < 300:
                db.add(
                    IdempotencyKey(
                        workspace_id=workspace_id,
                        operation=operation,
                        key=idempotency_key,
                        request_hash=request_hash,
                        response_status=status_code,
                        response_body=response_body,
                    )
                )

            await db.commit()
            if ws_events:
                await broadcast_queued_notifications(ws_events)
            return status_code, response_body, False

        except LedgerServiceError:
            await db.rollback()
            raise
        except IntegrityError as exc:
            await db.rollback()
            if idempotency_key and workspace_id and operation and request_hash:
                existing = (
                    await db.execute(
                        select(IdempotencyKey).where(
                            IdempotencyKey.workspace_id == workspace_id,
                            IdempotencyKey.operation == operation,
                            IdempotencyKey.key == idempotency_key,
                        )
                    )
                ).scalars().first()
                if existing:
                    if existing.request_hash != request_hash:
                        raise LedgerServiceError(
                            status_code=409,
                            code="IDEMPOTENCY_CONFLICT",
                            message="Idempotency-Key was already used with a different request payload.",
                        ) from exc
                    return existing.response_status, dict(existing.response_body or {}), True
            raise LedgerServiceError(
                status_code=409,
                code="INTEGRITY_CONFLICT",
                message="Transaction conflicted with a uniqueness or integrity constraint.",
            ) from exc
        except OperationalError as exc:
            await db.rollback()
            if sqlite_mode and _is_sqlite_lock_error(exc) and attempt + 1 < max_attempts:
                await asyncio.sleep(0.015 * (attempt + 1) + random.uniform(0.002, 0.02))
                continue
            raise
        except Exception:
            await db.rollback()
            raise

    raise LedgerServiceError(
        status_code=503,
        code="DB_LOCK_TIMEOUT",
        message="Database remained busy across concurrency retries; please retry safely with the same Idempotency-Key.",
    )


async def _fetch_account_locked(
    db: AsyncSession,
    *,
    account_id: str,
    workspace_id: str,
) -> Account:
    stmt = select(Account).where(Account.id == account_id, Account.workspace_id == workspace_id)
    if not _is_sqlite(db):
        stmt = stmt.with_for_update()
    acc = (await db.execute(stmt)).scalars().first()
    if not acc:
        raise LedgerServiceError(
            status_code=404,
            code="ACCOUNT_NOT_FOUND",
            message="Account not found in the active workspace.",
        )
    if not acc.is_active:
        raise LedgerServiceError(
            status_code=409,
            code="ACCOUNT_ARCHIVED",
            message="Archived accounts cannot accept new ledger postings or transfers.",
        )
    return acc


def _validate_overdraft_policy(
    *,
    workspace_type: str,
    membership_role: str,
    account: Account,
    amount_minor: int,
    allow_negative_balance: bool,
) -> bool:
    """
    Determine whether an account debit may temporarily take available_balance_minor < 0.
    Strict policy:
    - Minor workspaces and minor/viewer roles NEVER allow negative available balances.
    - Standard deposit/savings/current/wallet/cash accounts disallow overdraft by default.
    - Explicit overdraft requires authorized non-minor role + (credit_card or explicit allow_negative_balance).
    Returns True if overdraft is authorized, False if strict non-negative balance must be enforced.
    """
    if account.available_balance_minor >= amount_minor:
        return False

    if workspace_type == "minor" or membership_role not in OVERDRAFT_ALLOWED_ROLES:
        raise LedgerServiceError(
            status_code=422,
            code="INSUFFICIENT_FUNDS",
            message="Insufficient available balance; negative balances are prohibited for this workspace/role.",
            details={
                "account_id": account.id,
                "available_balance_minor": account.available_balance_minor,
                "requested_amount_minor": amount_minor,
            },
        )

    overdraft_allowed = allow_negative_balance or account.account_type in OVERDRAFT_ELIGIBLE_ACCOUNT_TYPES
    if not overdraft_allowed:
        raise LedgerServiceError(
            status_code=422,
            code="INSUFFICIENT_FUNDS",
            message="Insufficient available balance.",
            details={
                "account_id": account.id,
                "available_balance_minor": account.available_balance_minor,
                "requested_amount_minor": amount_minor,
            },
        )
    return True


async def _apply_atomic_balance_delta(
    db: AsyncSession,
    *,
    account_id: str,
    workspace_id: str,
    delta_minor: int,
    require_sufficient_available: Optional[int] = None,
) -> tuple[int, int]:
    """
    Perform an atomic SQL-level balance update and re-read authoritative resulting balances.
    Raises InsufficientFundsError cleanly if concurrent debits exhausted available_balance_minor.
    """
    now = datetime.now(timezone.utc)
    stmt = (
        update(Account)
        .where(
            Account.id == account_id,
            Account.workspace_id == workspace_id,
            Account.is_active == True,
        )
    )
    if require_sufficient_available is not None:
        stmt = stmt.where(Account.available_balance_minor >= require_sufficient_available)

    stmt = stmt.values(
        available_balance_minor=Account.available_balance_minor + delta_minor,
        posted_balance_minor=Account.posted_balance_minor + delta_minor,
        updated_at=now,
    )
    res = await db.execute(stmt)
    if res.rowcount != 1:
        raise LedgerServiceError(
            status_code=422,
            code="INSUFFICIENT_FUNDS",
            message="Insufficient available balance or inactive account during atomic balance update.",
            details={"account_id": account_id},
        )

    row = (
        await db.execute(
            select(Account.available_balance_minor, Account.posted_balance_minor).where(Account.id == account_id)
        )
    ).one()
    return int(row[0]), int(row[1])


async def create_account_with_opening_ledger(
    db: AsyncSession,
    *,
    workspace: Optional[Workspace] = None,
    workspace_id: Optional[str] = None,
    currency: Optional[str] = None,
    user_id: str,
    account_name: str,
    bank_name: str,
    account_number_mask: str,
    account_type: str,
    initial_balance_minor: int,
    ownership_type: str = "personal",
    is_demo: bool = False,
    is_simulated: bool = True,
    integration_provider: Optional[str] = "manual",
    external_account_ref: Optional[str] = None,
    mark_onboarding_complete: bool = False,
    nickname: Optional[str] = None,
    account_holder_name: Optional[str] = None,
    ifsc_code: Optional[str] = None,
    connection_source: str = "manual",
    connection_status: str = "connected",
    provider_account_ref: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    # Capture immutable primitives before _run_atomic may rollback expired session state
    ws_id = workspace_id or (workspace.id if workspace is not None else "")
    ws_currency = currency or (workspace.currency if workspace is not None else "INR")

    payload = {
        "account_name": account_name.strip(),
        "bank_name": bank_name.strip(),
        "account_number_mask": account_number_mask.strip(),
        "account_type": account_type.strip(),
        "ownership_type": (ownership_type or "personal").strip().lower(),
        "initial_balance_minor": int(initial_balance_minor),
        "is_demo": bool(is_demo),
        "is_simulated": bool(is_simulated),
        "integration_provider": integration_provider,
        "external_account_ref": external_account_ref,
    }
    req_hash = canonical_request_hash(payload) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        now = datetime.now(timezone.utc)
        acc = Account(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            user_id=user_id,
            account_name=payload["account_name"],
            bank_name=payload["bank_name"],
            account_number_mask=payload["account_number_mask"],
            account_type=payload["account_type"],
            ownership_type=payload["ownership_type"],
            available_balance_minor=payload["initial_balance_minor"],
            posted_balance_minor=payload["initial_balance_minor"],
            currency=ws_currency,
            is_simulated=payload["is_simulated"],
            is_demo=payload["is_demo"],
            integration_provider=payload["integration_provider"],
            external_account_ref=payload["external_account_ref"],
            last_synced_at=now if payload["integration_provider"] else None,
            is_active=True,
            nickname=nickname.strip() if nickname and nickname.strip() else None,
            account_holder_name=account_holder_name.strip() if account_holder_name and account_holder_name.strip() else None,
            ifsc_code=ifsc_code.strip().upper() if ifsc_code and ifsc_code.strip() else None,
            connection_source=(connection_source or "manual").strip(),
            connection_status=(connection_status or "connected").strip(),
            provider_account_ref=provider_account_ref.strip() if provider_account_ref and provider_account_ref.strip() else None,
            created_at=now,
            updated_at=now,
        )
        db.add(acc)
        await db.flush()

        if payload["initial_balance_minor"] > 0:
            db.add(
                LedgerEntry(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    account_id=acc.id,
                    transaction_id=None,
                    entry_type="credit",
                    amount_minor=payload["initial_balance_minor"],
                    balance_after_minor=payload["initial_balance_minor"],
                    currency=ws_currency,
                    created_at=now,
                )
            )

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="CREATE_ACCOUNT",
                entity_type="account",
                entity_id=acc.id,
                new_values={
                    "account_name": acc.account_name,
                    "bank_name": acc.bank_name,
                    "account_type": acc.account_type,
                    "ownership_type": acc.ownership_type,
                    "is_demo": acc.is_demo,
                    "initial_balance_minor": payload["initial_balance_minor"],
                    "currency": acc.currency,
                },
            )
        )
        if mark_onboarding_complete:
            await db.execute(
                update(User)
                .where(User.id == user_id, User.onboarding_completed_at.is_(None))
                .values(onboarding_completed_at=now)
            )
        return 201, serialize_account(acc)

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="create_account",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def post_transaction(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    account_id: str,
    direction: str,
    amount_minor: int,
    payee_merchant: str,
    category_id: Optional[str] = None,
    tx_date: Optional[datetime] = None,
    description: Optional[str] = None,
    notes: Optional[str] = None,
    upi_ref: Optional[str] = None,
    vpa: Optional[str] = None,
    source: str = "manual",
    allow_negative_balance: bool = False,
    idempotency_key: Optional[str] = None,
    operation: str = "post_transaction",
) -> tuple[int, dict[str, Any], bool]:
    if amount_minor <= 0:
        raise LedgerServiceError(status_code=422, code="INVALID_AMOUNT", message="Transaction amount_minor must be positive.")

    norm_dir = direction.strip().lower()
    if norm_dir in {"income", "credit"}:
        norm_dir = "credit"
    elif norm_dir in {"expense", "debit"}:
        norm_dir = "debit"
    else:
        raise LedgerServiceError(status_code=422, code="INVALID_DIRECTION", message="direction must be credit/income or debit/expense.")

    effective_date = tx_date or datetime.now(timezone.utc)
    if effective_date.tzinfo is None:
        effective_date = effective_date.replace(tzinfo=timezone.utc)

    # Capture immutable primitives before _run_atomic
    ws_id = workspace.id
    ws_type = workspace.workspace_type

    req_payload = {
        "account_id": account_id,
        "direction": norm_dir,
        "amount_minor": int(amount_minor),
        "payee_merchant": payee_merchant.strip(),
        "category_id": category_id,
        "date": effective_date.date().isoformat(),
        "description": description,
        "notes": notes,
        "upi_ref": upi_ref,
        "vpa": vpa,
        "allow_negative_balance": bool(allow_negative_balance),
    }
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4()) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        acc = await _fetch_account_locked(db, account_id=account_id, workspace_id=ws_id)
        acc_id_val = acc.id
        acc_currency = acc.currency

        cat_ctx = await load_workspace_categorization_context(db, ws_id)
        if category_id is not None and category_id not in cat_ctx.cat_by_id:
            raise LedgerServiceError(
                status_code=404,
                code="CATEGORY_NOT_FOUND",
                message="Selected category was not found in the active workspace.",
            )
        cat_res = classify_with_context(
            cat_ctx,
            payee_merchant=payee_merchant.strip(),
            vpa=vpa,
            description=description or "",
            direction=norm_dir,
            explicit_category_id=category_id,
        )

        signed_delta = amount_minor if norm_dir == "credit" else -amount_minor
        require_avail: Optional[int] = None
        if norm_dir == "debit":
            if ws_type == "minor" and source not in {"minor_payment", "allowance", "reversal", "transfer"}:
                policy = await evaluate_minor_spending_policy(
                    db,
                    minor_workspace_id=ws_id,
                    amount_minor=amount_minor,
                    payee_merchant=payee_merchant.strip(),
                    vpa=vpa,
                    description=description or "",
                    category_id=cat_res["category_id"] or category_id,
                )
                if not policy.allowed:
                    raise LedgerServiceError(
                        status_code=403,
                        code=policy.violation_code or "SPENDING_POLICY_VIOLATION",
                        message=policy.violation_message or "Blocked by parental spending policy.",
                        details=policy.limits_snapshot,
                    )
                if policy.requires_approval:
                    raise LedgerServiceError(
                        status_code=403,
                        code="APPROVAL_REQUIRED",
                        message="Payments exceeding parental approval threshold must be submitted via minor simulated payments.",
                        details={"approval_threshold_minor": policy.effective_threshold_minor},
                    )

            overdraft_authorized = _validate_overdraft_policy(
                workspace_type=ws_type,
                membership_role=membership_role,
                account=acc,
                amount_minor=amount_minor,
                allow_negative_balance=allow_negative_balance,
            )
            if not overdraft_authorized:
                require_avail = amount_minor

        new_avail, new_posted = await _apply_atomic_balance_delta(
            db,
            account_id=acc_id_val,
            workspace_id=ws_id,
            delta_minor=signed_delta,
            require_sufficient_available=require_avail,
        )

        tx_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        dedupe = hashlib.sha256(f"ledger:{ws_id}:{acc_id_val}:{norm_dir}:{tx_id}".encode("utf-8")).hexdigest()

        tx = Transaction(
            id=tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=acc_id_val,
            category_id=cat_res["category_id"],
            suggested_category_id=cat_res["suggested_category_id"],
            amount_minor=amount_minor,
            direction=norm_dir,
            txn_type=norm_dir,
            currency=acc_currency,
            balance_after_minor=new_posted,
            date=effective_date,
            payee_merchant=payee_merchant.strip(),
            upi_ref=upi_ref,
            vpa=vpa,
            description=description or f"{'Income' if norm_dir == 'credit' else 'Expense'}: {payee_merchant.strip()}",
            source=cat_res["source"] if source == "manual" or cat_res["source"] != "user" else source,
            confidence=cat_res["confidence"],
            needs_review=cat_res["needs_review"],
            category_review_status=cat_res["review_status"],
            category_alternatives=cat_res["alternatives"],
            explanation_text=cat_res["explanation"],
            status="succeeded",
            dedupe_hash=dedupe,
            idempotency_key=idempotency_key,
            notes=notes,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(tx)
        await db.flush()

        ledger_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=acc_id_val,
            transaction_id=tx.id,
            entry_type=norm_dir,
            amount_minor=signed_delta,
            balance_after_minor=new_posted,
            currency=acc_currency,
            created_at=now,
        )
        db.add(ledger_entry)

        ws_events = await evaluate_and_record_transaction_anomaly(
            db,
            tx=tx,
            workspace_id=ws_id,
            workspace_type=ws_type,
            is_historical_import=False,
        )

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="POST_TRANSACTION",
                entity_type="transaction",
                entity_id=tx.id,
                new_values={
                    "account_id": acc_id_val,
                    "direction": norm_dir,
                    "amount_minor": amount_minor,
                    "balance_after_minor": new_posted,
                    "idempotency_key": idempotency_key,
                },
            )
        )

        body = {
            "transaction": serialize_transaction(tx),
            "ledger_entry": serialize_ledger_entry(ledger_entry),
            "account": {
                "id": acc_id_val,
                "available_balance_minor": new_avail,
                "posted_balance_minor": new_posted,
                "currency": acc_currency,
            },
            "_ws_events": ws_events,
        }
        return 201, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation=operation,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def transfer_between_accounts(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    from_account_id: str,
    to_account_id: str,
    amount_minor: int,
    notes: Optional[str] = None,
    tx_date: Optional[datetime] = None,
    idempotency_key: str,
) -> tuple[int, dict[str, Any], bool]:
    if from_account_id == to_account_id:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_TRANSFER",
            message="Source and destination accounts must be distinct.",
        )
    if amount_minor <= 0:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_AMOUNT",
            message="Transfer amount_minor must be positive.",
        )

    effective_date = tx_date or datetime.now(timezone.utc)
    if effective_date.tzinfo is None:
        effective_date = effective_date.replace(tzinfo=timezone.utc)

    ws_id = workspace.id

    req_payload = {
        "from_account_id": from_account_id,
        "to_account_id": to_account_id,
        "amount_minor": int(amount_minor),
        "notes": notes,
        "date": effective_date.date().isoformat(),
    }
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4())

    async def _op() -> tuple[int, dict[str, Any]]:
        # Lock accounts in deterministic ID order to avoid deadlocks on PostgreSQL
        ordered_ids = sorted([from_account_id, to_account_id])
        locked: dict[str, Account] = {}
        for aid in ordered_ids:
            locked[aid] = await _fetch_account_locked(db, account_id=aid, workspace_id=ws_id)

        src = locked[from_account_id]
        dst = locked[to_account_id]
        src_id, src_name, src_currency = src.id, src.account_name, src.currency
        dst_id, dst_name, dst_currency = dst.id, dst.account_name, dst.currency

        if src_currency != dst_currency:
            raise LedgerServiceError(
                status_code=422,
                code="CURRENCY_MISMATCH",
                message="Internal transfers require both accounts to share the same currency.",
            )
        if src.available_balance_minor < amount_minor:
            raise LedgerServiceError(
                status_code=422,
                code="INSUFFICIENT_FUNDS",
                message="Insufficient available balance in source account for internal transfer.",
                details={
                    "from_account_id": src_id,
                    "available_balance_minor": src.available_balance_minor,
                    "requested_amount_minor": amount_minor,
                },
            )

        src_avail, src_posted = await _apply_atomic_balance_delta(
            db,
            account_id=src_id,
            workspace_id=ws_id,
            delta_minor=-amount_minor,
            require_sufficient_available=amount_minor,
        )
        dst_avail, dst_posted = await _apply_atomic_balance_delta(
            db,
            account_id=dst_id,
            workspace_id=ws_id,
            delta_minor=amount_minor,
            require_sufficient_available=None,
        )

        now = datetime.now(timezone.utc)
        debit_tx_id = str(uuid.uuid4())
        credit_tx_id = str(uuid.uuid4())
        transfer_ref = f"TRF-{debit_tx_id[:8].upper()}"

        debit_tx = Transaction(
            id=debit_tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=src_id,
            amount_minor=amount_minor,
            direction="debit",
            txn_type="debit",
            currency=src_currency,
            balance_after_minor=src_posted,
            date=effective_date,
            payee_merchant=f"Transfer to {dst_name}",
            upi_ref=transfer_ref,
            description=notes or f"Internal transfer to {dst_name}",
            source="transfer",
            confidence=1.0,
            needs_review=False,
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"trf:{ws_id}:debit:{debit_tx_id}".encode()).hexdigest(),
            idempotency_key=idempotency_key,
            notes=notes,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(debit_tx)
        await db.flush()

        credit_tx = Transaction(
            id=credit_tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=dst_id,
            parent_transaction_id=debit_tx.id,
            amount_minor=amount_minor,
            direction="credit",
            txn_type="credit",
            currency=dst_currency,
            balance_after_minor=dst_posted,
            date=effective_date,
            payee_merchant=f"Transfer from {src_name}",
            upi_ref=transfer_ref,
            description=notes or f"Internal transfer from {src_name}",
            source="transfer",
            confidence=1.0,
            needs_review=False,
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"trf:{ws_id}:credit:{credit_tx_id}".encode()).hexdigest(),
            idempotency_key=idempotency_key,
            notes=notes,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(credit_tx)
        await db.flush()

        debit_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=src_id,
            transaction_id=debit_tx.id,
            entry_type="debit",
            amount_minor=-amount_minor,
            balance_after_minor=src_posted,
            currency=src_currency,
            created_at=now,
        )
        credit_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=dst_id,
            transaction_id=credit_tx.id,
            entry_type="credit",
            amount_minor=amount_minor,
            balance_after_minor=dst_posted,
            currency=dst_currency,
            created_at=now,
        )
        db.add_all([debit_entry, credit_entry])

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="INTERNAL_TRANSFER",
                entity_type="transaction",
                entity_id=debit_tx.id,
                new_values={
                    "transfer_ref": transfer_ref,
                    "from_account_id": src_id,
                    "to_account_id": dst_id,
                    "amount_minor": amount_minor,
                    "from_balance_after_minor": src_posted,
                    "to_balance_after_minor": dst_posted,
                    "idempotency_key": idempotency_key,
                },
            )
        )

        body = {
            "transfer_ref": transfer_ref,
            "amount_minor": amount_minor,
            "currency": src_currency,
            "debit_transaction": serialize_transaction(debit_tx),
            "credit_transaction": serialize_transaction(credit_tx),
            "from_account": {
                "id": src_id,
                "available_balance_minor": src_avail,
                "posted_balance_minor": src_posted,
            },
            "to_account": {
                "id": dst_id,
                "available_balance_minor": dst_avail,
                "posted_balance_minor": dst_posted,
            },
        }
        return 201, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="internal_transfer",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def reverse_transaction(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    transaction_id: str,
    reason: Optional[str],
    idempotency_key: str,
) -> tuple[int, dict[str, Any], bool]:
    ws_id = workspace.id
    ws_type = workspace.workspace_type

    req_payload = {"transaction_id": transaction_id, "reason": reason or ""}
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4())

    async def _op() -> tuple[int, dict[str, Any]]:
        tx_stmt = select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.workspace_id == ws_id,
            Transaction.is_deleted == False,
        )
        if not _is_sqlite(db):
            tx_stmt = tx_stmt.with_for_update()
        orig = (await db.execute(tx_stmt)).scalars().first()
        if not orig:
            raise LedgerServiceError(status_code=404, code="TRANSACTION_NOT_FOUND", message="Transaction not found in active workspace.")
        if orig.status == "reversed":
            raise LedgerServiceError(status_code=409, code="ALREADY_REVERSED", message="Transaction has already been reversed.")
        if orig.status != "succeeded":
            raise LedgerServiceError(
                status_code=409,
                code="INVALID_STATE",
                message=f"Only succeeded transactions can be reversed (current status: {orig.status}).",
            )
        if not orig.account_id:
            raise LedgerServiceError(status_code=409, code="MISSING_ACCOUNT", message="Transaction has no linked account to reverse.")

        orig_id = orig.id
        orig_dir = orig.direction
        orig_amt = orig.amount_minor
        orig_cat = orig.category_id
        orig_cur = orig.currency
        orig_payee = orig.payee_merchant

        acc = await _fetch_account_locked(db, account_id=orig.account_id, workspace_id=ws_id)
        acc_id_val = acc.id

        # Compensating delta negates the original effect:
        # reversing a debit credits (+amount_minor); reversing a credit debits (-amount_minor)
        comp_dir = "credit" if orig_dir == "debit" else "debit"
        comp_delta = orig_amt if comp_dir == "credit" else -orig_amt
        require_avail: Optional[int] = None
        if comp_dir == "debit":
            overdraft_ok = _validate_overdraft_policy(
                workspace_type=ws_type,
                membership_role=membership_role,
                account=acc,
                amount_minor=orig_amt,
                allow_negative_balance=False,
            )
            if not overdraft_ok:
                require_avail = orig_amt

        new_avail, new_posted = await _apply_atomic_balance_delta(
            db,
            account_id=acc_id_val,
            workspace_id=ws_id,
            delta_minor=comp_delta,
            require_sufficient_available=require_avail,
        )

        # Preserve original amount/ledger immutably; update only status lifecycle marker
        orig.status = "reversed"
        now = datetime.now(timezone.utc)
        rev_tx_id = str(uuid.uuid4())
        rev_tx = Transaction(
            id=rev_tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=acc_id_val,
            category_id=orig_cat,
            parent_transaction_id=orig_id,
            amount_minor=orig_amt,
            direction=comp_dir,
            txn_type=comp_dir,
            currency=orig_cur,
            balance_after_minor=new_posted,
            date=now,
            payee_merchant=f"Reversal: {orig_payee}",
            description=reason or f"Compensating reversal for transaction {orig_id}",
            source="reversal",
            confidence=1.0,
            needs_review=False,
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"rev:{ws_id}:{orig_id}:{rev_tx_id}".encode()).hexdigest(),
            idempotency_key=idempotency_key,
            notes=reason,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(rev_tx)
        await db.flush()

        rev_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=acc_id_val,
            transaction_id=rev_tx.id,
            entry_type="reversal",
            amount_minor=comp_delta,
            balance_after_minor=new_posted,
            currency=orig_cur,
            created_at=now,
        )
        db.add(rev_entry)

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="REVERSE_TRANSACTION",
                entity_type="transaction",
                entity_id=orig_id,
                old_values={"status": "succeeded"},
                new_values={
                    "status": "reversed",
                    "reversal_transaction_id": rev_tx.id,
                    "compensating_delta_minor": comp_delta,
                    "balance_after_minor": new_posted,
                    "reason": reason,
                },
            )
        )

        body = {
            "original_transaction_id": orig_id,
            "original_status": "reversed",
            "reversal_transaction": serialize_transaction(rev_tx),
            "ledger_entry": serialize_ledger_entry(rev_entry),
            "account": {
                "id": acc_id_val,
                "available_balance_minor": new_avail,
                "posted_balance_minor": new_posted,
            },
        }
        return 200, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="reverse_transaction",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def commit_import_batch(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    ingest_id: str,
    apply_to_balance: Optional[bool] = None,
    skip_exact_duplicates: bool = True,
    ambiguous_decisions: Optional[dict[str, str]] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Atomically confirm a preview RawIngest batch:
    - Re-checks active SHA-256 duplicate files & active transaction dedupe/references under write lock.
    - Flags ambiguous duplicates for review rather than discarding legitimate transactions.
    - When apply_to_balance=True, posts chronological LedgerEntry records and updates Account balances atomically.
    - When apply_to_balance=False (historical backfill), records transactions without double-counting existing balances.
    """
    ws_id = workspace.id
    ws_type = workspace.workspace_type
    decisions = {str(k): str(v).strip().lower() for k, v in (ambiguous_decisions or {}).items()}
    req_payload = {
        "ingest_id": ingest_id,
        "apply_to_balance": apply_to_balance,
        "skip_exact_duplicates": bool(skip_exact_duplicates),
        "ambiguous_decisions": decisions,
    }
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4()) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        ingest_stmt = select(RawIngest).where(RawIngest.id == ingest_id, RawIngest.workspace_id == ws_id)
        if not _is_sqlite(db):
            ingest_stmt = ingest_stmt.with_for_update()
        raw_ingest = (await db.execute(ingest_stmt)).scalars().first()
        if not raw_ingest:
            raise LedgerServiceError(status_code=404, code="INGEST_NOT_FOUND", message="Import batch not found.")
        if raw_ingest.status in {"confirmed", "processed"}:
            raise LedgerServiceError(status_code=409, code="ALREADY_CONFIRMED", message="Import batch has already been confirmed.")
        if raw_ingest.status in {"reversed", "rolled_back"}:
            raise LedgerServiceError(status_code=409, code="BATCH_REVERSED", message="Reversed import batch cannot be confirmed.")
        if not raw_ingest.account_id:
            raise LedgerServiceError(status_code=409, code="MISSING_ACCOUNT", message="Import batch has no target account.")

        if raw_ingest.file_sha256:
            dup_file = (
                await db.execute(
                    select(RawIngest).where(
                        RawIngest.workspace_id == ws_id,
                        RawIngest.file_sha256 == raw_ingest.file_sha256,
                        RawIngest.status.in_(["processed", "confirmed"]),
                        RawIngest.id != raw_ingest.id,
                    )
                )
            ).scalars().first()
            if dup_file:
                raise LedgerServiceError(
                    status_code=409,
                    code="DUPLICATE_FILE",
                    message=f"Duplicate file upload rejected (already confirmed in batch {dup_file.id}).",
                    details={"existing_ingest_id": dup_file.id},
                )

        acc = await _fetch_account_locked(db, account_id=raw_ingest.account_id, workspace_id=ws_id)
        acc_id_val = acc.id
        acc_currency = acc.currency
        effective_apply = (
            bool(apply_to_balance)
            if apply_to_balance is not None
            else (acc.posted_balance_minor == 0)
        )

        # Load workspace categorization context (rules, learned preferences, categories)
        cat_ctx = await load_workspace_categorization_context(db, ws_id)

        # Re-read active dedupe hashes & bank references under write lock
        active_rows = (
            await db.execute(
                select(Transaction.id, Transaction.dedupe_hash, Transaction.upi_ref).where(
                    Transaction.workspace_id == ws_id,
                    Transaction.account_id == acc_id_val,
                    Transaction.is_deleted == False,
                    Transaction.status != "reversed",
                )
            )
        ).all()
        active_hashes = {r[1] for r in active_rows}
        active_refs = {r[2] for r in active_rows if r[2]}

        preview_rows = list(raw_ingest.preview_rows or [])
        # Process chronologically when posting to ledger
        ordered_rows = sorted(
            preview_rows,
            key=lambda r: (str(r.get("date", "")), int(r.get("row_index", 0))),
        )

        now = datetime.now(timezone.utc)
        inserted_txs: list[dict[str, Any]] = []
        ws_events: list[dict[str, Any]] = []
        skipped_exact = 0
        skipped_ambiguous = 0
        flagged_duplicates = 0

        for row in ordered_rows:
            row_idx = int(row.get("row_index", 0))
            dup_status = row.get("duplicate_status", "new")
            upi_ref = row.get("upi_ref")
            base_hash = row["dedupe_hash"]

            # Live concurrency check against committed rows
            if upi_ref and upi_ref in active_refs:
                dup_status = "exact_duplicate"
            elif base_hash in active_hashes and dup_status == "new":
                dup_status = "ambiguous_duplicate"
                if not row.get("duplicate_reason"):
                    row["duplicate_reason"] = "Suspected duplicate transaction detected during confirmation."

            if dup_status == "exact_duplicate" and skip_exact_duplicates:
                skipped_exact += 1
                continue

            is_ambiguous = dup_status == "ambiguous_duplicate"
            if is_ambiguous:
                decision = decisions.get(str(row_idx), "include")
                if decision == "skip":
                    skipped_ambiguous += 1
                    continue

            amount_minor = int(row["amount_minor"])
            direction = "credit" if row.get("direction") == "credit" else "debit"
            tx_dt = datetime.fromisoformat(str(row["date"]).replace("Z", "+00:00"))
            if tx_dt.tzinfo is None:
                tx_dt = tx_dt.replace(tzinfo=timezone.utc)

            # Disambiguate hash when keeping a legitimate duplicate candidate without unique RRN
            final_hash = base_hash
            if final_hash in active_hashes:
                final_hash = hashlib.sha256(f"{base_hash}:ambig:{raw_ingest.id}:{row_idx}".encode("utf-8")).hexdigest()

            cat_res = classify_with_context(
                cat_ctx,
                payee_merchant=str(row["payee_merchant"]),
                vpa=row.get("vpa"),
                description=row.get("description") or "",
                direction=direction,
            )

            if effective_apply:
                signed_delta = amount_minor if direction == "credit" else -amount_minor
                require_avail: Optional[int] = None
                if direction == "debit":
                    overdraft_ok = _validate_overdraft_policy(
                        workspace_type=ws_type,
                        membership_role=membership_role,
                        account=acc,
                        amount_minor=amount_minor,
                        allow_negative_balance=False,
                    )
                    if not overdraft_ok:
                        require_avail = amount_minor

                new_avail, new_posted = await _apply_atomic_balance_delta(
                    db,
                    account_id=acc_id_val,
                    workspace_id=ws_id,
                    delta_minor=signed_delta,
                    require_sufficient_available=require_avail,
                )
                acc.available_balance_minor = new_avail
                acc.posted_balance_minor = new_posted
                bal_after_minor = new_posted
            else:
                bal_after_minor = row.get("balance_after_minor")

            tx_id = str(uuid.uuid4())
            tx = Transaction(
                id=tx_id,
                workspace_id=ws_id,
                user_id=user_id,
                account_id=acc_id_val,
                category_id=cat_res["category_id"],
                suggested_category_id=cat_res["suggested_category_id"],
                raw_ingest_id=raw_ingest.id,
                amount_minor=amount_minor,
                direction=direction,
                txn_type=direction,
                currency=acc_currency,
                balance_after_minor=bal_after_minor,
                date=tx_dt,
                payee_merchant=str(row["payee_merchant"])[:255],
                upi_ref=upi_ref,
                vpa=row.get("vpa"),
                description=row.get("description"),
                source=cat_res["source"],
                confidence=cat_res["confidence"],
                needs_review=cat_res["needs_review"],
                category_review_status=cat_res["review_status"],
                category_alternatives=cat_res["alternatives"],
                explanation_text=cat_res["explanation"],
                status="succeeded",
                is_flagged=bool(is_ambiguous),
                flag_type="duplicate_candidate" if is_ambiguous else None,
                flag_reason=row.get("duplicate_reason") if is_ambiguous else None,
                dedupe_hash=final_hash,
                idempotency_key=idempotency_key,
                is_deleted=False,
                created_at=now,
                updated_at=now,
            )
            db.add(tx)
            await db.flush()

            if effective_apply:
                signed_delta = amount_minor if direction == "credit" else -amount_minor
                db.add(
                    LedgerEntry(
                        id=str(uuid.uuid4()),
                        workspace_id=ws_id,
                        account_id=acc_id_val,
                        transaction_id=tx.id,
                        entry_type=direction,
                        amount_minor=signed_delta,
                        balance_after_minor=bal_after_minor,
                        currency=acc_currency,
                        created_at=now,
                    )
                )

            if direction == "debit" and not is_ambiguous:
                anom_events = await evaluate_and_record_transaction_anomaly(
                    db,
                    tx=tx,
                    workspace_id=ws_id,
                    workspace_type=ws_type,
                    is_historical_import=not effective_apply,
                )
                ws_events.extend(anom_events)

            active_hashes.add(final_hash)
            if upi_ref:
                active_refs.add(upi_ref)
            if is_ambiguous:
                flagged_duplicates += 1
            inserted_txs.append(serialize_transaction(tx))

        raw_ingest.status = "confirmed"
        raw_ingest.apply_to_balance = effective_apply
        raw_ingest.row_count = len(inserted_txs)
        raw_ingest.duplicate_count = skipped_exact
        raw_ingest.ambiguous_count = flagged_duplicates
        raw_ingest.confirmed_at = now

        # Re-read final authoritative account balances
        final_acc = (await db.execute(select(Account).where(Account.id == acc_id_val))).scalars().one()

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="CONFIRM_IMPORT",
                entity_type="raw_ingest",
                entity_id=raw_ingest.id,
                new_values={
                    "account_id": acc_id_val,
                    "apply_to_balance": effective_apply,
                    "inserted_count": len(inserted_txs),
                    "skipped_exact": skipped_exact,
                    "skipped_ambiguous": skipped_ambiguous,
                    "flagged_duplicates": flagged_duplicates,
                    "posted_balance_minor": final_acc.posted_balance_minor,
                },
            )
        )

        body = {
            "success": True,
            "workspace_id": ws_id,
            "ingest_id": raw_ingest.id,
            "status": "confirmed",
            "apply_to_balance": effective_apply,
            "bank_detected": raw_ingest.bank_detected,
            "inserted_count": len(inserted_txs),
            "skipped_exact_count": skipped_exact,
            "skipped_ambiguous_count": skipped_ambiguous,
            "flagged_duplicates_count": flagged_duplicates,
            "account": serialize_account(final_acc),
            "transactions": inserted_txs,
            "_ws_events": ws_events,
        }
        return 200, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="confirm_import",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def reverse_import_batch(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    ingest_id: str,
    reason: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Safely reverse an imported statement batch without deleting financial history:
    - Marks active imported rows status='reversed' (preserving audit trail, is_deleted=False).
    - If the batch updated Account balances (apply_to_balance=True), posts compensating
      reversal transactions and immutable LedgerEntry(entry_type='reversal') rows atomically.
    """
    ws_id = workspace.id
    ws_type = workspace.workspace_type
    req_payload = {"ingest_id": ingest_id, "reason": reason or ""}
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4()) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        ingest_stmt = select(RawIngest).where(RawIngest.id == ingest_id, RawIngest.workspace_id == ws_id)
        if not _is_sqlite(db):
            ingest_stmt = ingest_stmt.with_for_update()
        raw_ingest = (await db.execute(ingest_stmt)).scalars().first()
        if not raw_ingest:
            raise LedgerServiceError(status_code=404, code="INGEST_NOT_FOUND", message="Import batch not found.")
        if raw_ingest.status == "preview":
            raise LedgerServiceError(status_code=409, code="CANNOT_REVERSE_PREVIEW", message="Preview import has not been confirmed.")
        if raw_ingest.status in {"reversed", "rolled_back"}:
            raise LedgerServiceError(status_code=409, code="ALREADY_REVERSED", message="Import batch has already been reversed.")

        tx_stmt = (
            select(Transaction)
            .where(
                Transaction.raw_ingest_id == ingest_id,
                Transaction.workspace_id == ws_id,
                Transaction.is_deleted == False,
                Transaction.status == "succeeded",
                Transaction.source != "reversal",
            )
            .order_by(Transaction.date.desc(), Transaction.created_at.desc())
        )
        if not _is_sqlite(db):
            tx_stmt = tx_stmt.with_for_update()
        txs = (await db.execute(tx_stmt)).scalars().all()

        now = datetime.now(timezone.utc)
        reversed_count = 0
        acc_payload: Optional[dict[str, Any]] = None

        if raw_ingest.apply_to_balance and raw_ingest.account_id:
            acc = await _fetch_account_locked(db, account_id=raw_ingest.account_id, workspace_id=ws_id)
            acc_id_val = acc.id
            ordered_txs = sorted(txs, key=lambda t: 0 if t.direction == "debit" else 1)
            for orig in ordered_txs:
                comp_dir = "credit" if orig.direction == "debit" else "debit"
                comp_delta = orig.amount_minor if comp_dir == "credit" else -orig.amount_minor
                require_avail: Optional[int] = None
                if comp_dir == "debit":
                    overdraft_ok = _validate_overdraft_policy(
                        workspace_type=ws_type,
                        membership_role=membership_role,
                        account=acc,
                        amount_minor=orig.amount_minor,
                        allow_negative_balance=False,
                    )
                    if not overdraft_ok:
                        require_avail = orig.amount_minor

                new_avail, new_posted = await _apply_atomic_balance_delta(
                    db,
                    account_id=acc_id_val,
                    workspace_id=ws_id,
                    delta_minor=comp_delta,
                    require_sufficient_available=require_avail,
                )
                acc.available_balance_minor = new_avail
                acc.posted_balance_minor = new_posted
                orig.status = "reversed"
                orig.updated_at = now
                rev_tx_id = str(uuid.uuid4())
                rev_tx = Transaction(
                    id=rev_tx_id,
                    workspace_id=ws_id,
                    user_id=user_id,
                    account_id=acc_id_val,
                    category_id=orig.category_id,
                    raw_ingest_id=raw_ingest.id,
                    parent_transaction_id=orig.id,
                    amount_minor=orig.amount_minor,
                    direction=comp_dir,
                    txn_type=comp_dir,
                    currency=orig.currency,
                    balance_after_minor=new_posted,
                    date=now,
                    payee_merchant=f"Reversal: {orig.payee_merchant}",
                    description=reason or f"Import batch reversal for {orig.id}",
                    source="reversal",
                    confidence=1.0,
                    needs_review=False,
                    status="succeeded",
                    dedupe_hash=hashlib.sha256(f"imp_rev:{ws_id}:{orig.id}:{rev_tx_id}".encode()).hexdigest(),
                    idempotency_key=idempotency_key,
                    notes=reason,
                    is_deleted=False,
                    created_at=now,
                    updated_at=now,
                )
                db.add(rev_tx)
                await db.flush()
                db.add(
                    LedgerEntry(
                        id=str(uuid.uuid4()),
                        workspace_id=ws_id,
                        account_id=acc_id_val,
                        transaction_id=rev_tx.id,
                        entry_type="reversal",
                        amount_minor=comp_delta,
                        balance_after_minor=new_posted,
                        currency=orig.currency,
                        created_at=now,
                    )
                )
                reversed_count += 1

            final_acc = (await db.execute(select(Account).where(Account.id == acc_id_val))).scalars().one()
            acc_payload = serialize_account(final_acc)
        else:
            for orig in txs:
                orig.status = "reversed"
                orig.updated_at = now
                reversed_count += 1
            if raw_ingest.account_id:
                acc_row = (
                    await db.execute(select(Account).where(Account.id == raw_ingest.account_id, Account.workspace_id == ws_id))
                ).scalars().first()
                if acc_row:
                    acc_payload = serialize_account(acc_row)

        raw_ingest.status = "reversed"
        raw_ingest.reversed_at = now

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="REVERSE_IMPORT",
                entity_type="raw_ingest",
                entity_id=raw_ingest.id,
                new_values={
                    "status": "reversed",
                    "apply_to_balance": raw_ingest.apply_to_balance,
                    "reversed_count": reversed_count,
                    "reason": reason,
                },
            )
        )

        body = {
            "success": True,
            "workspace_id": ws_id,
            "ingest_id": raw_ingest.id,
            "status": "reversed",
            "apply_to_balance": raw_ingest.apply_to_balance,
            "reversed_count": reversed_count,
            "account": acc_payload,
            "message": f"Statement import '{raw_ingest.file_name}' reversed safely ({reversed_count} transactions).",
        }
        return 200, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="reverse_import",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def review_duplicate_transaction(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    transaction_id: str,
    decision: str,
    notes: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Resolve a flagged duplicate candidate:
    - 'keep': marks transaction legitimate (clears is_flagged, needs_review, flag_type/reason).
    - 'discard': reverses ledger impact if posted to balance, else marks status='reversed' without deleting history.
    """
    norm_dec = decision.strip().lower()
    if norm_dec not in {"keep", "discard"}:
        raise LedgerServiceError(status_code=422, code="INVALID_DECISION", message="decision must be 'keep' or 'discard'.")

    ws_id = workspace.id
    ws_type = workspace.workspace_type
    req_payload = {"transaction_id": transaction_id, "decision": norm_dec, "notes": notes or ""}
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4()) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        tx_stmt = select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.workspace_id == ws_id,
            Transaction.is_deleted == False,
        )
        if not _is_sqlite(db):
            tx_stmt = tx_stmt.with_for_update()
        tx = (await db.execute(tx_stmt)).scalars().first()
        if not tx:
            raise LedgerServiceError(status_code=404, code="TRANSACTION_NOT_FOUND", message="Transaction not found in active workspace.")

        now = datetime.now(timezone.utc)
        reversal_entry_payload: Optional[dict[str, Any]] = None

        if norm_dec == "keep":
            # Keep duplicate review independent of category review (`needs_review`)
            tx.is_flagged = False
            tx.flag_type = None
            tx.flag_reason = None
            if notes is not None:
                tx.notes = notes
            tx.updated_at = now
        else:
            if tx.status == "reversed":
                raise LedgerServiceError(status_code=409, code="ALREADY_REVERSED", message="Duplicate transaction is already reversed.")

            # Check if this transaction posted a balance-mutating LedgerEntry
            has_ledger = (
                await db.execute(
                    select(LedgerEntry.id).where(
                        LedgerEntry.workspace_id == ws_id,
                        LedgerEntry.transaction_id == tx.id,
                    )
                )
            ).scalars().first() is not None

            if has_ledger and tx.account_id:
                acc = await _fetch_account_locked(db, account_id=tx.account_id, workspace_id=ws_id)
                comp_dir = "credit" if tx.direction == "debit" else "debit"
                comp_delta = tx.amount_minor if comp_dir == "credit" else -tx.amount_minor
                require_avail: Optional[int] = None
                if comp_dir == "debit":
                    overdraft_ok = _validate_overdraft_policy(
                        workspace_type=ws_type,
                        membership_role=membership_role,
                        account=acc,
                        amount_minor=tx.amount_minor,
                        allow_negative_balance=False,
                    )
                    if not overdraft_ok:
                        require_avail = tx.amount_minor

                _, new_posted = await _apply_atomic_balance_delta(
                    db,
                    account_id=acc.id,
                    workspace_id=ws_id,
                    delta_minor=comp_delta,
                    require_sufficient_available=require_avail,
                )
                rev_tx_id = str(uuid.uuid4())
                rev_tx = Transaction(
                    id=rev_tx_id,
                    workspace_id=ws_id,
                    user_id=user_id,
                    account_id=acc.id,
                    category_id=tx.category_id,
                    raw_ingest_id=tx.raw_ingest_id,
                    parent_transaction_id=tx.id,
                    amount_minor=tx.amount_minor,
                    direction=comp_dir,
                    txn_type=comp_dir,
                    currency=tx.currency,
                    balance_after_minor=new_posted,
                    date=now,
                    payee_merchant=f"Duplicate Reversal: {tx.payee_merchant}",
                    description=notes or f"Duplicate discarded for {tx.id}",
                    source="reversal",
                    confidence=1.0,
                    needs_review=False,
                    status="succeeded",
                    dedupe_hash=hashlib.sha256(f"dup_rev:{ws_id}:{tx.id}:{rev_tx_id}".encode()).hexdigest(),
                    idempotency_key=idempotency_key,
                    notes=notes,
                    is_deleted=False,
                    created_at=now,
                    updated_at=now,
                )
                db.add(rev_tx)
                await db.flush()
                rev_entry = LedgerEntry(
                    id=str(uuid.uuid4()),
                    workspace_id=ws_id,
                    account_id=acc.id,
                    transaction_id=rev_tx.id,
                    entry_type="reversal",
                    amount_minor=comp_delta,
                    balance_after_minor=new_posted,
                    currency=tx.currency,
                    created_at=now,
                )
                db.add(rev_entry)
                reversal_entry_payload = serialize_ledger_entry(rev_entry)

            tx.status = "reversed"
            tx.is_flagged = False
            tx.needs_review = False
            tx.flag_type = "confirmed_duplicate"
            if notes is not None:
                tx.notes = notes
            tx.updated_at = now

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="REVIEW_DUPLICATE_TRANSACTION",
                entity_type="transaction",
                entity_id=tx.id,
                new_values={"decision": norm_dec, "status": tx.status, "notes": notes},
            )
        )

        body = {
            "success": True,
            "decision": norm_dec,
            "transaction": serialize_transaction(tx),
            "reversal_ledger_entry": reversal_entry_payload,
        }
        return 200, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="review_duplicate",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def contribute_to_goal_ledger(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    membership_role: str,
    goal_id: str,
    account_id: str,
    amount_minor: int,
    notes: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Atomically fund a savings goal from an authorized workspace account:
    - Validates goal ownership & active status
    - Enforces overdraft / sufficient available balance via _validate_overdraft_policy
    - Debits Account atomically via _apply_atomic_balance_delta
    - Appends immutable Transaction (source='goal_contribution'), LedgerEntry, GoalContribution, and AuditLog
    - Increments Goal.current_amount_minor & updates is_achieved in the same DB transaction
    """
    if amount_minor <= 0:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_AMOUNT",
            message="Goal contribution amount_minor must be positive.",
        )

    ws_id = workspace.id
    ws_type = workspace.workspace_type
    req_payload = {
        "goal_id": goal_id,
        "account_id": account_id,
        "amount_minor": int(amount_minor),
        "notes": notes or "",
    }
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4()) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        g_stmt = select(Goal).where(Goal.id == goal_id, Goal.workspace_id == ws_id)
        if not _is_sqlite(db):
            g_stmt = g_stmt.with_for_update()
        goal = (await db.execute(g_stmt)).scalars().first()
        if not goal:
            raise LedgerServiceError(status_code=404, code="GOAL_NOT_FOUND", message="Savings goal not found.")
        if not goal.is_active:
            raise LedgerServiceError(status_code=409, code="GOAL_ARCHIVED", message="Archived goals cannot receive contributions.")

        acc = await _fetch_account_locked(db, account_id=account_id, workspace_id=ws_id)
        acc_id_val = acc.id
        acc_currency = acc.currency
        goal_name = goal.name

        overdraft_ok = _validate_overdraft_policy(
            workspace_type=ws_type,
            membership_role=membership_role,
            account=acc,
            amount_minor=amount_minor,
            allow_negative_balance=False,
        )
        require_avail = None if overdraft_ok else amount_minor

        new_avail, new_posted = await _apply_atomic_balance_delta(
            db,
            account_id=acc_id_val,
            workspace_id=ws_id,
            delta_minor=-amount_minor,
            require_sufficient_available=require_avail,
        )

        now = datetime.now(timezone.utc)
        tx_id = str(uuid.uuid4())
        tx = Transaction(
            id=tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=acc_id_val,
            amount_minor=amount_minor,
            direction="debit",
            txn_type="debit",
            currency=acc_currency,
            balance_after_minor=new_posted,
            date=now,
            payee_merchant=f"Goal: {goal_name}"[:255],
            description=notes or f"Contribution toward goal '{goal_name}'",
            source="goal_contribution",
            confidence=1.0,
            needs_review=False,
            category_review_status="manual",
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"goal:{ws_id}:{goal.id}:{tx_id}".encode("utf-8")).hexdigest(),
            idempotency_key=idempotency_key,
            notes=notes,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(tx)
        await db.flush()

        entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=acc_id_val,
            transaction_id=tx.id,
            entry_type="debit",
            amount_minor=-amount_minor,
            balance_after_minor=new_posted,
            currency=acc_currency,
            created_at=now,
        )
        db.add(entry)

        contrib = GoalContribution(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            goal_id=goal.id,
            account_id=acc_id_val,
            transaction_id=tx.id,
            amount_minor=amount_minor,
            created_at=now,
        )
        db.add(contrib)

        goal.current_amount_minor = int(goal.current_amount_minor) + amount_minor
        goal.is_achieved = goal.current_amount_minor >= int(goal.target_amount_minor)
        goal.updated_at = now

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="GOAL_CONTRIBUTION",
                entity_type="goal",
                entity_id=goal.id,
                new_values={
                    "account_id": acc_id_val,
                    "amount_minor": amount_minor,
                    "new_goal_balance_minor": goal.current_amount_minor,
                    "transaction_id": tx.id,
                },
            )
        )

        body = {
            "success": True,
            "goal_id": goal.id,
            "contribution_id": contrib.id,
            "amount_minor": amount_minor,
            "new_balance_minor": goal.current_amount_minor,
            "new_balance": paise_to_rupees(goal.current_amount_minor),
            "target_amount_minor": int(goal.target_amount_minor),
            "is_achieved": goal.is_achieved,
            "transaction": serialize_transaction(tx),
            "ledger_entry": serialize_ledger_entry(entry),
            "account": {
                "id": acc_id_val,
                "available_balance_minor": new_avail,
                "posted_balance_minor": new_posted,
                "currency": acc_currency,
            },
        }
        return 200, body

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="goal_contribution",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


# ==============================================================================
# T4 — MINOR PAYMENT HOLDS, PARENTAL APPROVALS & ALLOWANCE TRANSFERS
# ==============================================================================


async def _apply_available_hold_delta(
    db: AsyncSession,
    *,
    account_id: str,
    workspace_id: str,
    delta_avail_minor: int,
    require_sufficient_available: Optional[int] = None,
) -> tuple[int, int]:
    """Mutate only available_balance_minor (reserve or release authorization hold)."""
    now = datetime.now(timezone.utc)
    stmt = update(Account).where(
        Account.id == account_id,
        Account.workspace_id == workspace_id,
        Account.is_active == True,
    )
    if require_sufficient_available is not None:
        stmt = stmt.where(Account.available_balance_minor >= require_sufficient_available)
    stmt = stmt.values(
        available_balance_minor=Account.available_balance_minor + delta_avail_minor,
        updated_at=now,
    )
    res = await db.execute(stmt)
    if res.rowcount != 1:
        raise LedgerServiceError(
            status_code=422,
            code="INSUFFICIENT_FUNDS",
            message="Insufficient available balance or inactive account for hold update.",
            details={"account_id": account_id},
        )
    row = (
        await db.execute(
            select(Account.available_balance_minor, Account.posted_balance_minor).where(Account.id == account_id)
        )
    ).one()
    return int(row[0]), int(row[1])


async def _apply_posted_settlement_delta(
    db: AsyncSession,
    *,
    account_id: str,
    workspace_id: str,
    delta_posted_minor: int,
    require_sufficient_posted: Optional[int] = None,
) -> tuple[int, int]:
    """Mutate only posted_balance_minor when settling a previously reserved hold."""
    now = datetime.now(timezone.utc)
    stmt = update(Account).where(
        Account.id == account_id,
        Account.workspace_id == workspace_id,
        Account.is_active == True,
    )
    if require_sufficient_posted is not None:
        stmt = stmt.where(Account.posted_balance_minor >= require_sufficient_posted)
    stmt = stmt.values(
        posted_balance_minor=Account.posted_balance_minor + delta_posted_minor,
        updated_at=now,
    )
    res = await db.execute(stmt)
    if res.rowcount != 1:
        raise LedgerServiceError(
            status_code=422,
            code="INSUFFICIENT_FUNDS",
            message="Insufficient posted balance or inactive account during hold settlement.",
            details={"account_id": account_id},
        )
    row = (
        await db.execute(
            select(Account.available_balance_minor, Account.posted_balance_minor).where(Account.id == account_id)
        )
    ).one()
    return int(row[0]), int(row[1])


def serialize_approval_request(req: ApprovalRequest) -> dict[str, Any]:
    return {
        "id": req.id,
        "link_id": req.link_id,
        "parent_workspace_id": req.parent_workspace_id,
        "minor_workspace_id": req.minor_workspace_id,
        "requested_by_user_id": req.requested_by_user_id,
        "account_id": req.account_id,
        "category_id": req.category_id,
        "transaction_id": req.transaction_id,
        "payee_merchant": req.payee_merchant,
        "vpa": req.vpa,
        "amount_minor": int(req.amount_minor),
        "amount_inr": paise_to_rupees(int(req.amount_minor)),
        "threshold_snapshot_minor": int(req.threshold_snapshot_minor),
        "category_name": req.category_name,
        "trigger_reason": req.trigger_reason,
        "purpose_note": req.purpose_note,
        "status": req.status,
        "expires_at": req.expires_at.isoformat() if req.expires_at else None,
        "decided_by_user_id": req.decided_by_user_id,
        "parent_note": req.parent_note,
        "decided_at": req.decided_at.isoformat() if req.decided_at else None,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


def serialize_allowance_allocation(alloc: AllowanceAllocation) -> dict[str, Any]:
    return {
        "id": alloc.id,
        "link_id": alloc.link_id,
        "parent_workspace_id": alloc.parent_workspace_id,
        "minor_workspace_id": alloc.minor_workspace_id,
        "parent_account_id": alloc.parent_account_id,
        "minor_account_id": alloc.minor_account_id,
        "debit_tx_id": alloc.debit_tx_id,
        "credit_tx_id": alloc.credit_tx_id,
        "amount_minor": int(alloc.amount_minor),
        "amount_inr": paise_to_rupees(int(alloc.amount_minor)),
        "frequency": alloc.frequency,
        "allocation_type": alloc.allocation_type,
        "period_key": alloc.period_key,
        "notes": alloc.notes,
        "created_at": alloc.created_at.isoformat() if alloc.created_at else None,
    }


def _compute_next_allowance_due(now: datetime, frequency: str) -> Optional[datetime]:
    freq = (frequency or "monthly").strip().lower()
    if freq == "daily":
        return now + timedelta(days=1)
    if freq == "weekly":
        return now + timedelta(weeks=1)
    if freq == "monthly":
        return now + timedelta(days=30)
    return None


def _current_allowance_period_key(now: datetime, frequency: str) -> str:
    freq = (frequency or "monthly").strip().lower()
    if freq == "daily":
        return now.strftime("daily:%Y-%m-%d")
    if freq == "weekly":
        iso = now.isocalendar()
        return f"weekly:{iso.year}-W{iso.week:02d}"
    if freq == "monthly":
        return now.strftime("monthly:%Y-%m")
    return now.strftime("on_demand:%Y-%m-%dT%H%M%S")


def _pref_enabled(link: Optional[ParentMinorLink], key: str) -> bool:
    if not link or not isinstance(link.notification_preferences, dict):
        return True
    val = link.notification_preferences.get(key)
    return True if val is None else bool(val)


async def submit_minor_payment(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    account_id: str,
    amount_minor: int,
    payee_merchant: str,
    category_id: Optional[str] = None,
    vpa: Optional[str] = None,
    purpose_note: Optional[str] = None,
    description: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    if workspace.workspace_type != "minor":
        raise LedgerServiceError(
            status_code=403,
            code="INVALID_WORKSPACE_TYPE",
            message="Simulated minor payment submission is strictly restricted to minor workspaces.",
        )
    if amount_minor <= 0:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_AMOUNT",
            message="Payment amount_minor must be positive.",
        )
    clean_merchant = payee_merchant.strip()
    if not clean_merchant:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_MERCHANT",
            message="payee_merchant is required.",
        )

    ws_id = workspace.id
    req_payload = {
        "account_id": account_id,
        "amount_minor": int(amount_minor),
        "payee_merchant": clean_merchant,
        "category_id": category_id,
        "vpa": vpa,
        "purpose_note": purpose_note,
    }
    req_hash = canonical_request_hash(req_payload) if idempotency_key else None
    restrict_key = idempotency_key or str(uuid.uuid4())

    async def _op() -> tuple[int, dict[str, Any]]:
        now = datetime.now(timezone.utc)
        acc = await _fetch_account_locked(db, account_id=account_id, workspace_id=ws_id)
        acc_id_val = acc.id
        acc_currency = acc.currency
        cur_avail = int(acc.available_balance_minor)
        cur_posted = int(acc.posted_balance_minor)

        if cur_avail < amount_minor:
            raise LedgerServiceError(
                status_code=422,
                code="INSUFFICIENT_FUNDS",
                message="Insufficient available balance to initiate payment.",
                details={
                    "account_id": acc_id_val,
                    "available_balance_minor": cur_avail,
                    "requested_amount_minor": amount_minor,
                },
            )

        cat_ctx = await load_workspace_categorization_context(db, ws_id)
        if category_id is not None and category_id not in cat_ctx.cat_by_id:
            raise LedgerServiceError(
                status_code=404,
                code="CATEGORY_NOT_FOUND",
                message="Selected category was not found in the active workspace.",
            )
        cat_res = classify_with_context(
            cat_ctx,
            payee_merchant=clean_merchant,
            vpa=vpa,
            description=description or purpose_note or "",
            direction="debit",
            explicit_category_id=category_id,
        )
        resolved_cat_id = cat_res["category_id"]
        cat_obj = cat_ctx.cat_by_id.get(resolved_cat_id) if resolved_cat_id else None
        cat_name = cat_obj.name if cat_obj else "Uncategorized"

        policy = await evaluate_minor_spending_policy(
            db,
            minor_workspace_id=ws_id,
            amount_minor=amount_minor,
            payee_merchant=clean_merchant,
            vpa=vpa,
            description=description or purpose_note or "",
            category_id=resolved_cat_id,
            now=now,
        )

        ws_events: list[dict[str, Any]] = []
        if not policy.allowed:
            db.add(
                AuditLog(
                    workspace_id=ws_id,
                    user_id=user_id,
                    action="SPENDING_POLICY_TRIGGERED",
                    entity_type="workspace",
                    entity_id=ws_id,
                    new_values={
                        "code": policy.violation_code,
                        "amount_minor": amount_minor,
                        "merchant": clean_merchant,
                        "limits": policy.limits_snapshot,
                    },
                )
            )
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=ws_id,
                    allowed_roles={"owner", "minor_member"},
                    notif_type="spending_restriction",
                    title="Payment Blocked by Spending Policy",
                    message=policy.violation_message or "Blocked by parental spending rules.",
                    severity="warning",
                    action_url="/minor",
                    related_entity_type="workspace",
                    related_entity_id=ws_id,
                    dedupe_prefix=f"minor_restrict:{restrict_key}",
                )
            )
            links_to_notify = (
                await db.execute(
                    select(ParentMinorLink).where(
                        ParentMinorLink.minor_workspace_id == ws_id,
                        ParentMinorLink.link_status.in_(["active", "paused"]),
                    )
                )
            ).scalars().all()
            for lnk in links_to_notify:
                if _pref_enabled(lnk, "on_limit_trigger"):
                    ws_events.extend(
                        await queue_workspace_role_notifications(
                            db,
                            workspace_id=lnk.parent_workspace_id,
                            allowed_roles={"owner", "parent_guardian"},
                            notif_type="spending_restriction",
                            title="Minor Spending Rule Triggered",
                            message=(
                                f"Attempted ₹{paise_to_rupees(amount_minor):,.2f} at {clean_merchant} "
                                f"was blocked ({policy.violation_code})."
                            ),
                            severity="warning",
                            action_url=f"/parent?minor_ws_id={ws_id}",
                            related_entity_type="parent_minor_link",
                            related_entity_id=lnk.id,
                            dedupe_prefix=f"parent_restrict:{lnk.parent_workspace_id}:{restrict_key}",
                        )
                    )
            return 403, {
                "error": True,
                "code": policy.violation_code or "SPENDING_POLICY_VIOLATION",
                "message": policy.violation_message or "Blocked by parental spending policy.",
                "details": policy.limits_snapshot,
                "_ws_events": ws_events,
            }

        tx_id = str(uuid.uuid4())
        dedupe = hashlib.sha256(f"minorpay:{ws_id}:{acc_id_val}:{tx_id}".encode("utf-8")).hexdigest()

        if not policy.requires_approval:
            new_avail, new_posted = await _apply_atomic_balance_delta(
                db,
                account_id=acc_id_val,
                workspace_id=ws_id,
                delta_minor=-amount_minor,
                require_sufficient_available=amount_minor,
            )
            tx = Transaction(
                id=tx_id,
                workspace_id=ws_id,
                user_id=user_id,
                account_id=acc_id_val,
                category_id=resolved_cat_id,
                suggested_category_id=cat_res["suggested_category_id"],
                amount_minor=amount_minor,
                direction="debit",
                txn_type="debit",
                currency=acc_currency,
                balance_after_minor=new_posted,
                date=now,
                payee_merchant=clean_merchant,
                vpa=vpa,
                description=description or purpose_note or f"Minor payment: {clean_merchant}",
                source="minor_payment",
                confidence=cat_res["confidence"],
                needs_review=cat_res["needs_review"],
                category_review_status=cat_res["review_status"],
                category_alternatives=cat_res["alternatives"],
                explanation_text=cat_res["explanation"],
                status="succeeded",
                dedupe_hash=dedupe,
                idempotency_key=idempotency_key,
                notes=purpose_note,
                is_deleted=False,
                created_at=now,
                updated_at=now,
            )
            db.add(tx)
            await db.flush()

            entry = LedgerEntry(
                id=str(uuid.uuid4()),
                workspace_id=ws_id,
                account_id=acc_id_val,
                transaction_id=tx.id,
                entry_type="debit",
                amount_minor=-amount_minor,
                balance_after_minor=new_posted,
                currency=acc_currency,
                created_at=now,
            )
            db.add(entry)

            ws_events.extend(
                await evaluate_and_record_transaction_anomaly(
                    db,
                    tx=tx,
                    workspace_id=ws_id,
                    workspace_type="minor",
                    is_historical_import=False,
                )
            )
            db.add(
                AuditLog(
                    workspace_id=ws_id,
                    user_id=user_id,
                    action="MINOR_PAYMENT_SETTLED",
                    entity_type="transaction",
                    entity_id=tx.id,
                    new_values={
                        "amount_minor": amount_minor,
                        "merchant": clean_merchant,
                        "balance_after_minor": new_posted,
                    },
                )
            )
            return 201, {
                "status": "succeeded",
                "requires_approval": False,
                "transaction": serialize_transaction(tx),
                "ledger_entry": serialize_ledger_entry(entry),
                "approval_request": None,
                "account": {
                    "id": acc_id_val,
                    "available_balance_minor": new_avail,
                    "posted_balance_minor": new_posted,
                    "currency": acc_currency,
                },
                "_ws_events": ws_events,
            }

        # Requires parental approval -> reserve hold on available_balance_minor ONLY
        controlling = policy.controlling_link
        if not controlling:
            raise LedgerServiceError(
                status_code=403,
                code="NO_ACTIVE_PARENT_LINK",
                message="An active linked parent guardian is required for approval.",
            )

        new_avail, cur_posted = await _apply_available_hold_delta(
            db,
            account_id=acc_id_val,
            workspace_id=ws_id,
            delta_avail_minor=-amount_minor,
            require_sufficient_available=amount_minor,
        )

        tx = Transaction(
            id=tx_id,
            workspace_id=ws_id,
            user_id=user_id,
            account_id=acc_id_val,
            category_id=resolved_cat_id,
            suggested_category_id=cat_res["suggested_category_id"],
            amount_minor=amount_minor,
            direction="debit",
            txn_type="debit",
            currency=acc_currency,
            balance_after_minor=cur_posted,
            date=now,
            payee_merchant=clean_merchant,
            vpa=vpa,
            description=description or purpose_note or f"Pending approval payment: {clean_merchant}",
            source="minor_payment",
            confidence=cat_res["confidence"],
            needs_review=cat_res["needs_review"],
            category_review_status=cat_res["review_status"],
            category_alternatives=cat_res["alternatives"],
            explanation_text=cat_res["explanation"],
            status="pending_approval",
            dedupe_hash=dedupe,
            idempotency_key=idempotency_key,
            notes=purpose_note,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(tx)
        await db.flush()

        hold_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=ws_id,
            account_id=acc_id_val,
            transaction_id=tx.id,
            entry_type="hold",
            amount_minor=-amount_minor,
            balance_after_minor=cur_posted,
            currency=acc_currency,
            created_at=now,
        )
        db.add(hold_entry)

        expiry_hours = max(1, int(controlling.approval_expiry_hours or 24))
        expires_at = now + timedelta(hours=expiry_hours)
        req_id = str(uuid.uuid4())
        approval_req = ApprovalRequest(
            id=req_id,
            link_id=controlling.id,
            parent_workspace_id=controlling.parent_workspace_id,
            minor_workspace_id=ws_id,
            requested_by_user_id=user_id,
            account_id=acc_id_val,
            category_id=resolved_cat_id,
            transaction_id=tx.id,
            teen_id=user_id,
            payee_merchant=clean_merchant,
            vpa=vpa,
            amount_minor=amount_minor,
            threshold_snapshot_minor=int(policy.effective_threshold_minor),
            category_name=cat_name,
            trigger_reason=policy.trigger_reason or "threshold_exceeded",
            purpose_note=purpose_note or f"Payment to {clean_merchant}",
            status="pending",
            idempotency_key=idempotency_key,
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        db.add(approval_req)
        await db.flush()

        if _pref_enabled(controlling, "on_approval_needed"):
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=controlling.parent_workspace_id,
                    allowed_roles={"owner", "parent_guardian"},
                    notif_type="new_approval_request",
                    title="Payment Approval Required",
                    message=(
                        f"Minor requested ₹{paise_to_rupees(amount_minor):,.2f} for {clean_merchant} "
                        f"(threshold ₹{paise_to_rupees(policy.effective_threshold_minor):,.2f})."
                    ),
                    severity="warning",
                    action_url=f"/parent?approval_id={req_id}",
                    related_entity_type="approval_request",
                    related_entity_id=req_id,
                    dedupe_prefix=f"approval_req:{req_id}",
                )
            )
        ws_events.extend(
            await queue_workspace_role_notifications(
                db,
                workspace_id=ws_id,
                allowed_roles={"owner", "minor_member"},
                notif_type="payment_pending_approval",
                title="Payment Held Pending Parent Approval",
                message=(
                    f"₹{paise_to_rupees(amount_minor):,.2f} for {clean_merchant} is held pending parent review."
                ),
                severity="info",
                action_url=f"/minor?payment_id={tx.id}",
                related_entity_type="approval_request",
                related_entity_id=req_id,
                dedupe_prefix=f"minor_pending:{req_id}",
            )
        )

        db.add(
            AuditLog(
                workspace_id=ws_id,
                user_id=user_id,
                action="MINOR_PAYMENT_HELD",
                entity_type="approval_request",
                entity_id=req_id,
                new_values={
                    "transaction_id": tx.id,
                    "amount_minor": amount_minor,
                    "parent_workspace_id": controlling.parent_workspace_id,
                    "expires_at": expires_at.isoformat(),
                },
            )
        )
        return 202, {
            "status": "pending_approval",
            "requires_approval": True,
            "transaction": serialize_transaction(tx),
            "ledger_entry": serialize_ledger_entry(hold_entry),
            "approval_request": serialize_approval_request(approval_req),
            "account": {
                "id": acc_id_val,
                "available_balance_minor": new_avail,
                "posted_balance_minor": cur_posted,
                "currency": acc_currency,
            },
            "_ws_events": ws_events,
        }

    return await _run_atomic(
        db,
        _op,
        workspace_id=ws_id,
        operation="minor_payment_submit",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def decide_approval_request(
    db: AsyncSession,
    *,
    parent_workspace_id: str,
    approval_request_id: str,
    decider_user_id: str,
    decision: str,
    parent_note: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    norm_decision = decision.strip().lower()
    if norm_decision in {"approve", "approved"}:
        norm_decision = "approved"
    elif norm_decision in {"reject", "rejected"}:
        norm_decision = "rejected"
    else:
        raise LedgerServiceError(
            status_code=422,
            code="INVALID_DECISION",
            message="decision must be 'approved' or 'rejected'.",
        )

    req_hash = (
        canonical_request_hash(
            {"approval_request_id": approval_request_id, "decision": norm_decision, "parent_note": parent_note}
        )
        if idempotency_key
        else None
    )

    async def _op() -> tuple[int, dict[str, Any]]:
        now = datetime.now(timezone.utc)
        stmt = select(ApprovalRequest).where(
            ApprovalRequest.id == approval_request_id,
            ApprovalRequest.parent_workspace_id == parent_workspace_id,
        )
        if not _is_sqlite(db):
            stmt = stmt.with_for_update()
        req = (await db.execute(stmt)).scalars().first()
        if not req:
            raise LedgerServiceError(
                status_code=404,
                code="APPROVAL_NOT_FOUND",
                message="Approval request not found for this parent workspace.",
            )

        # Ensure parent-minor link is still active for deciding
        active_link = (
            await db.execute(
                select(ParentMinorLink).where(
                    ParentMinorLink.parent_workspace_id == parent_workspace_id,
                    ParentMinorLink.minor_workspace_id == req.minor_workspace_id,
                    ParentMinorLink.link_status == "active",
                )
            )
        ).scalars().first()
        if not active_link:
            raise LedgerServiceError(
                status_code=403,
                code="LINK_NOT_ACTIVE",
                message="Active parent-minor link is required to decide this approval request.",
            )

        if req.status != "pending":
            raise LedgerServiceError(
                status_code=409,
                code="ALREADY_DECIDED",
                message=f"Approval request has already reached terminal state '{req.status}'.",
                details={"status": req.status},
            )

        minor_ws_id = req.minor_workspace_id
        tx_id = req.transaction_id
        acc_id = req.account_id
        req_amt = int(req.amount_minor)

        if not acc_id or not tx_id:
            raise LedgerServiceError(
                status_code=409,
                code="ORPHAN_APPROVAL_REQUEST",
                message="Approval request is missing its underlying account or held transaction.",
            )

        acc = await _fetch_account_locked(db, account_id=acc_id, workspace_id=minor_ws_id)
        tx = (
            await db.execute(
                select(Transaction).where(Transaction.id == tx_id, Transaction.workspace_id == minor_ws_id)
            )
        ).scalars().first()
        if not tx:
            raise LedgerServiceError(
                status_code=404,
                code="TRANSACTION_NOT_FOUND",
                message="Held minor transaction could not be found.",
            )

        exp = req.expires_at
        if exp is not None:
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= now:
                upd_exp = await db.execute(
                    update(ApprovalRequest)
                    .where(ApprovalRequest.id == req.id, ApprovalRequest.status == "pending")
                    .values(status="expired", decided_at=now, updated_at=now)
                )
                if upd_exp.rowcount != 1:
                    raise LedgerServiceError(
                        status_code=409,
                        code="ALREADY_DECIDED",
                        message="Approval request was already finalized concurrently.",
                    )
                new_avail, cur_posted = await _apply_available_hold_delta(
                    db,
                    account_id=acc_id,
                    workspace_id=minor_ws_id,
                    delta_avail_minor=+req_amt,
                )
                tx.status = "expired"
                tx.updated_at = now
                rel_entry = LedgerEntry(
                    id=str(uuid.uuid4()),
                    workspace_id=minor_ws_id,
                    account_id=acc_id,
                    transaction_id=tx.id,
                    entry_type="release",
                    amount_minor=+req_amt,
                    balance_after_minor=cur_posted,
                    currency=acc.currency,
                    created_at=now,
                )
                db.add(rel_entry)
                ws_events = await queue_workspace_role_notifications(
                    db,
                    workspace_id=minor_ws_id,
                    allowed_roles={"owner", "minor_member"},
                    notif_type="payment_expired",
                    title="Payment Approval Expired",
                    message=(
                        f"Your held payment of ₹{paise_to_rupees(req_amt):,.2f} to {req.payee_merchant} "
                        "expired and funds were released back to available balance."
                    ),
                    severity="info",
                    action_url=f"/minor?payment_id={tx.id}",
                    related_entity_type="approval_request",
                    related_entity_id=req.id,
                    dedupe_prefix=f"approval_expired:{req.id}",
                )
                await db.refresh(req)
                return 409, {
                    "error": True,
                    "code": "APPROVAL_EXPIRED",
                    "message": "Approval request expired before decision; held funds have been released.",
                    "approval_request": serialize_approval_request(req),
                    "account": {
                        "id": acc_id,
                        "available_balance_minor": new_avail,
                        "posted_balance_minor": cur_posted,
                        "currency": acc.currency,
                    },
                    "_ws_events": ws_events,
                }

        ws_events: list[dict[str, Any]] = []
        if norm_decision == "rejected":
            upd_rej = await db.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id == req.id, ApprovalRequest.status == "pending")
                .values(
                    status="rejected",
                    decided_by_user_id=decider_user_id,
                    parent_note=parent_note,
                    decided_at=now,
                    updated_at=now,
                )
            )
            if upd_rej.rowcount != 1:
                raise LedgerServiceError(
                    status_code=409,
                    code="ALREADY_DECIDED",
                    message="Approval request was already decided concurrently.",
                )
            new_avail, cur_posted = await _apply_available_hold_delta(
                db,
                account_id=acc_id,
                workspace_id=minor_ws_id,
                delta_avail_minor=+req_amt,
            )
            tx.status = "rejected"
            tx.updated_at = now
            release_entry = LedgerEntry(
                id=str(uuid.uuid4()),
                workspace_id=minor_ws_id,
                account_id=acc_id,
                transaction_id=tx.id,
                entry_type="release",
                amount_minor=+req_amt,
                balance_after_minor=cur_posted,
                currency=acc.currency,
                created_at=now,
            )
            db.add(release_entry)
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=minor_ws_id,
                    allowed_roles={"owner", "minor_member"},
                    notif_type="payment_rejected",
                    title="Payment Rejected by Parent",
                    message=(
                        f"Your payment of ₹{paise_to_rupees(req_amt):,.2f} to {req.payee_merchant} "
                        f"was declined.{' Note: ' + parent_note if parent_note else ''}"
                    ),
                    severity="warning",
                    action_url=f"/minor?payment_id={tx.id}",
                    related_entity_type="approval_request",
                    related_entity_id=req.id,
                    dedupe_prefix=f"approval_decided:{req.id}:rejected",
                )
            )
            db.add(
                AuditLog(
                    workspace_id=parent_workspace_id,
                    user_id=decider_user_id,
                    action="APPROVAL_REJECTED",
                    entity_type="approval_request",
                    entity_id=req.id,
                    new_values={"minor_workspace_id": minor_ws_id, "amount_minor": req_amt, "note": parent_note},
                )
            )
            await db.refresh(req)
            return 200, {
                "success": True,
                "decision": "rejected",
                "approval_request": serialize_approval_request(req),
                "transaction": serialize_transaction(tx),
                "ledger_entry": serialize_ledger_entry(release_entry),
                "account": {
                    "id": acc_id,
                    "available_balance_minor": new_avail,
                    "posted_balance_minor": cur_posted,
                    "currency": acc.currency,
                },
                "_ws_events": ws_events,
            }

        # norm_decision == "approved": re-evaluate spending policy safely before settlement
        recheck = await evaluate_minor_spending_policy(
            db,
            minor_workspace_id=minor_ws_id,
            amount_minor=req_amt,
            payee_merchant=req.payee_merchant,
            vpa=req.vpa,
            description=tx.description or "",
            category_id=req.category_id,
            exclude_tx_id=tx.id,
            check_threshold=False,
            now=now,
        )
        if not recheck.allowed:
            raise LedgerServiceError(
                status_code=403,
                code=recheck.violation_code or "SPENDING_POLICY_VIOLATION",
                message=recheck.violation_message or "Current parental policy blocks settlement of this payment.",
                details=recheck.limits_snapshot,
            )

        upd_app = await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == req.id, ApprovalRequest.status == "pending")
            .values(
                status="approved",
                decided_by_user_id=decider_user_id,
                parent_note=parent_note,
                decided_at=now,
                updated_at=now,
            )
        )
        if upd_app.rowcount != 1:
            raise LedgerServiceError(
                status_code=409,
                code="ALREADY_DECIDED",
                message="Approval request was already decided concurrently.",
            )

        cur_avail, new_posted = await _apply_posted_settlement_delta(
            db,
            account_id=acc_id,
            workspace_id=minor_ws_id,
            delta_posted_minor=-req_amt,
            require_sufficient_posted=req_amt,
        )
        tx.status = "succeeded"
        tx.balance_after_minor = new_posted
        tx.updated_at = now
        debit_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=minor_ws_id,
            account_id=acc_id,
            transaction_id=tx.id,
            entry_type="debit",
            amount_minor=-req_amt,
            balance_after_minor=new_posted,
            currency=acc.currency,
            created_at=now,
        )
        db.add(debit_entry)

        ws_events.extend(
            await evaluate_and_record_transaction_anomaly(
                db,
                tx=tx,
                workspace_id=minor_ws_id,
                workspace_type="minor",
                is_historical_import=False,
            )
        )
        ws_events.extend(
            await queue_workspace_role_notifications(
                db,
                workspace_id=minor_ws_id,
                allowed_roles={"owner", "minor_member"},
                notif_type="payment_approved",
                title="Payment Approved",
                message=(
                    f"Your payment of ₹{paise_to_rupees(req_amt):,.2f} to {req.payee_merchant} was approved and settled."
                ),
                severity="success",
                action_url=f"/minor?payment_id={tx.id}",
                related_entity_type="approval_request",
                related_entity_id=req.id,
                dedupe_prefix=f"approval_decided:{req.id}:approved",
            )
        )
        db.add(
            AuditLog(
                workspace_id=parent_workspace_id,
                user_id=decider_user_id,
                action="APPROVAL_APPROVED",
                entity_type="approval_request",
                entity_id=req.id,
                new_values={
                    "minor_workspace_id": minor_ws_id,
                    "amount_minor": req_amt,
                    "balance_after_minor": new_posted,
                },
            )
        )
        await db.refresh(req)
        return 200, {
            "success": True,
            "decision": "approved",
            "approval_request": serialize_approval_request(req),
            "transaction": serialize_transaction(tx),
            "ledger_entry": serialize_ledger_entry(debit_entry),
            "account": {
                "id": acc_id,
                "available_balance_minor": cur_avail,
                "posted_balance_minor": new_posted,
                "currency": acc.currency,
            },
            "_ws_events": ws_events,
        }

    return await _run_atomic(
        db,
        _op,
        workspace_id=parent_workspace_id,
        operation="approval_decision",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def cancel_minor_payment(
    db: AsyncSession,
    *,
    minor_workspace_id: str,
    payment_id: str,
    actor_user_id: str,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """Cancel a minor's pending_approval payment or approval request ID and release its hold."""
    req_hash = canonical_request_hash({"payment_id": payment_id, "action": "cancel"}) if idempotency_key else None

    async def _op() -> tuple[int, dict[str, Any]]:
        now = datetime.now(timezone.utc)
        tx = (
            await db.execute(
                select(Transaction).where(
                    Transaction.workspace_id == minor_workspace_id,
                    Transaction.id == payment_id,
                )
            )
        ).scalars().first()
        req = None
        if tx:
            req = (
                await db.execute(
                    select(ApprovalRequest).where(
                        ApprovalRequest.minor_workspace_id == minor_workspace_id,
                        ApprovalRequest.transaction_id == tx.id,
                    )
                )
            ).scalars().first()
        else:
            req = (
                await db.execute(
                    select(ApprovalRequest).where(
                        ApprovalRequest.minor_workspace_id == minor_workspace_id,
                        ApprovalRequest.id == payment_id,
                    )
                )
            ).scalars().first()
            if req and req.transaction_id:
                tx = (
                    await db.execute(
                        select(Transaction).where(
                            Transaction.id == req.transaction_id,
                            Transaction.workspace_id == minor_workspace_id,
                        )
                    )
                ).scalars().first()

        if not tx or not req:
            raise LedgerServiceError(
                status_code=404,
                code="PAYMENT_NOT_FOUND",
                message="Pending payment or approval request not found in minor workspace.",
            )
        if tx.status != "pending_approval" or req.status != "pending":
            raise LedgerServiceError(
                status_code=409,
                code="CANNOT_CANCEL_PAYMENT",
                message=f"Only pending_approval payments can be cancelled (current status: '{tx.status}').",
            )

        upd = await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == req.id, ApprovalRequest.status == "pending")
            .values(status="cancelled", decided_by_user_id=actor_user_id, decided_at=now, updated_at=now)
        )
        if upd.rowcount != 1:
            raise LedgerServiceError(
                status_code=409,
                code="ALREADY_DECIDED",
                message="Payment approval was already finalized concurrently.",
            )

        acc = await _fetch_account_locked(db, account_id=tx.account_id, workspace_id=minor_workspace_id)
        new_avail, cur_posted = await _apply_available_hold_delta(
            db,
            account_id=acc.id,
            workspace_id=minor_workspace_id,
            delta_avail_minor=+int(tx.amount_minor),
        )
        tx.status = "cancelled"
        tx.updated_at = now
        rel_entry = LedgerEntry(
            id=str(uuid.uuid4()),
            workspace_id=minor_workspace_id,
            account_id=acc.id,
            transaction_id=tx.id,
            entry_type="release",
            amount_minor=+int(tx.amount_minor),
            balance_after_minor=cur_posted,
            currency=acc.currency,
            created_at=now,
        )
        db.add(rel_entry)

        ws_events = await queue_workspace_role_notifications(
            db,
            workspace_id=req.parent_workspace_id,
            allowed_roles={"owner", "parent_guardian"},
            notif_type="payment_cancelled",
            title="Minor Cancelled Payment Request",
            message=(
                f"Minor cancelled pending payment of ₹{paise_to_rupees(int(tx.amount_minor)):,.2f} "
                f"to {tx.payee_merchant}."
            ),
            severity="info",
            action_url=f"/parent?minor_ws_id={minor_workspace_id}",
            related_entity_type="approval_request",
            related_entity_id=req.id,
            dedupe_prefix=f"approval_cancelled:{req.id}",
        )
        await db.refresh(req)
        return 200, {
            "success": True,
            "status": "cancelled",
            "approval_request": serialize_approval_request(req),
            "transaction": serialize_transaction(tx),
            "ledger_entry": serialize_ledger_entry(rel_entry),
            "account": {
                "id": acc.id,
                "available_balance_minor": new_avail,
                "posted_balance_minor": cur_posted,
                "currency": acc.currency,
            },
            "_ws_events": ws_events,
        }

    return await _run_atomic(
        db,
        _op,
        workspace_id=minor_workspace_id,
        operation="minor_payment_cancel",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )


async def expire_stale_approval_requests(
    db: AsyncSession,
    *,
    parent_workspace_id: Optional[str] = None,
    minor_workspace_id: Optional[str] = None,
) -> dict[str, Any]:
    """Expire all stale pending approval requests and atomically release held balances."""
    now = datetime.now(timezone.utc)
    stmt = select(ApprovalRequest).where(
        ApprovalRequest.status == "pending",
        ApprovalRequest.expires_at.is_not(None),
        ApprovalRequest.expires_at <= now,
    )
    if parent_workspace_id:
        stmt = stmt.where(ApprovalRequest.parent_workspace_id == parent_workspace_id)
    if minor_workspace_id:
        stmt = stmt.where(ApprovalRequest.minor_workspace_id == minor_workspace_id)
    candidates = (await db.execute(stmt)).scalars().all()

    expired_ids: list[str] = []
    for cand in candidates:
        cand_id = cand.id
        minor_ws_id = cand.minor_workspace_id
        parent_ws_id = cand.parent_workspace_id
        acc_id = cand.account_id
        tx_id = cand.transaction_id
        amt = int(cand.amount_minor)
        merchant = cand.payee_merchant

        async def _expire_one() -> tuple[int, dict[str, Any]]:
            ts = datetime.now(timezone.utc)
            upd = await db.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id == cand_id, ApprovalRequest.status == "pending")
                .values(status="expired", decided_at=ts, updated_at=ts)
            )
            if upd.rowcount != 1:
                return 200, {"expired": False}

            ws_events: list[dict[str, Any]] = []
            if acc_id:
                acc = await _fetch_account_locked(db, account_id=acc_id, workspace_id=minor_ws_id)
                _, cur_posted = await _apply_available_hold_delta(
                    db,
                    account_id=acc_id,
                    workspace_id=minor_ws_id,
                    delta_avail_minor=+amt,
                )
                db.add(
                    LedgerEntry(
                        id=str(uuid.uuid4()),
                        workspace_id=minor_ws_id,
                        account_id=acc_id,
                        transaction_id=tx_id,
                        entry_type="release",
                        amount_minor=+amt,
                        balance_after_minor=cur_posted,
                        currency=acc.currency,
                        created_at=ts,
                    )
                )
            if tx_id:
                await db.execute(
                    update(Transaction)
                    .where(Transaction.id == tx_id, Transaction.workspace_id == minor_ws_id)
                    .values(status="expired", updated_at=ts)
                )
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=minor_ws_id,
                    allowed_roles={"owner", "minor_member"},
                    notif_type="payment_expired",
                    title="Payment Approval Expired",
                    message=(
                        f"Held payment of ₹{paise_to_rupees(amt):,.2f} to {merchant} expired and funds were released."
                    ),
                    severity="info",
                    action_url="/minor",
                    related_entity_type="approval_request",
                    related_entity_id=cand_id,
                    dedupe_prefix=f"approval_expired:{cand_id}",
                )
            )
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=parent_ws_id,
                    allowed_roles={"owner", "parent_guardian"},
                    notif_type="payment_expired",
                    title="Minor Approval Request Expired",
                    message=f"Pending approval for ₹{paise_to_rupees(amt):,.2f} to {merchant} expired.",
                    severity="info",
                    action_url=f"/parent?minor_ws_id={minor_ws_id}",
                    related_entity_type="approval_request",
                    related_entity_id=cand_id,
                    dedupe_prefix=f"parent_expired:{cand_id}",
                )
            )
            return 200, {"expired": True, "_ws_events": ws_events}

        _, res_body, _ = await _run_atomic(db, _expire_one)
        if res_body.get("expired"):
            expired_ids.append(cand_id)

    return {"expired_count": len(expired_ids), "expired_ids": expired_ids}


async def allocate_allowance_ledger(
    db: AsyncSession,
    *,
    parent_workspace_id: str,
    minor_workspace_id: str,
    user_id: str,
    parent_account_id: str,
    minor_account_id: Optional[str] = None,
    amount_minor: Optional[int] = None,
    allocation_type: str = "manual",
    period_key: Optional[str] = None,
    notes: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> tuple[int, dict[str, Any], bool]:
    """
    Atomically transfer allowance funds cross-workspace from parent account -> minor account.
    Guarantees idempotency and period deduplication for recurring allowance runs.
    """
    req_hash = (
        canonical_request_hash(
            {
                "minor_workspace_id": minor_workspace_id,
                "parent_account_id": parent_account_id,
                "minor_account_id": minor_account_id,
                "amount_minor": amount_minor,
                "allocation_type": allocation_type,
                "period_key": period_key,
                "notes": notes,
            }
        )
        if idempotency_key
        else None
    )

    async def _op() -> tuple[int, dict[str, Any]]:
        now = datetime.now(timezone.utc)
        link = (
            await db.execute(
                select(ParentMinorLink).where(
                    ParentMinorLink.parent_workspace_id == parent_workspace_id,
                    ParentMinorLink.minor_workspace_id == minor_workspace_id,
                    ParentMinorLink.link_status == "active",
                )
            )
        ).scalars().first()
        if not link:
            raise LedgerServiceError(
                status_code=403,
                code="LINK_NOT_ACTIVE",
                message="An active parent-minor link is required before allocating allowance.",
            )

        eff_amount = int(amount_minor if amount_minor is not None else link.allowance_amount_minor)
        if eff_amount <= 0:
            raise LedgerServiceError(
                status_code=422,
                code="INVALID_AMOUNT",
                message="Allowance amount_minor must be positive.",
            )

        eff_freq = link.allowance_frequency or "monthly"
        eff_period_key = period_key
        if allocation_type == "recurring" and not eff_period_key:
            eff_period_key = _current_allowance_period_key(now, eff_freq)

        if eff_period_key:
            existing_alloc = (
                await db.execute(
                    select(AllowanceAllocation).where(
                        AllowanceAllocation.link_id == link.id,
                        AllowanceAllocation.period_key == eff_period_key,
                    )
                )
            ).scalars().first()
            if existing_alloc:
                return 200, {
                    "success": True,
                    "already_allocated": True,
                    "allocation": serialize_allowance_allocation(existing_alloc),
                }

        p_acc = await _fetch_account_locked(db, account_id=parent_account_id, workspace_id=parent_workspace_id)
        if minor_account_id:
            m_acc = await _fetch_account_locked(db, account_id=minor_account_id, workspace_id=minor_workspace_id)
        else:
            stmt_m = select(Account).where(
                Account.workspace_id == minor_workspace_id,
                Account.is_active == True,
            ).order_by(Account.created_at.asc())
            if not _is_sqlite(db):
                stmt_m = stmt_m.with_for_update()
            m_acc = (await db.execute(stmt_m)).scalars().first()
            if not m_acc:
                raise LedgerServiceError(
                    status_code=404,
                    code="MINOR_ACCOUNT_NOT_FOUND",
                    message="No active destination account found in minor workspace.",
                )

        if p_acc.currency != m_acc.currency:
            raise LedgerServiceError(
                status_code=422,
                code="CURRENCY_MISMATCH",
                message="Parent and minor accounts must share the same currency.",
            )
        if int(p_acc.available_balance_minor) < eff_amount:
            raise LedgerServiceError(
                status_code=422,
                code="INSUFFICIENT_FUNDS",
                message="Parent account has insufficient available balance to fund this allowance.",
                details={
                    "parent_account_id": p_acc.id,
                    "available_balance_minor": int(p_acc.available_balance_minor),
                    "requested_amount_minor": eff_amount,
                },
            )

        p_acc_id, p_curr = p_acc.id, p_acc.currency
        m_acc_id, m_curr = m_acc.id, m_acc.currency

        p_avail, p_posted = await _apply_atomic_balance_delta(
            db,
            account_id=p_acc_id,
            workspace_id=parent_workspace_id,
            delta_minor=-eff_amount,
            require_sufficient_available=eff_amount,
        )
        m_avail, m_posted = await _apply_atomic_balance_delta(
            db,
            account_id=m_acc_id,
            workspace_id=minor_workspace_id,
            delta_minor=+eff_amount,
            require_sufficient_available=None,
        )

        alloc_id = str(uuid.uuid4())
        debit_tx_id = str(uuid.uuid4())
        credit_tx_id = str(uuid.uuid4())

        debit_tx = Transaction(
            id=debit_tx_id,
            workspace_id=parent_workspace_id,
            user_id=user_id,
            account_id=p_acc_id,
            amount_minor=eff_amount,
            direction="debit",
            txn_type="debit",
            currency=p_curr,
            balance_after_minor=p_posted,
            date=now,
            payee_merchant="Minor Allowance Transfer",
            description=notes or f"Allowance transfer ({eff_freq})",
            source="allowance",
            confidence=1.0,
            needs_review=False,
            category_review_status="confirmed",
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"allow_dr:{alloc_id}".encode("utf-8")).hexdigest(),
            idempotency_key=idempotency_key,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        credit_tx = Transaction(
            id=credit_tx_id,
            workspace_id=minor_workspace_id,
            user_id=user_id,
            account_id=m_acc_id,
            amount_minor=eff_amount,
            direction="credit",
            txn_type="credit",
            currency=m_curr,
            balance_after_minor=m_posted,
            date=now,
            payee_merchant="Parent Allowance Credit",
            description=notes or f"Allowance received ({eff_freq})",
            source="allowance",
            confidence=1.0,
            needs_review=False,
            category_review_status="confirmed",
            status="succeeded",
            dedupe_hash=hashlib.sha256(f"allow_cr:{alloc_id}".encode("utf-8")).hexdigest(),
            idempotency_key=idempotency_key,
            is_deleted=False,
            created_at=now,
            updated_at=now,
        )
        db.add(debit_tx)
        db.add(credit_tx)
        await db.flush()

        db.add(
            LedgerEntry(
                id=str(uuid.uuid4()),
                workspace_id=parent_workspace_id,
                account_id=p_acc_id,
                transaction_id=debit_tx_id,
                entry_type="debit",
                amount_minor=-eff_amount,
                balance_after_minor=p_posted,
                currency=p_curr,
                created_at=now,
            )
        )
        db.add(
            LedgerEntry(
                id=str(uuid.uuid4()),
                workspace_id=minor_workspace_id,
                account_id=m_acc_id,
                transaction_id=credit_tx_id,
                entry_type="credit",
                amount_minor=+eff_amount,
                balance_after_minor=m_posted,
                currency=m_curr,
                created_at=now,
            )
        )

        alloc = AllowanceAllocation(
            id=alloc_id,
            link_id=link.id,
            parent_workspace_id=parent_workspace_id,
            minor_workspace_id=minor_workspace_id,
            parent_account_id=p_acc_id,
            minor_account_id=m_acc_id,
            debit_tx_id=debit_tx_id,
            credit_tx_id=credit_tx_id,
            amount_minor=eff_amount,
            frequency=eff_freq,
            allocation_type=allocation_type,
            period_key=eff_period_key,
            idempotency_key=idempotency_key,
            notes=notes,
            created_by_user_id=user_id,
            created_at=now,
        )
        db.add(alloc)
        link.last_allowance_paid_at = now
        if allocation_type == "recurring":
            link.next_allowance_due_at = _compute_next_allowance_due(now, eff_freq)
        link.updated_at = now

        ws_events: list[dict[str, Any]] = []
        ws_events.extend(
            await queue_workspace_role_notifications(
                db,
                workspace_id=minor_workspace_id,
                allowed_roles={"owner", "minor_member"},
                notif_type="allowance_credited",
                title="Allowance Credited",
                message=f"You received an allowance of ₹{paise_to_rupees(eff_amount):,.2f}.",
                severity="success",
                action_url="/minor",
                related_entity_type="allowance_allocation",
                related_entity_id=alloc_id,
                dedupe_prefix=f"allowance_cr:{alloc_id}",
            )
        )
        if _pref_enabled(link, "on_allowance_paid"):
            ws_events.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=parent_workspace_id,
                    allowed_roles={"owner", "parent_guardian"},
                    notif_type="allowance_disbursed",
                    title="Allowance Transferred",
                    message=f"Transferred ₹{paise_to_rupees(eff_amount):,.2f} allowance to linked minor account.",
                    severity="info",
                    action_url=f"/parent?minor_ws_id={minor_workspace_id}",
                    related_entity_type="allowance_allocation",
                    related_entity_id=alloc_id,
                    dedupe_prefix=f"allowance_dr:{alloc_id}",
                )
            )

        db.add(
            AuditLog(
                workspace_id=parent_workspace_id,
                user_id=user_id,
                action="ALLOWANCE_ALLOCATED",
                entity_type="allowance_allocation",
                entity_id=alloc_id,
                new_values={
                    "minor_workspace_id": minor_workspace_id,
                    "amount_minor": eff_amount,
                    "allocation_type": allocation_type,
                    "period_key": eff_period_key,
                },
            )
        )
        return 201, {
            "success": True,
            "already_allocated": False,
            "allocation": serialize_allowance_allocation(alloc),
            "parent_account": {
                "id": p_acc_id,
                "available_balance_minor": p_avail,
                "posted_balance_minor": p_posted,
                "currency": p_curr,
            },
            "minor_account": {
                "id": m_acc_id,
                "available_balance_minor": m_avail,
                "posted_balance_minor": m_posted,
                "currency": m_curr,
            },
            "_ws_events": ws_events,
        }

    return await _run_atomic(
        db,
        _op,
        workspace_id=parent_workspace_id,
        operation="allowance_allocation",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )

