from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional

class RecurringDetector:
    """
    Recurring Payment & Subscription Detection Engine
    - Identifies periodicity (Monthly, Quarterly, Annual)
    - Distinguishes EMIs, Rent, Subscriptions, and Utilities
    - Predicts Next Due Date and Remaining Days
    """

    @staticmethod
    def classify_recurring_type(merchant: str, description: str = "") -> str:
        text = f"{merchant} {description}".lower()
        if any(k in text for k in ["emi", "loan", "bajaj", "cred"]):
            return "emi"
        if any(k in text for k in ["rent", "landlord", "society", "maintenance"]):
            return "rent"
        if any(k in text for k in ["netflix", "spotify", "hotstar", "prime", "youtube", "subscription"]):
            return "subscription"
        if any(k in text for k in ["jio", "airtel", "bescom", "tata power", "gas", "broadband", "fibernet"]):
            return "utility"
        if any(k in text for k in ["salary", "payroll", "stipend"]):
            return "salary"
        return "subscription"

    @classmethod
    def detect_recurring_patterns(
        cls,
        transactions: List[Dict[str, Any]],
        min_occurrences: int = 2,
    ) -> List[Dict[str, Any]]:
        """
        Groups transaction history by payee/merchant and detects recurring periodic intervals.
        """
        # Group by payee
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for tx in transactions:
            payee = str(tx.get("payee_merchant", "")).strip()
            if not payee or payee in ["UPI Payee", "Unknown"]:
                continue
            groups.setdefault(payee, []).append(tx)

        detected_recurring = []

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        for payee, tx_list in groups.items():
            if len(tx_list) < min_occurrences:
                continue

            # Sort by date ascending
            sorted_txs = sorted(tx_list, key=lambda x: x["date"])
            dates = [t["date"] for t in sorted_txs if isinstance(t["date"], datetime)]
            amounts = [abs(t["amount"]) for t in sorted_txs]

            if len(dates) < min_occurrences:
                continue

            # Compute intervals in days between consecutive occurrences
            intervals = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
            avg_interval = sum(intervals) / len(intervals)

            # Check if interval matches periodic frequency
            frequency = None
            if 25 <= avg_interval <= 35:
                frequency = "monthly"
                cycle_days = 30
            elif 80 <= avg_interval <= 95:
                frequency = "quarterly"
                cycle_days = 90
            elif 350 <= avg_interval <= 375:
                frequency = "annual"
                cycle_days = 365

            if frequency:
                last_seen = dates[-1]
                next_due = last_seen + timedelta(days=cycle_days)
                # If next_due is in the past, roll forward to future
                while next_due < now:
                    next_due += timedelta(days=cycle_days)

                days_until_due = max(0, (next_due - now).days)
                avg_amount = sum(amounts) / len(amounts)
                desc = sorted_txs[-1].get("description", "")
                rec_type = cls.classify_recurring_type(payee, desc)

                # Confidence based on consistency
                variance = sum(abs(i - avg_interval) for i in intervals) / len(intervals)
                confidence = max(0.75, min(1.0, 1.0 - (variance / 30.0)))

                detected_recurring.append({
                    "payee_merchant": payee,
                    "recurring_type": rec_type,
                    "frequency": frequency,
                    "amount": round(avg_amount, 2),
                    "last_seen_date": last_seen.strftime("%Y-%m-%d"),
                    "next_due_date": next_due.strftime("%Y-%m-%d"),
                    "days_until_due": days_until_due,
                    "confidence": round(confidence, 2),
                    "confidence_label": f"{int(confidence * 100)}%",
                    "occurrences_detected": len(sorted_txs),
                })

        return detected_recurring

recurring_detector = RecurringDetector()
