from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.entities import AuditLog, Category, MerchantRule, Transaction, Workspace
from app.services.categorization.classifier import categorizer, normalize_merchant_text
from app.services.parsers.base import normalize_merchant_name


@dataclass
class WorkspaceCategorizationContext:
    workspace_id: str
    cat_by_id: dict[str, Category]
    cat_by_name: dict[str, Category]
    user_rules: list[dict[str, Any]]
    workspace_preferences: dict[str, dict[str, Any]]
    workspace_corrections: list[tuple[str, str]]


async def load_workspace_categorization_context(
    db: AsyncSession,
    workspace_id: str,
) -> WorkspaceCategorizationContext:
    cat_rows = (
        await db.execute(
            select(Category).where((Category.workspace_id == None) | (Category.workspace_id == workspace_id))
        )
    ).scalars().all()
    cat_by_id = {c.id: c for c in cat_rows}
    cat_by_name = {c.name.strip().lower(): c for c in cat_rows}

    rule_rows = (
        await db.execute(
            select(MerchantRule)
            .where(MerchantRule.workspace_id == workspace_id)
            .order_by(MerchantRule.priority.asc(), MerchantRule.created_at.desc())
        )
    ).scalars().all()
    formatted_rules = [
        {
            "match_pattern": r.match_pattern,
            "match_type": r.match_type,
            "category_id": r.category_id,
            "category_name": cat_by_id[r.category_id].name,
            "priority": r.priority,
        }
        for r in rule_rows
        if r.category_id in cat_by_id
    ]

    # Workspace-specific learned preferences derived from prior manual user corrections
    manual_rows = (
        await db.execute(
            select(
                Transaction.payee_merchant,
                Transaction.vpa,
                Transaction.description,
                Transaction.category_id,
            ).where(
                Transaction.workspace_id == workspace_id,
                Transaction.is_deleted == False,
                Transaction.status != "reversed",
                Transaction.source == "user",
                Transaction.category_id.isnot(None),
            )
        )
    ).all()

    key_cat_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    correction_pairs: list[tuple[str, str]] = []
    for payee, vpa, desc, cat_id in manual_rows:
        cat_obj = cat_by_id.get(cat_id)
        if not cat_obj:
            continue
        norm_payee = normalize_merchant_name(payee or "").lower()
        if norm_payee and norm_payee != "unknown":
            key_cat_counts[norm_payee][cat_obj.name] += 1
        if vpa and vpa.strip():
            key_cat_counts[vpa.strip().lower()][cat_obj.name] += 1
        feature = normalize_merchant_text(payee or "", vpa, desc or "")
        if feature:
            correction_pairs.append((feature, cat_obj.name))

    workspace_preferences: dict[str, dict[str, Any]] = {}
    for merchant_key, counts in key_cat_counts.items():
        # Only promote unanimous workspace preferences so conflicting manual edits stay flagged for review
        if len(counts) == 1:
            cat_name, cnt = next(iter(counts.items()))
            workspace_preferences[merchant_key] = {"category_name": cat_name, "count": cnt}

    return WorkspaceCategorizationContext(
        workspace_id=workspace_id,
        cat_by_id=cat_by_id,
        cat_by_name=cat_by_name,
        user_rules=formatted_rules,
        workspace_preferences=workspace_preferences,
        workspace_corrections=correction_pairs,
    )


def classify_with_context(
    ctx: WorkspaceCategorizationContext,
    *,
    payee_merchant: str,
    vpa: Optional[str] = None,
    description: str = "",
    direction: Optional[str] = None,
    explicit_category_id: Optional[str] = None,
) -> dict[str, Any]:
    explicit_name: Optional[str] = None
    if explicit_category_id and explicit_category_id in ctx.cat_by_id:
        explicit_name = ctx.cat_by_id[explicit_category_id].name

    raw = categorizer.categorize(
        payee=payee_merchant,
        vpa=vpa,
        description=description or "",
        user_rules=ctx.user_rules,
        direction=direction,
        explicit_category_name=explicit_name,
        workspace_preferences=ctx.workspace_preferences,
        workspace_corrections=ctx.workspace_corrections or None,
    )

    resolved_cat_id: Optional[str] = None
    resolved_cat_name: Optional[str] = None
    suggested_cat_id: Optional[str] = None
    suggested_cat_name: Optional[str] = raw.get("suggested_category")

    if explicit_category_id and explicit_category_id in ctx.cat_by_id:
        cat_obj = ctx.cat_by_id[explicit_category_id]
        resolved_cat_id = cat_obj.id
        resolved_cat_name = cat_obj.name
        review_status = "manual"
        needs_review = False
    elif raw["apply_category"]:
        cat_obj = ctx.cat_by_name.get((raw["category"] or "").strip().lower())
        if cat_obj:
            resolved_cat_id = cat_obj.id
            resolved_cat_name = cat_obj.name
            review_status = "auto"
            needs_review = False
        else:
            review_status = "needs_review"
            needs_review = True
    else:
        review_status = raw["review_status"]
        needs_review = True
        sugg_key = (suggested_cat_name or "").strip().lower()
        if sugg_key and sugg_key in ctx.cat_by_name:
            s_obj = ctx.cat_by_name[sugg_key]
            suggested_cat_id = s_obj.id
            suggested_cat_name = s_obj.name
        else:
            suggested_cat_id = None
            suggested_cat_name = None

    enriched_alts = []
    for alt in raw.get("alternatives", []):
        alt_name = str(alt.get("category", ""))
        alt_obj = ctx.cat_by_name.get(alt_name.strip().lower())
        enriched_alts.append(
            {
                "category_id": alt_obj.id if alt_obj else None,
                "category": alt_obj.name if alt_obj else alt_name,
                "confidence": float(alt.get("confidence", 0.0)),
            }
        )

    return {
        "category_id": resolved_cat_id,
        "category_name": resolved_cat_name or ("Uncategorized" if not resolved_cat_id else None),
        "suggested_category_id": suggested_cat_id,
        "suggested_category_name": suggested_cat_name,
        "confidence": float(raw["confidence"]),
        "source": raw["source"] if not explicit_category_id else "user",
        "priority_tier": raw["priority_tier"],
        "priority_rank": raw["priority_rank"],
        "review_status": review_status,
        "needs_review": needs_review,
        "normalized_merchant": raw["normalized_merchant"],
        "matched_pattern": raw["matched_pattern"],
        "alternatives": enriched_alts,
        "explanation": raw["explanation"],
        "thresholds": raw["thresholds"],
    }


async def categorize_uncategorized_batch(
    db: AsyncSession,
    *,
    workspace: Workspace,
    user_id: str,
    transaction_ids: Optional[list[str]] = None,
    raw_ingest_id: Optional[str] = None,
    include_suggested: bool = True,
) -> dict[str, Any]:
    """
    Safely categorize existing uncategorized non-manual transactions in the active workspace.
    Never modifies transaction amounts, account balances, ledger entries, or duplicate flags.
    """
    ctx = await load_workspace_categorization_context(db, workspace.id)
    stmt = select(Transaction).where(
        Transaction.workspace_id == workspace.id,
        Transaction.is_deleted == False,
        Transaction.status != "reversed",
        Transaction.source.notin_(["user", "reversal", "transfer"]),
        Transaction.category_review_status != "manual",
    )
    if include_suggested:
        stmt = stmt.where(Transaction.category_id.is_(None))
    else:
        stmt = stmt.where(
            Transaction.category_id.is_(None),
            Transaction.category_review_status != "suggested",
        )
    if transaction_ids:
        stmt = stmt.where(Transaction.id.in_(transaction_ids))
    if raw_ingest_id:
        stmt = stmt.where(Transaction.raw_ingest_id == raw_ingest_id)

    txs = (await db.execute(stmt.order_by(Transaction.date.desc()))).scalars().all()
    now = datetime.now(timezone.utc)

    auto_count = 0
    suggested_count = 0
    needs_review_count = 0
    updated_items: list[dict[str, Any]] = []

    for tx in txs:
        res = classify_with_context(
            ctx,
            payee_merchant=tx.payee_merchant,
            vpa=tx.vpa,
            description=tx.description or "",
            direction=tx.direction,
        )
        tx.category_id = res["category_id"]
        tx.suggested_category_id = res["suggested_category_id"]
        tx.source = res["source"]
        tx.confidence = res["confidence"]
        tx.needs_review = res["needs_review"]
        tx.category_review_status = res["review_status"]
        tx.category_alternatives = res["alternatives"]
        tx.explanation_text = res["explanation"]
        tx.updated_at = now

        if res["review_status"] == "auto":
            auto_count += 1
        elif res["review_status"] == "suggested":
            suggested_count += 1
        else:
            needs_review_count += 1

        updated_items.append(
            {
                "transaction_id": tx.id,
                "payee_merchant": tx.payee_merchant,
                "category_id": tx.category_id,
                "category_name": res["category_name"],
                "suggested_category_id": tx.suggested_category_id,
                "suggested_category_name": res["suggested_category_name"],
                "confidence": tx.confidence,
                "source": tx.source,
                "review_status": tx.category_review_status,
                "needs_review": tx.needs_review,
                "alternatives": res["alternatives"],
                "explanation": res["explanation"],
            }
        )

    db.add(
        AuditLog(
            workspace_id=workspace.id,
            user_id=user_id,
            action="BATCH_CATEGORIZE_TRANSACTIONS",
            entity_type="workspace",
            entity_id=workspace.id,
            new_values={
                "processed_count": len(txs),
                "auto_categorized_count": auto_count,
                "suggested_count": suggested_count,
                "needs_review_count": needs_review_count,
            },
        )
    )
    await db.commit()

    return {
        "success": True,
        "workspace_id": workspace.id,
        "processed_count": len(txs),
        "auto_categorized_count": auto_count,
        "suggested_count": suggested_count,
        "needs_review_count": needs_review_count,
        "items": updated_items[:50],
    }
