from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees, rupees_to_paise
from app.models.entities import Account, RawIngest, Transaction, Workspace
from app.services.anomaly.detector import anomaly_detector
from app.services.categorization.service import (
    classify_with_context,
    load_workspace_categorization_context,
)
from app.services.ledger_service import LedgerServiceError
from app.services.parsers.bank_parsers import (
    StatementValidationError,
    parse_bank_statement,
    validate_statement_upload,
)
from app.services.parsers.base import (
    generate_transaction_fingerprint,
    normalize_merchant_name,
    normalize_upi_ref,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _norm_desc(text: Optional[str]) -> str:
    return " ".join((text or "").strip().lower().split())


async def resolve_import_account(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    account_id: Optional[str],
) -> Account:
    if account_id:
        acc = (
            await db.execute(
                select(Account).where(Account.id == account_id, Account.workspace_id == workspace.id)
            )
        ).scalars().first()
        if not acc:
            raise LedgerServiceError(
                status_code=403,
                code="ACCOUNT_ACCESS_DENIED",
                message="Account does not belong to active workspace.",
            )
        if not acc.is_active:
            raise LedgerServiceError(
                status_code=409,
                code="ACCOUNT_ARCHIVED",
                message="Cannot import transactions into an archived account.",
            )
        return acc

    acc = (
        await db.execute(
            select(Account)
            .where(Account.workspace_id == workspace.id, Account.is_active == True)
            .order_by(Account.created_at.asc())
        )
    ).scalars().first()
    if acc:
        return acc

    acc = Account(
        workspace_id=workspace.id,
        user_id=user_id,
        account_name="Primary Workspace Account",
        account_number_mask="XX-PRIMARY",
        bank_name="Default Account",
        account_type="savings",
        available_balance_minor=0,
        posted_balance_minor=0,
        currency=workspace.currency,
        is_simulated=True,
        is_active=True,
    )
    db.add(acc)
    await db.flush()
    return acc


async def create_import_preview(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    file_name: Optional[str],
    file_bytes: bytes,
    account_id: Optional[str] = None,
    bank_override: Optional[str] = None,
) -> dict[str, Any]:
    """
    Validate, parse, normalize, and deduplicate a CSV/Excel bank statement,
    persisting a preview RawIngest batch prior to user confirmation.
    """
    try:
        ext, parser_type = validate_statement_upload(file_name, file_bytes)
    except StatementValidationError as exc:
        raise LedgerServiceError(
            status_code=exc.status_code,
            code="INVALID_STATEMENT_FILE",
            message=str(exc),
        ) from exc

    clean_name = (file_name or "statement.csv").strip()[:255]
    file_sha256 = hashlib.sha256(file_bytes).hexdigest()

    existing_file = (
        await db.execute(
            select(RawIngest).where(
                RawIngest.workspace_id == workspace.id,
                RawIngest.file_sha256 == file_sha256,
                RawIngest.status.in_(["processed", "confirmed"]),
            )
        )
    ).scalars().first()
    if existing_file:
        raise LedgerServiceError(
            status_code=409,
            code="DUPLICATE_FILE",
            message=f"This exact statement file was already imported (ingest_id: {existing_file.id}).",
            details={"existing_ingest_id": existing_file.id, "file_sha256": file_sha256},
        )

    target_acc = await resolve_import_account(
        db,
        workspace=workspace,
        user_id=user_id,
        account_id=account_id,
    )

    try:
        detected_bank, parsed_rows = parse_bank_statement(
            file_bytes=file_bytes,
            file_type=parser_type,
            user_id=user_id,
            account_id=target_acc.id,
            bank_override=bank_override,
        )
    except StatementValidationError as exc:
        raise LedgerServiceError(status_code=exc.status_code, code="INVALID_STATEMENT_FILE", message=str(exc)) from exc
    except Exception as exc:
        raise LedgerServiceError(
            status_code=422,
            code="STATEMENT_PARSE_ERROR",
            message=f"Failed to parse statement: {str(exc)}",
        ) from exc

    if not parsed_rows:
        raise LedgerServiceError(
            status_code=422,
            code="EMPTY_STATEMENT_ROWS",
            message="No valid non-zero transaction rows found in file.",
        )

    active_txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == workspace.id,
                Transaction.account_id == target_acc.id,
                Transaction.is_deleted == False,
                Transaction.status != "reversed",
            )
        )
    ).scalars().all()

    active_refs: dict[str, str] = {}
    active_hashes: dict[str, str] = {}
    active_fingerprints: dict[tuple[Any, ...], str] = {}
    recent_pool: list[dict[str, Any]] = []

    for tx in active_txs:
        norm_ref = normalize_upi_ref(tx.upi_ref)
        if norm_ref:
            active_refs[norm_ref] = tx.id
        active_hashes[tx.dedupe_hash] = tx.id
        tx_utc = _as_utc(tx.date)
        exact_fp = (
            tx_utc.date().isoformat(),
            tx.direction,
            int(tx.amount_minor),
            _norm_desc(tx.description),
            tx.balance_after_minor,
        )
        active_fingerprints[exact_fp] = tx.id
        recent_pool.append(
            {
                "id": tx.id,
                "date": tx_utc,
                "direction": tx.direction,
                "amount": paise_to_rupees(tx.amount_minor),
                "amount_minor": int(tx.amount_minor),
                "payee_merchant": tx.payee_merchant,
            }
        )

    cat_ctx = await load_workspace_categorization_context(db, workspace.id)

    preview_rows: list[dict[str, Any]] = []
    exact_count = 0
    ambiguous_count = 0
    new_count = 0

    for idx, row in enumerate(parsed_rows):
        row_dt = _as_utc(row.date)
        amount_minor = int(row.amount_minor if row.amount_minor is not None else abs(rupees_to_paise(row.amount)))
        if amount_minor <= 0:
            continue
        direction = "credit" if row.txn_type == "credit" else "debit"
        payee = normalize_merchant_name(row.payee_merchant)
        upi_ref = normalize_upi_ref(row.upi_ref)
        bal_minor = (
            int(row.balance_after_minor)
            if row.balance_after_minor is not None
            else (rupees_to_paise(row.balance_after) if row.balance_after is not None else None)
        )
        fp = generate_transaction_fingerprint(
            account_id=target_acc.id,
            tx_date=row_dt,
            direction=direction,
            amount_minor=amount_minor,
            payee_merchant=payee,
            description=row.description,
        )
        exact_fp = (
            row_dt.date().isoformat(),
            direction,
            amount_minor,
            _norm_desc(row.description),
            bal_minor,
        )

        dup_status = "new"
        dup_reason: Optional[str] = None
        matched_tx_id: Optional[str] = None

        if upi_ref and upi_ref in active_refs:
            dup_status = "exact_duplicate"
            matched_tx_id = active_refs[upi_ref]
            dup_reason = f"Exact bank reference match ({upi_ref})"
        elif upi_ref and row.dedupe_hash in active_hashes:
            dup_status = "exact_duplicate"
            matched_tx_id = active_hashes[row.dedupe_hash]
            dup_reason = "Exact bank reference dedupe hash match"
        elif exact_fp in active_fingerprints:
            dup_status = "exact_duplicate"
            matched_tx_id = active_fingerprints[exact_fp]
            dup_reason = "Exact date, amount, narration, and closing balance match"
        else:
            same_dir_pool = [t for t in recent_pool if t.get("direction") == direction]
            fuzzy = anomaly_detector.detect_fuzzy_duplicate(
                candidate_amount=paise_to_rupees(amount_minor),
                candidate_payee=payee,
                candidate_date=row_dt,
                recent_transactions=same_dir_pool,
                window_hours=24,
            )
            if fuzzy:
                dup_status = "ambiguous_duplicate"
                matched_tx_id = fuzzy.get("matched_tx_id")
                dup_reason = fuzzy.get("reason")
            elif row.dedupe_hash in active_hashes:
                dup_status = "ambiguous_duplicate"
                matched_tx_id = active_hashes[row.dedupe_hash]
                dup_reason = (
                    f"Suspected duplicate: identical {paise_to_rupees(amount_minor):.2f} INR "
                    f"{direction} to {payee} on {row_dt.date().isoformat()} without distinct bank reference"
                )

        if dup_status == "exact_duplicate":
            exact_count += 1
        elif dup_status == "ambiguous_duplicate":
            ambiguous_count += 1
        else:
            new_count += 1

        # Track intra-file rows for subsequent rows in the same upload
        row_marker = matched_tx_id or f"preview_row:{idx}"
        if upi_ref and upi_ref not in active_refs:
            active_refs[upi_ref] = row_marker
        if row.dedupe_hash not in active_hashes:
            active_hashes[row.dedupe_hash] = row_marker
        if exact_fp not in active_fingerprints:
            active_fingerprints[exact_fp] = row_marker
        recent_pool.append(
            {
                "id": row_marker,
                "date": row_dt,
                "direction": direction,
                "amount": paise_to_rupees(amount_minor),
                "amount_minor": amount_minor,
                "payee_merchant": payee,
            }
        )

        cat_res = classify_with_context(
            cat_ctx,
            payee_merchant=payee,
            vpa=row.vpa,
            description=row.description or "",
            direction=direction,
        )

        preview_rows.append(
            {
                "row_index": idx,
                "date": row_dt.isoformat(),
                "payee_merchant": payee,
                "vpa": row.vpa,
                "upi_ref": upi_ref,
                "description": row.description,
                "direction": direction,
                "amount_minor": amount_minor,
                "amount": paise_to_rupees(amount_minor),
                "balance_after_minor": bal_minor,
                "dedupe_hash": row.dedupe_hash,
                "fingerprint": fp,
                "category_id": cat_res["category_id"],
                "suggested_category": cat_res["category_name"] if cat_res["category_id"] else cat_res["suggested_category_name"],
                "suggested_category_id": cat_res["suggested_category_id"],
                "confidence": cat_res["confidence"],
                "classification_source": cat_res["source"],
                "priority_tier": cat_res["priority_tier"],
                "category_review_status": cat_res["review_status"],
                "needs_category_review": cat_res["needs_review"],
                "alternatives": cat_res["alternatives"],
                "explanation": cat_res["explanation"],
                "duplicate_status": dup_status,
                "duplicate_reason": dup_reason,
                "matched_transaction_id": matched_tx_id,
                "default_action": (
                    "skip"
                    if dup_status == "exact_duplicate"
                    else ("include_flagged" if dup_status == "ambiguous_duplicate" else "include")
                ),
            }
        )

    # Historical double-count protection: accounts with an existing non-zero balance
    # default to historical backfill mode unless explicitly confirmed with apply_to_balance=True.
    recommended_apply_to_balance = target_acc.posted_balance_minor == 0

    raw_ingest = RawIngest(
        workspace_id=workspace.id,
        user_id=user_id,
        account_id=target_acc.id,
        file_name=clean_name,
        file_type=ext,
        file_sha256=file_sha256,
        bank_detected=detected_bank,
        raw_content=file_bytes.decode("utf-8", errors="ignore")[:200000] if parser_type == "csv" else f"<{ext} binary>",
        apply_to_balance=recommended_apply_to_balance,
        total_rows=len(preview_rows),
        row_count=0,
        duplicate_count=exact_count,
        ambiguous_count=ambiguous_count,
        preview_rows=preview_rows,
        status="preview",
    )
    db.add(raw_ingest)
    await db.commit()
    await db.refresh(raw_ingest)

    dates_iso = sorted(r["date"][:10] for r in preview_rows if r.get("date"))
    statement_period = (
        {"start_date": dates_iso[0], "end_date": dates_iso[-1]}
        if dates_iso
        else None
    )

    return {
        "dry_run": True,
        "ingest_id": raw_ingest.id,
        "status": raw_ingest.status,
        "workspace_id": workspace.id,
        "account_id": target_acc.id,
        "account_posted_balance_minor": int(target_acc.posted_balance_minor),
        "recommended_apply_to_balance": recommended_apply_to_balance,
        "file_name": clean_name,
        "file_type": ext,
        "file_sha256": file_sha256,
        "detected_bank": detected_bank,
        "statement_period": statement_period,
        "total_rows": len(preview_rows),
        "new_rows_count": new_count,
        "exact_duplicate_count": exact_count,
        "ambiguous_duplicate_count": ambiguous_count,
        "duplicate_rows_count": exact_count + ambiguous_count,
        "rows": preview_rows,
        "sample_new_rows": [r for r in preview_rows if r["duplicate_status"] == "new"][:5],
        "sample_duplicates": [r for r in preview_rows if r["duplicate_status"] != "new"][:5],
    }
