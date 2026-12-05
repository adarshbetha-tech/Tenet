from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.money import paise_to_rupees
from app.models.entities import (
    Category,
    MerchantRule,
    Receipt,
    ReceiptItem,
    Transaction,
    TransactionCategoryAllocation,
)
from app.services.receipts.extractor import extract_receipt_data
from app.services.receipts.matcher import find_receipt_match_candidates
from app.services.receipts.validator import validate_receipt_bytes

_KEYWORD_SLUG_HINTS = [
    ("groceries", ("milk", "bread", "rice", "atta", "vegetable", "fruit", "grocery", "butter", "paneer", "egg")),
    ("food", ("coffee", "tea", "burger", "pizza", "biryani", "meal", "snack", "cafe", "restaurant", "swiggy", "zomato")),
    ("health", ("pharmacy", "tablet", "medicine", "syrup", "clinic", "hospital", "medplus", "apollo")),
    ("shopping", ("shirt", "shoes", "charger", "cable", "notebook", "pen", "amazon", "flipkart", "detergent")),
    ("transport", ("uber", "ola", "petrol", "fuel", "metro", "bus", "auto", "parking")),
    ("utilities", ("electricity", "water", "broadband", "recharge", "wifi", "gas")),
]


def _serialize_receipt(r: Receipt, items: Optional[list[ReceiptItem]] = None) -> dict[str, Any]:
    item_rows = items if items is not None else list(r.items or [])
    return {
        "id": r.id,
        "workspace_id": r.workspace_id,
        "transaction_id": r.transaction_id,
        "file_name": r.file_name,
        "mime_type": r.mime_type,
        "file_size_bytes": r.file_size_bytes,
        "file_sha256": r.file_sha256,
        "width_px": r.width_px,
        "height_px": r.height_px,
        "page_count": r.page_count,
        "merchant_name": r.merchant_name,
        "receipt_number": r.receipt_number,
        "receipt_date": r.receipt_date.isoformat() if r.receipt_date else None,
        "subtotal_minor": int(r.subtotal_minor or 0),
        "tax_minor": int(r.tax_minor or 0),
        "discount_minor": int(r.discount_minor or 0),
        "total_minor": int(r.total_minor or 0),
        "total": paise_to_rupees(int(r.total_minor or 0)),
        "currency": r.currency,
        "extraction_provider": r.extraction_provider,
        "extraction_confidence": r.extraction_confidence,
        "ai_consent_granted": r.ai_consent_granted,
        "status": r.status,
        "items": [
            {
                "id": it.id,
                "line_index": it.line_index,
                "item_name": it.item_name,
                "quantity": it.quantity,
                "unit_price_minor": int(it.unit_price_minor or 0),
                "total_minor": int(it.total_minor or 0),
                "total": paise_to_rupees(int(it.total_minor or 0)),
                "suggested_category_id": it.suggested_category_id,
                "confirmed_category_id": it.confirmed_category_id,
                "confidence": it.confidence,
                "needs_review": it.needs_review,
            }
            for it in sorted(item_rows, key=lambda x: x.line_index)
        ],
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


async def _categorize_line_item(
    db: AsyncSession,
    *,
    workspace_id: str,
    item_name: str,
    cat_by_slug: dict[str, Category],
    merchant_rules: list[MerchantRule],
) -> tuple[Optional[str], float, bool]:
    norm = item_name.strip().lower()
    for rule in merchant_rules:
        if rule.match_pattern and rule.match_pattern.lower() in norm:
            return rule.category_id, 0.94, False

    for slug, words in _KEYWORD_SLUG_HINTS:
        if any(w in norm for w in words) and slug in cat_by_slug:
            return cat_by_slug[slug].id, 0.82, False

    fallback_cat = cat_by_slug.get("other") or cat_by_slug.get("shopping")
    return (fallback_cat.id if fallback_cat else None), 0.45, True


async def upload_and_analyze_receipt(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    file_name: str,
    content: bytes,
    declared_mime: Optional[str] = None,
    ai_consent_granted: bool = False,
    raw_text_hint: Optional[str] = None,
    transaction_id: Optional[str] = None,
) -> dict[str, Any]:
    validated = validate_receipt_bytes(content, declared_mime=declared_mime)

    receipt = Receipt(
        workspace_id=workspace_id,
        user_id=user_id,
        transaction_id=transaction_id,
        file_name=file_name[:250],
        mime_type=validated.mime_type,
        file_size_bytes=validated.file_size_bytes,
        file_sha256=validated.file_sha256,
        width_px=validated.width_px,
        height_px=validated.height_px,
        page_count=validated.page_count,
        ai_consent_granted=ai_consent_granted,
        status="uploaded",
    )
    db.add(receipt)
    await db.flush()

    extracted = await extract_receipt_data(
        data=content,
        mime_type=validated.mime_type,
        file_name=file_name,
        ai_consent_granted=ai_consent_granted,
        raw_text_hint=raw_text_hint,
    )

    receipt.merchant_name = extracted.get("merchant_name")
    receipt.receipt_number = extracted.get("receipt_number")
    if extracted.get("receipt_date"):
        try:
            receipt.receipt_date = datetime.fromisoformat(str(extracted["receipt_date"]).replace("Z", "+00:00"))
        except Exception:
            receipt.receipt_date = datetime.now(timezone.utc)
    receipt.subtotal_minor = int(extracted.get("subtotal_minor") or 0)
    receipt.tax_minor = int(extracted.get("tax_minor") or 0)
    receipt.discount_minor = int(extracted.get("discount_minor") or 0)
    receipt.total_minor = int(extracted.get("total_minor") or 0)
    receipt.extraction_provider = extracted.get("extraction_provider")
    receipt.extraction_confidence = extracted.get("extraction_confidence")
    receipt.raw_extracted_summary = {"item_count": len(extracted.get("items") or [])}
    receipt.status = "analyzed"

    cats = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == workspace_id))
        )
    ).scalars().all()
    cat_by_slug = {c.slug: c for c in cats if not c.is_income}
    rules = (
        await db.execute(select(MerchantRule).where(MerchantRule.workspace_id == workspace_id))
    ).scalars().all()

    item_rows: list[ReceiptItem] = []
    for idx, it in enumerate(extracted.get("items") or []):
        cat_id, conf, needs_rev = await _categorize_line_item(
            db,
            workspace_id=workspace_id,
            item_name=it["item_name"],
            cat_by_slug=cat_by_slug,
            merchant_rules=list(rules),
        )
        row = ReceiptItem(
            receipt_id=receipt.id,
            workspace_id=workspace_id,
            line_index=idx,
            item_name=it["item_name"],
            quantity=float(it.get("quantity") or 1.0),
            unit_price_minor=int(it.get("unit_price_minor") or 0),
            total_minor=int(it.get("total_minor") or 0),
            suggested_category_id=cat_id,
            confidence=min(conf, float(it.get("confidence") or 1.0)),
            needs_review=needs_rev,
        )
        db.add(row)
        item_rows.append(row)

    await db.commit()
    await db.refresh(receipt)
    for row in item_rows:
        await db.refresh(row)
    return _serialize_receipt(receipt, item_rows)


async def list_workspace_receipts(db: AsyncSession, workspace_id: str, limit: int = 25) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Receipt)
            .options(selectinload(Receipt.items))
            .where(Receipt.workspace_id == workspace_id, Receipt.status != "deleted")
            .order_by(Receipt.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [_serialize_receipt(r) for r in rows]


async def get_workspace_receipt(db: AsyncSession, workspace_id: str, receipt_id: str) -> Optional[dict[str, Any]]:
    row = (
        await db.execute(
            select(Receipt)
            .options(selectinload(Receipt.items))
            .where(Receipt.id == receipt_id, Receipt.workspace_id == workspace_id, Receipt.status != "deleted")
        )
    ).scalar_one_or_none()
    return _serialize_receipt(row) if row else None


async def confirm_receipt_and_split(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    receipt_id: str,
    transaction_id: Optional[str],
    item_categories: dict[str, str],
    allocations: list[dict[str, Any]],
    save_learned_rules: bool = True,
) -> dict[str, Any]:
    receipt = (
        await db.execute(
            select(Receipt)
            .options(selectinload(Receipt.items))
            .where(Receipt.id == receipt_id, Receipt.workspace_id == workspace_id, Receipt.status != "deleted")
        )
    ).scalar_one_or_none()
    if not receipt:
        raise ValueError("Receipt not found.")

    for it in receipt.items:
        if it.id in item_categories:
            it.confirmed_category_id = item_categories[it.id]
            it.needs_review = False
            if save_learned_rules:
                pattern = it.item_name.strip().lower()[:100]
                existing_rule = (
                    await db.execute(
                        select(MerchantRule).where(
                            MerchantRule.workspace_id == workspace_id,
                            MerchantRule.match_pattern == pattern,
                        )
                    )
                ).scalar_one_or_none()
                if existing_rule:
                    existing_rule.category_id = item_categories[it.id]
                else:
                    db.add(
                        MerchantRule(
                            workspace_id=workspace_id,
                            user_id=user_id,
                            match_pattern=pattern,
                            match_type="contains",
                            category_id=item_categories[it.id],
                        )
                    )

    created_allocations: list[dict[str, Any]] = []
    if transaction_id:
        tx = (
            await db.execute(
                select(Transaction).where(
                    Transaction.id == transaction_id,
                    Transaction.workspace_id == workspace_id,
                    Transaction.is_deleted == False,
                )
            )
        ).scalar_one_or_none()
        if not tx:
            raise ValueError("Target transaction not found in this workspace.")

        receipt.transaction_id = tx.id
        if allocations:
            alloc_sum = sum(int(a["amount_minor"]) for a in allocations)
            if alloc_sum != int(tx.amount_minor):
                raise ValueError(
                    f"Split allocations sum ({alloc_sum} paise) must equal transaction amount ({int(tx.amount_minor)} paise)."
                )
            await db.execute(
                delete(TransactionCategoryAllocation).where(
                    TransactionCategoryAllocation.workspace_id == workspace_id,
                    TransactionCategoryAllocation.transaction_id == tx.id,
                )
            )
            for a in allocations:
                row = TransactionCategoryAllocation(
                    workspace_id=workspace_id,
                    transaction_id=tx.id,
                    receipt_id=receipt.id,
                    category_id=a["category_id"],
                    amount_minor=int(a["amount_minor"]),
                    note=a.get("note"),
                    created_by_user_id=user_id,
                )
                db.add(row)
                created_allocations.append(
                    {
                        "category_id": row.category_id,
                        "amount_minor": row.amount_minor,
                        "note": row.note,
                    }
                )

    receipt.status = "confirmed"
    receipt.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(receipt)
    res = _serialize_receipt(receipt)
    res["allocations"] = created_allocations
    return res


async def delete_workspace_receipt(db: AsyncSession, *, workspace_id: str, receipt_id: str) -> bool:
    row = (
        await db.execute(
            select(Receipt).where(Receipt.id == receipt_id, Receipt.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if not row:
        return False
    await db.execute(
        delete(TransactionCategoryAllocation).where(
            TransactionCategoryAllocation.workspace_id == workspace_id,
            TransactionCategoryAllocation.receipt_id == row.id,
        )
    )
    await db.delete(row)
    await db.commit()
    return True
