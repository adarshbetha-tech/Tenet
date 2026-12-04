from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.money import paise_to_rupees
from app.models.entities import Category, ParentMinorLink, Transaction, Workspace
from app.services.anomaly.detector import anomaly_detector
from app.services.parsers.base import normalize_merchant_name
from app.services.realtime.notification_service import queue_workspace_role_notifications


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def evaluate_and_record_transaction_anomaly(
    db: AsyncSession,
    *,
    tx: Transaction,
    workspace_id: str,
    workspace_type: str,
    is_historical_import: bool = False,
) -> list[dict[str, Any]]:
    """
    Evaluate a settled debit Transaction using:
    - IQR + Z-Score category outliers
    - Isolation Forest (when >= 12 settled debits exist)
    - Historical merchant amount spikes
    - Rapid repeated spending & unusual daily transaction frequency
    - Unexpected category spending
    - Odd-hour activity (1 AM - 5 AM)

    Stores anomaly_score, anomaly_severity, anomaly_explanation, anomaly_evidence,
    anomaly_detected_at, and anomaly_review_status strictly independent of category review
    and duplicate review. Never labels transactions as fraudulent or invents purchased items.
    Returns queued real-time notification payloads (empty for historical backfills).
    """
    if tx.direction != "debit" or tx.status not in {"succeeded", "verified"} or tx.source in {"reversal", "transfer", "goal_contribution"}:
        return []

    tx_dt = _as_utc(tx.date)
    lookback = tx_dt - timedelta(days=90)

    history = (
        await db.execute(
            select(Transaction).where(
                Transaction.workspace_id == workspace_id,
                Transaction.id != tx.id,
                Transaction.direction == "debit",
                Transaction.is_deleted == False,
                Transaction.status.in_(["succeeded", "verified"]),
                Transaction.source.notin_(["reversal", "transfer", "goal_contribution"]),
                Transaction.date >= lookback,
            )
        )
    ).scalars().all()

    cat_name = "Uncategorized"
    if tx.category_id:
        c_obj = (await db.execute(select(Category).where(Category.id == tx.category_id))).scalars().first()
        if c_obj:
            cat_name = c_obj.name

    curr_rupees = paise_to_rupees(int(tx.amount_minor))
    methods: list[str] = []
    reasons: list[str] = []
    evidence: dict[str, Any] = {"is_historical": bool(is_historical_import), "methods": methods}
    score_components: list[float] = []

    # 1. Category IQR & Z-Score outlier
    cat_peers = [paise_to_rupees(int(h.amount_minor)) for h in history if h.category_id == tx.category_id]
    outlier = anomaly_detector.detect_category_outliers(curr_rupees, cat_peers, cat_name)
    if outlier:
        methods.append("iqr_z_score")
        reasons.append(outlier["reason"])
        evidence["category_outlier"] = outlier
        score_components.append(min(1.0, float(outlier["z_score"]) / 4.0))

    # 2. Historical merchant behavior spike
    norm_payee = normalize_merchant_name(tx.payee_merchant).lower()
    merchant_peers = [
        paise_to_rupees(int(h.amount_minor))
        for h in history
        if normalize_merchant_name(h.payee_merchant).lower() == norm_payee
    ]
    if len(merchant_peers) >= 3 and curr_rupees >= 500.0:
        m_median = float(np.median(merchant_peers))
        if m_median > 0 and curr_rupees >= 2.5 * m_median:
            ratio = round(curr_rupees / m_median, 1)
            methods.append("merchant_baseline")
            reasons.append(
                f"Amount ₹{curr_rupees:,.2f} is {ratio}x your historical median (₹{m_median:,.0f}) at {tx.payee_merchant}"
            )
            evidence["merchant_baseline"] = {"median_rupees": round(m_median, 2), "ratio": ratio, "prior_visits": len(merchant_peers)}
            score_components.append(min(0.95, 0.55 + min(0.4, (ratio - 2.0) * 0.1)))

    # 3. Rapid repeated spending (>= 3 debits within trailing 2 hours)
    two_hours_ago = tx_dt - timedelta(hours=2)
    rapid_recent = [h for h in history if two_hours_ago <= _as_utc(h.date) <= tx_dt]
    if len(rapid_recent) >= 3:
        methods.append("rapid_repeated_spending")
        reasons.append(f"{len(rapid_recent) + 1} debit transactions observed within a 2-hour window")
        evidence["rapid_repeated_count_2h"] = len(rapid_recent) + 1
        score_components.append(0.72)

    # 4. Unusual daily spending frequency
    same_day_count = sum(1 for h in history if _as_utc(h.date).date() == tx_dt.date()) + 1
    active_days = len({_as_utc(h.date).date() for h in history})
    if active_days >= 5 and same_day_count >= 5:
        avg_daily_tx = len(history) / active_days
        if same_day_count >= max(5.0, 2.5 * avg_daily_tx):
            methods.append("unusual_frequency")
            reasons.append(f"High daily transaction frequency ({same_day_count} debits vs {avg_daily_tx:.1f} daily average)")
            evidence["daily_frequency"] = {"today_count": same_day_count, "avg_daily": round(avg_daily_tx, 2)}
            score_components.append(0.68)

    # 5. Unexpected category spending (>= ₹1,500 in an unseen category with mature history)
    if len(history) >= 8 and tx.category_id and not cat_peers and curr_rupees >= 1500.0:
        methods.append("unexpected_category")
        reasons.append(f"First significant transaction (₹{curr_rupees:,.2f}) observed in {cat_name}")
        evidence["unexpected_category"] = {"category": cat_name, "prior_category_count": 0}
        score_components.append(0.62)

    # 6. Odd hour transaction (1 AM - 5 AM)
    odd = anomaly_detector.detect_odd_hours(tx_dt)
    if odd:
        methods.append("odd_hour")
        reasons.append(odd["reason"])
        evidence["odd_hour"] = odd
        score_components.append(0.60)

    # 7. Isolation Forest multi-feature outlier when sufficient history (>= 12 debits)
    if len(history) >= 12:
        try:
            all_med = max(1.0, float(np.median([paise_to_rupees(int(h.amount_minor)) for h in history])))

            def _vec(amount_r: float, dt_val: datetime, peers_cnt: int) -> list[float]:
                return [float(np.log1p(amount_r)), float(dt_val.hour), float(dt_val.weekday()), float(amount_r / all_med), float(peers_cnt)]

            train_X = np.array(
                [
                    _vec(
                        paise_to_rupees(int(h.amount_minor)),
                        _as_utc(h.date),
                        sum(1 for p in history if p.category_id == h.category_id),
                    )
                    for h in history
                ]
            )
            iso = IsolationForest(contamination=0.08, random_state=42, n_estimators=50)
            iso.fit(train_X)
            cand_X = np.array([_vec(curr_rupees, tx_dt, len(cat_peers))])
            pred = int(iso.predict(cand_X)[0])
            raw_df = float(iso.decision_function(cand_X)[0])
            if pred == -1 and curr_rupees >= all_med:
                methods.append("isolation_forest")
                reasons.append("Multivariate Isolation Forest identified an unusual spend pattern relative to baseline behavior")
                evidence["isolation_forest_decision"] = round(raw_df, 4)
                score_components.append(min(0.95, 0.65 + max(0.0, -raw_df)))
        except Exception:
            pass

    if not methods:
        return []

    final_score = round(min(1.0, max(score_components)), 2)
    if final_score >= 0.80 or len(methods) >= 2:
        severity = "high" if final_score >= 0.82 else "medium"
    elif final_score >= 0.65:
        severity = "medium"
    else:
        severity = "low"

    prefix = "[Historical Import Finding] " if is_historical_import else ""
    explanation = f"{prefix}Unusual spending pattern observed (not necessarily unauthorized): " + "; ".join(reasons) + "."

    now = datetime.now(timezone.utc)
    tx.anomaly_score = final_score
    tx.anomaly_severity = severity
    tx.anomaly_explanation = explanation[:1000]
    tx.anomaly_evidence = evidence
    tx.anomaly_detected_at = now
    tx.anomaly_review_status = "pending"

    if is_historical_import or severity == "low":
        return []

    # Persist & prepare real-time notifications only for current non-historical medium/high findings
    queued: list[dict[str, Any]] = []
    dedupe = f"anomaly:{tx.id}"
    title = f"Unusual Spending Observed: {tx.payee_merchant}"
    msg = f"₹{curr_rupees:,.2f} at {tx.payee_merchant} ({cat_name}) — {explanation}"

    if workspace_type == "minor":
        # Notify ONLY active linked parent guardians (respecting notification_preferences) + minor workspace owner
        queued.extend(
            await queue_workspace_role_notifications(
                db,
                workspace_id=workspace_id,
                allowed_roles={"owner", "minor_member"},
                notif_type="unusual_spending",
                title=title,
                message=msg,
                severity="warning" if severity == "medium" else "critical",
                action_url="/minor",
                related_entity_type="transaction",
                related_entity_id=tx.id,
                dedupe_prefix=dedupe,
            )
        )
        links = (
            await db.execute(
                select(ParentMinorLink).where(
                    ParentMinorLink.minor_workspace_id == workspace_id,
                    ParentMinorLink.link_status == "active",
                )
            )
        ).scalars().all()
        for lnk in links:
            prefs = lnk.notification_preferences or {}
            if prefs.get("on_unusual_spend", True) is False:
                continue
            queued.extend(
                await queue_workspace_role_notifications(
                    db,
                    workspace_id=lnk.parent_workspace_id,
                    allowed_roles={"owner", "parent_guardian"},
                    notif_type="unusual_spending",
                    title=f"Child Unusual Spending Alert: {tx.payee_merchant}",
                    message=msg,
                    severity="warning" if severity == "medium" else "critical",
                    action_url="/parent",
                    related_entity_type="transaction",
                    related_entity_id=tx.id,
                    dedupe_prefix=f"{dedupe}:{lnk.parent_workspace_id}",
                )
            )
    else:
        queued.extend(
            await queue_workspace_role_notifications(
                db,
                workspace_id=workspace_id,
                allowed_roles={"owner", "parent_guardian", "business_manager"},
                notif_type="unusual_spending",
                title=title,
                message=msg,
                severity="warning" if severity == "medium" else "critical",
                action_url="/unusual-spending",
                related_entity_type="transaction",
                related_entity_id=tx.id,
                dedupe_prefix=dedupe,
            )
        )

    return queued
