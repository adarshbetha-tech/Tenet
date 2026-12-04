import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

class AnomalyDetector:
    """
    Statistical Anomaly & Duplicate Detection Engine
    - Per-category Z-Score & IQR Outlier Analysis
    - New Large Payee Detection
    - Odd-Hour Transaction Spikes (1 AM - 5 AM)
    - Duplicate Time-Window Matcher
    - Human-Readable Explainability
    """

    @staticmethod
    def detect_category_outliers(
        current_amount: float,
        historical_amounts: List[float],
        category_name: str,
        iqr_multiplier: float = 1.5,
    ) -> Optional[Dict[str, Any]]:
        """
        Uses IQR (Interquartile Range) and Z-Score to evaluate if transaction is an outlier.
        """
        if not historical_amounts or len(historical_amounts) < 4:
            # Insufficient baseline history
            return None

        abs_amounts = [abs(a) for a in historical_amounts]
        curr = abs(current_amount)

        q25 = float(np.percentile(abs_amounts, 25))
        q75 = float(np.percentile(abs_amounts, 75))
        iqr = q75 - q25
        median = float(np.median(abs_amounts))
        upper_bound = q75 + (iqr_multiplier * iqr)

        mean = float(np.mean(abs_amounts))
        std = float(np.std(abs_amounts)) or 1.0
        z_score = (curr - mean) / std

        if curr > upper_bound and z_score > 2.0:
            ratio = round(curr / (median or 1.0), 1)
            reason = f"Flagged because this is {ratio}x your median spend (₹{median:,.0f}) in {category_name}"
            return {
                "is_anomaly": True,
                "type": "category_outlier",
                "z_score": round(z_score, 2),
                "ratio_to_median": ratio,
                "reason": reason,
            }

        return None

    @staticmethod
    def detect_odd_hours(tx_date: datetime) -> Optional[Dict[str, Any]]:
        """Flags transactions occurring between 1:00 AM and 5:00 AM"""
        hour = tx_date.hour
        if 1 <= hour <= 4:
            time_str = tx_date.strftime("%I:%M %p")
            return {
                "is_anomaly": True,
                "type": "odd_hour",
                "reason": f"Flagged because payment was authorized at {time_str} (unusual late-night activity)",
            }
        return None

    @staticmethod
    def detect_fuzzy_duplicate(
        candidate_amount: float,
        candidate_payee: str,
        candidate_date: datetime,
        recent_transactions: List[Dict[str, Any]],
        window_hours: int = 24,
    ) -> Optional[Dict[str, Any]]:
        """
        Detects if another transaction with identical amount and payee occurred
        within window_hours.
        """
        cand_payee_clean = candidate_payee.strip().lower()
        cand_amt = round(abs(candidate_amount), 2)

        for tx in recent_transactions:
            prev_amt = round(abs(tx.get("amount", 0)), 2)
            prev_payee = str(tx.get("payee_merchant", "")).strip().lower()
            prev_date = tx.get("date")

            if not isinstance(prev_date, datetime):
                continue

            time_diff = abs((candidate_date - prev_date).total_seconds()) / 3600.0

            if time_diff <= window_hours and cand_amt == prev_amt and (
                cand_payee_clean in prev_payee or prev_payee in cand_payee_clean
            ):
                return {
                    "is_duplicate": True,
                    "matched_tx_id": tx.get("id"),
                    "window_hours": round(time_diff, 1),
                    "reason": f"Suspected duplicate: identical amount (₹{cand_amt}) to {candidate_payee} within {time_diff:.1f} hours",
                }

        return None

anomaly_detector = AnomalyDetector()
