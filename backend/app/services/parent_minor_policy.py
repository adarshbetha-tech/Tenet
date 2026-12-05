from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import DEFAULT_APPROVAL_THRESHOLD_MINOR, paise_to_rupees
from app.models.entities import Category, ParentMinorLink, Transaction


@dataclass
class PolicyDecision:
    allowed: bool
    requires_approval: bool
    effective_threshold_minor: int
    trigger_reason: Optional[str] = None
    violation_code: Optional[str] = None
    violation_message: Optional[str] = None
    controlling_link: Optional[ParentMinorLink] = None
    active_links_count: int = 0
    limits_snapshot: dict[str, Any] = None  # type: ignore[assignment]


def window_bounds(ref_now: datetime) -> tuple[datetime, datetime, datetime]:
    """Return (day_start, rolling_7d_start, month_start) in UTC."""
    day_start = ref_now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=6)
    month_start = datetime(ref_now.year, ref_now.month, 1, tzinfo=timezone.utc)
    return day_start, week_start, month_start


async def compute_period_spend_minor(
    db: AsyncSession,
    *,
    minor_workspace_id: str,
    since: datetime,
    exclude_tx_id: Optional[str] = None,
    category_id: Optional[str] = None,
) -> int:
    """Sum settled and pending_approval non-reversal/non-import debits since `since` in integer paise."""
    stmt = select(func.coalesce(func.sum(Transaction.amount_minor), 0)).where(
        Transaction.workspace_id == minor_workspace_id,
        Transaction.direction == "debit",
        Transaction.is_deleted == False,
        Transaction.status.in_(["succeeded", "verified", "pending_approval"]),
        Transaction.source.notin_(["reversal", "transfer", "goal_contribution", "import"]),
        Transaction.date >= since,
    )
    if exclude_tx_id:
        stmt = stmt.where(Transaction.id != exclude_tx_id)
    if category_id:
        stmt = stmt.where(Transaction.category_id == category_id)
    return int((await db.execute(stmt)).scalar() or 0)


async def evaluate_minor_spending_policy(
    db: AsyncSession,
    *,
    minor_workspace_id: str,
    amount_minor: int,
    payee_merchant: str,
    vpa: Optional[str] = None,
    description: str = "",
    category_id: Optional[str] = None,
    exclude_tx_id: Optional[str] = None,
    check_threshold: bool = True,
    now: Optional[datetime] = None,
) -> PolicyDecision:
    """
    Evaluate all active parental spending policies linked to minor_workspace_id.
    Uses integer paise arithmetic and considers both settled debits and active
    pending_approval holds so minor accounts cannot split transactions to bypass limits.
    """
    ref_now = now or datetime.now(timezone.utc)
    all_links = (
        await db.execute(
            select(ParentMinorLink).where(
                ParentMinorLink.minor_workspace_id == minor_workspace_id,
                ParentMinorLink.link_status.in_(["active", "paused"]),
            )
        )
    ).scalars().all()

    active_links = [lnk for lnk in all_links if lnk.link_status == "active"]
    paused_links = [lnk for lnk in all_links if lnk.link_status == "paused"]

    if paused_links and not active_links:
        return PolicyDecision(
            allowed=False,
            requires_approval=False,
            effective_threshold_minor=int(paused_links[0].approval_threshold_minor),
            trigger_reason="parent_controls_paused",
            violation_code="PARENT_CONTROLS_PAUSED",
            violation_message="Spending is currently paused by your parent/guardian.",
            controlling_link=paused_links[0],
            active_links_count=0,
            limits_snapshot={},
        )

    if not active_links:
        # Fallback unlinked minor safeguard: enforce ₹3,000 approval threshold cap cleanly
        over_default = amount_minor > DEFAULT_APPROVAL_THRESHOLD_MINOR
        if over_default and check_threshold:
            return PolicyDecision(
                allowed=False,
                requires_approval=True,
                effective_threshold_minor=DEFAULT_APPROVAL_THRESHOLD_MINOR,
                trigger_reason="no_active_parent_link",
                violation_code="NO_ACTIVE_PARENT_LINK",
                violation_message=(
                    f"Payments above ₹{paise_to_rupees(DEFAULT_APPROVAL_THRESHOLD_MINOR):,.2f} require an active "
                    "linked parent guardian for approval."
                ),
                controlling_link=None,
                active_links_count=0,
                limits_snapshot={"approval_threshold_minor": DEFAULT_APPROVAL_THRESHOLD_MINOR},
            )
        return PolicyDecision(
            allowed=True,
            requires_approval=False,
            effective_threshold_minor=DEFAULT_APPROVAL_THRESHOLD_MINOR,
            active_links_count=0,
            limits_snapshot={"approval_threshold_minor": DEFAULT_APPROVAL_THRESHOLD_MINOR},
        )

    controlling_link = min(active_links, key=lambda l: int(l.approval_threshold_minor))
    effective_threshold = int(controlling_link.approval_threshold_minor)

    # Resolve category slug/name for restricted_categories & category_limits checks
    cat_tokens: set[str] = set()
    if category_id:
        cat_tokens.add(category_id.strip().lower())
        cat_obj = (await db.execute(select(Category).where(Category.id == category_id))).scalars().first()
        if cat_obj:
            cat_tokens.add(cat_obj.slug.strip().lower())
            cat_tokens.add(cat_obj.name.strip().lower())

    haystack = f"{payee_merchant or ''} {vpa or ''} {description or ''}".lower()

    # 1. Blocked merchants (union across active links)
    for lnk in active_links:
        for kw in lnk.merchant_blocklist or []:
            cleaned = str(kw).strip().lower()
            if cleaned and cleaned in haystack:
                return PolicyDecision(
                    allowed=False,
                    requires_approval=False,
                    effective_threshold_minor=effective_threshold,
                    trigger_reason="merchant_blocked",
                    violation_code="MERCHANT_BLOCKED",
                    violation_message=f"Payment to '{payee_merchant}' is blocked by parental controls ('{kw}').",
                    controlling_link=lnk,
                    active_links_count=len(active_links),
                    limits_snapshot={},
                )

    # 2. Restricted categories (union across active links)
    if cat_tokens:
        for lnk in active_links:
            for r_cat in lnk.restricted_categories or []:
                cleaned = str(r_cat).strip().lower()
                if cleaned and cleaned in cat_tokens:
                    return PolicyDecision(
                        allowed=False,
                        requires_approval=False,
                        effective_threshold_minor=effective_threshold,
                        trigger_reason="category_restricted",
                        violation_code="CATEGORY_RESTRICTED",
                        violation_message="This spending category is restricted by your parent/guardian.",
                        controlling_link=lnk,
                        active_links_count=len(active_links),
                        limits_snapshot={},
                    )

    # 3. Per-transaction limit
    per_tx_caps = [int(l.per_tx_limit_minor) for l in active_links if l.per_tx_limit_minor is not None and int(l.per_tx_limit_minor) > 0]
    if per_tx_caps and amount_minor > min(per_tx_caps):
        cap = min(per_tx_caps)
        return PolicyDecision(
            allowed=False,
            requires_approval=False,
            effective_threshold_minor=effective_threshold,
            trigger_reason="per_tx_limit_exceeded",
            violation_code="PER_TX_LIMIT_EXCEEDED",
            violation_message=(
                f"Payment of ₹{paise_to_rupees(amount_minor):,.2f} exceeds per-transaction limit of "
                f"₹{paise_to_rupees(cap):,.2f}."
            ),
            controlling_link=controlling_link,
            active_links_count=len(active_links),
            limits_snapshot={"per_tx_limit_minor": cap},
        )

    async def _sum_window_debits(since_dt: datetime, cat_filter_id: Optional[str] = None) -> int:
        return await compute_period_spend_minor(
            db,
            minor_workspace_id=minor_workspace_id,
            since=since_dt,
            exclude_tx_id=exclude_tx_id,
            category_id=cat_filter_id,
        )

    day_start, week_start, month_start = window_bounds(ref_now)

    daily_spent = await _sum_window_debits(day_start)
    weekly_spent = await _sum_window_debits(week_start)
    monthly_spent = await _sum_window_debits(month_start)

    # 4. Daily limit
    daily_caps = [int(l.daily_limit_minor) for l in active_links if l.daily_limit_minor is not None and int(l.daily_limit_minor) > 0]
    if daily_caps and (daily_spent + amount_minor) > min(daily_caps):
        cap = min(daily_caps)
        return PolicyDecision(
            allowed=False,
            requires_approval=False,
            effective_threshold_minor=effective_threshold,
            trigger_reason="daily_limit_exceeded",
            violation_code="DAILY_LIMIT_EXCEEDED",
            violation_message=(
                f"Daily spending limit (₹{paise_to_rupees(cap):,.2f}) would be exceeded "
                f"(used today: ₹{paise_to_rupees(daily_spent):,.2f})."
            ),
            controlling_link=controlling_link,
            active_links_count=len(active_links),
            limits_snapshot={"daily_limit_minor": cap, "daily_spent_minor": daily_spent},
        )

    # 5. Weekly limit
    weekly_caps = [int(l.weekly_limit_minor) for l in active_links if l.weekly_limit_minor is not None and int(l.weekly_limit_minor) > 0]
    if weekly_caps and (weekly_spent + amount_minor) > min(weekly_caps):
        cap = min(weekly_caps)
        return PolicyDecision(
            allowed=False,
            requires_approval=False,
            effective_threshold_minor=effective_threshold,
            trigger_reason="weekly_limit_exceeded",
            violation_code="WEEKLY_LIMIT_EXCEEDED",
            violation_message=(
                f"Weekly spending limit (₹{paise_to_rupees(cap):,.2f}) would be exceeded "
                f"(7-day total: ₹{paise_to_rupees(weekly_spent):,.2f})."
            ),
            controlling_link=controlling_link,
            active_links_count=len(active_links),
            limits_snapshot={"weekly_limit_minor": cap, "weekly_spent_minor": weekly_spent},
        )

    # 6. Monthly limit
    monthly_caps = [int(l.monthly_limit_minor) for l in active_links if int(l.monthly_limit_minor) > 0]
    if monthly_caps and (monthly_spent + amount_minor) > min(monthly_caps):
        cap = min(monthly_caps)
        return PolicyDecision(
            allowed=False,
            requires_approval=False,
            effective_threshold_minor=effective_threshold,
            trigger_reason="monthly_limit_exceeded",
            violation_code="MONTHLY_LIMIT_EXCEEDED",
            violation_message=(
                f"Monthly spending limit (₹{paise_to_rupees(cap):,.2f}) would be exceeded "
                f"(month total: ₹{paise_to_rupees(monthly_spent):,.2f})."
            ),
            controlling_link=controlling_link,
            active_links_count=len(active_links),
            limits_snapshot={"monthly_limit_minor": cap, "monthly_spent_minor": monthly_spent},
        )

    # 7. Category-specific limits
    if category_id and cat_tokens:
        cat_caps: list[int] = []
        for lnk in active_links:
            for k, v in (lnk.category_limits_minor or {}).items():
                if str(k).strip().lower() in cat_tokens and int(v) > 0:
                    cat_caps.append(int(v))
        if cat_caps:
            cat_spent = await _sum_window_debits(month_start, cat_filter_id=category_id)
            cap = min(cat_caps)
            if (cat_spent + amount_minor) > cap:
                return PolicyDecision(
                    allowed=False,
                    requires_approval=False,
                    effective_threshold_minor=effective_threshold,
                    trigger_reason="category_limit_exceeded",
                    violation_code="CATEGORY_LIMIT_EXCEEDED",
                    violation_message=(
                        f"Category monthly cap (₹{paise_to_rupees(cap):,.2f}) would be exceeded "
                        f"(spent: ₹{paise_to_rupees(cat_spent):,.2f})."
                    ),
                    controlling_link=controlling_link,
                    active_links_count=len(active_links),
                    limits_snapshot={"category_limit_minor": cap, "category_spent_minor": cat_spent},
                )

    requires_approval = bool(check_threshold and amount_minor > effective_threshold)
    snapshot = {
        "approval_threshold_minor": effective_threshold,
        "daily_spent_minor": daily_spent,
        "weekly_spent_minor": weekly_spent,
        "monthly_spent_minor": monthly_spent,
    }
    return PolicyDecision(
        allowed=True,
        requires_approval=requires_approval,
        effective_threshold_minor=effective_threshold,
        trigger_reason="threshold_exceeded" if requires_approval else None,
        controlling_link=controlling_link,
        active_links_count=len(active_links),
        limits_snapshot=snapshot,
    )


async def assess_minor_spending_risk(
    db: AsyncSession,
    *,
    minor_workspace_id: str,
    amount_minor: int,
    payee_merchant: str,
    vpa: Optional[str] = None,
    description: str = "",
    category_id: Optional[str] = None,
    classification_confidence: Optional[float] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Combine hard parental rules with statistical/behavioral risk signals to produce an
    explainable parental risk assessment. Hard rules always take precedence.
    """
    ref_now = now or datetime.now(timezone.utc)
    policy = await evaluate_minor_spending_policy(
        db,
        minor_workspace_id=minor_workspace_id,
        amount_minor=amount_minor,
        payee_merchant=payee_merchant,
        vpa=vpa,
        description=description,
        category_id=category_id,
        now=ref_now,
    )

    lookback_90d = ref_now - timedelta(days=90)
    last_24h = ref_now - timedelta(hours=24)
    recent_txs = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == minor_workspace_id,
                Transaction.direction == "debit",
                Transaction.is_deleted == False,
                Transaction.date >= lookback_90d,
            )
        )
    ).scalars().all()

    merchant_norm = (payee_merchant or "").strip().lower()
    seen_merchants = {(t.payee_merchant or "").strip().lower() for t in recent_txs}
    is_new_merchant = bool(merchant_norm and merchant_norm not in seen_merchants)
    repeated_24h = sum(
        1
        for t in recent_txs
        if (t.payee_merchant or "").strip().lower() == merchant_norm
        and (t.date.replace(tzinfo=timezone.utc) if t.date.tzinfo is None else t.date) >= last_24h
    )

    tx_24h_count = sum(
        1
        for t in recent_txs
        if (t.date.replace(tzinfo=timezone.utc) if t.date.tzinfo is None else t.date) >= last_24h
    )
    ist_hour = (ref_now.hour + 5) % 24  # Approximate IST hour check
    is_odd_hour = ist_hour >= 23 or ist_hour < 5

    score = 10
    triggered_rules: list[str] = []
    explanations: list[str] = []

    if not policy.allowed:
        score += 65
        triggered_rules.append(policy.violation_code or "POLICY_VIOLATION")
        explanations.append(policy.violation_message or "Blocked by configured parental policy.")
        classification = "hard_policy_violation"
    elif policy.requires_approval:
        score += 45
        triggered_rules.append("APPROVAL_THRESHOLD_EXCEEDED")
        explanations.append(
            f"An approval is required for this ₹{paise_to_rupees(amount_minor):,.2f} payment because it exceeds "
            f"the configured ₹{paise_to_rupees(policy.effective_threshold_minor):,.2f} transaction limit."
        )
        classification = "hard_policy_violation"
    else:
        classification = "ordinary"

    if is_new_merchant:
        score += 15
        triggered_rules.append("NEW_MERCHANT")
        explanations.append("This merchant is new to the child's transaction history.")
        if classification == "ordinary":
            classification = "statistical_anomaly"

    if repeated_24h >= 2:
        score += 15
        triggered_rules.append("REPEATED_MERCHANT_24H")
        explanations.append(f"{repeated_24h} previous payments to this merchant occurred in the last 24 hours.")
        if classification == "ordinary":
            classification = "statistical_anomaly"

    if tx_24h_count >= 5:
        score += 10
        triggered_rules.append("HIGH_VELOCITY_24H")
        explanations.append(f"High spending velocity: {tx_24h_count} debit transactions in the last 24 hours.")

    if is_odd_hour:
        score += 10
        triggered_rules.append("ODD_HOUR_ACTIVITY")
        explanations.append("Transaction initiated during late-night hours.")

    if classification_confidence is not None and classification_confidence < 0.70:
        score += 10
        triggered_rules.append("UNCERTAIN_MERCHANT_CLASSIFICATION")
        explanations.append("Merchant category confidence is low; manual review is recommended.")
        if classification == "ordinary":
            classification = "uncertain_merchant"

    risk_score = min(100, max(0, score))
    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "medium"
    else:
        risk_level = "low"

    if not policy.allowed:
        recommended_action = "block_or_reject"
    elif policy.requires_approval:
        recommended_action = "require_parent_review"
    elif risk_level in {"high", "critical"}:
        recommended_action = "approve_with_caution"
    else:
        recommended_action = "allow"

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "classification": classification,
        "triggered_rules": triggered_rules,
        "explanation": " ".join(explanations) if explanations else "Transaction is within normal spending patterns and configured parental limits.",
        "recommended_action": recommended_action,
        "policy_decision": {
            "allowed": policy.allowed,
            "requires_approval": policy.requires_approval,
            "effective_threshold_minor": policy.effective_threshold_minor,
            "violation_code": policy.violation_code,
        },
        "supporting_evidence": {
            "amount_minor": amount_minor,
            "is_new_merchant": is_new_merchant,
            "repeated_merchant_24h": repeated_24h,
            "tx_24h_count": tx_24h_count,
            "is_odd_hour": is_odd_hour,
            "limits_snapshot": policy.limits_snapshot,
        },
    }
