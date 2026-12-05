import numpy as np
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional

class CashFlowForecastEngine:
    """
    Cash-flow forecast to month-end / 30-day horizon with:
    - Expected recurring debits deduction
    - Daily discretionary burn rate with exponential smoothing
    - Confidence bands (Upper, Median, Lower)
    - Projected Shortage Warning Date & Deficit Amount
    - Interactive What-If spend adjustments
    """

    @staticmethod
    def forecast_cash_flow(
        current_balance: float,
        daily_discretionary_burn: float,
        daily_burn_std: float,
        upcoming_recurring_items: List[Dict[str, Any]],
        horizon_days: int = 30,
        what_if_factor: float = 1.0, # e.g. 0.85 = 15% reduction in discretionary spend
        shortage_threshold: float = 10000.0, # Alert if balance dips below 10k buffer
    ) -> Dict[str, Any]:
        adjusted_burn = daily_discretionary_burn * what_if_factor
        std = max(100.0, daily_burn_std)

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        timeline = []
        running_median = current_balance
        running_lower = current_balance
        running_upper = current_balance

        shortage_detected = False
        shortage_date = None
        days_to_shortage = None
        shortfall_amount = 0.0

        for d in range(1, horizon_days + 1):
            day_date = now + timedelta(days=d)
            day_str = day_date.strftime("%d %b")
            date_iso = day_date.strftime("%Y-%m-%d")

            # Check if any scheduled recurring items fall on this day
            scheduled_debit = 0.0
            scheduled_credit = 0.0
            for item in upcoming_recurring_items:
                due = item.get("next_due_date")
                if due and due.startswith(date_iso):
                    amt = abs(item.get("amount", 0))
                    if item.get("recurring_type") == "salary":
                        scheduled_credit += amt
                    else:
                        scheduled_debit += amt

            # Update running balance
            running_median = running_median + scheduled_credit - scheduled_debit - adjusted_burn

            # Confidence band grows as sqrt(d)
            band_spread = 1.645 * std * np.sqrt(d) # 90% confidence interval
            running_upper = running_median + band_spread
            running_lower = max(0.0, running_median - band_spread)

            if not shortage_detected and running_median < shortage_threshold:
                shortage_detected = True
                shortage_date = day_str
                days_to_shortage = d
                shortfall_amount = round(shortage_threshold - running_median, 2)

            timeline.append({
                "day": d,
                "date": day_str,
                "median_balance": round(running_median, 2),
                "upper_band": round(running_upper, 2),
                "lower_band": round(running_lower, 2),
                "scheduled_debit": round(scheduled_debit, 2),
                "scheduled_credit": round(scheduled_credit, 2),
            })

        month_end_balance = round(running_median, 2)

        return {
            "current_balance": round(current_balance, 2),
            "month_end_balance": month_end_balance,
            "horizon_days": horizon_days,
            "daily_burn_rate": round(adjusted_burn, 2),
            "what_if_factor": what_if_factor,
            "shortage_warning": {
                "has_shortage": shortage_detected,
                "shortage_date": shortage_date,
                "days_to_shortage": days_to_shortage,
                "shortfall_amount": shortfall_amount,
                "threshold": shortage_threshold,
                "advice": f"Balance projected to breach ₹{shortage_threshold:,.0f} reserve on {shortage_date}. Consider cutting discretionary dining & shopping." if shortage_detected else "Cash flow is stable. Month-end balance remains comfortably above reserve.",
            },
            "timeline": timeline,
        }

forecast_engine = CashFlowForecastEngine()
