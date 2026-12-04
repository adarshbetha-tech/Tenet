import pytest
from datetime import datetime, timedelta
from app.services.recurring.detector import recurring_detector
from app.services.forecasting.engine import forecast_engine

def test_monthly_recurring_detection():
    now = datetime(2026, 11, 28)
    # 3 consecutive monthly Netflix payments ~30 days apart
    mock_txs = [
        {"payee_merchant": "Netflix India", "amount": -649.0, "date": now - timedelta(days=60), "description": "Subscription"},
        {"payee_merchant": "Netflix India", "amount": -649.0, "date": now - timedelta(days=30), "description": "Subscription"},
        {"payee_merchant": "Netflix India", "amount": -649.0, "date": now, "description": "Subscription"},
    ]

    detected = recurring_detector.detect_recurring_patterns(mock_txs)
    assert len(detected) == 1
    item = detected[0]
    assert item["payee_merchant"] == "Netflix India"
    assert item["frequency"] == "monthly"
    assert item["amount"] == 649.0
    assert item["recurring_type"] == "subscription"
    assert item["confidence"] >= 0.90

def test_quarterly_utility_detection():
    now = datetime(2026, 11, 28)
    mock_txs = [
        {"payee_merchant": "Reliance Jio", "amount": -666.0, "date": now - timedelta(days=88), "description": "Broadband recharge"},
        {"payee_merchant": "Reliance Jio", "amount": -666.0, "date": now, "description": "Broadband recharge"},
    ]

    detected = recurring_detector.detect_recurring_patterns(mock_txs)
    assert len(detected) == 1
    assert detected[0]["frequency"] == "quarterly"
    assert detected[0]["recurring_type"] == "utility"

def test_cash_flow_forecast_math_and_what_if():
    initial_balance = 100000.0
    burn = 2000.0
    std = 200.0
    upcoming = []

    # Scenario 1: Standard burn
    result_normal = forecast_engine.forecast_cash_flow(
        current_balance=initial_balance,
        daily_discretionary_burn=burn,
        daily_burn_std=std,
        upcoming_recurring_items=upcoming,
        horizon_days=30,
        what_if_factor=1.0,
        shortage_threshold=10000.0,
    )
    assert result_normal["current_balance"] == 100000.0
    # After 30 days of 2000/day, balance should be 40,000
    assert result_normal["month_end_balance"] == 40000.0
    assert result_normal["shortage_warning"]["has_shortage"] is False

    # Scenario 2: What-if 20% cut (what_if_factor = 0.80)
    result_cut = forecast_engine.forecast_cash_flow(
        current_balance=initial_balance,
        daily_discretionary_burn=burn,
        daily_burn_std=std,
        upcoming_recurring_items=upcoming,
        horizon_days=30,
        what_if_factor=0.80,
    )
    # Burn is 1600/day -> 30*1600 = 48000 -> month-end is 52,000
    assert result_cut["month_end_balance"] == 52000.0
    assert result_cut["month_end_balance"] > result_normal["month_end_balance"]

def test_shortage_detection_warning():
    # Low starting balance with high burn
    initial_balance = 25000.0
    burn = 2000.0
    std = 100.0

    result = forecast_engine.forecast_cash_flow(
        current_balance=initial_balance,
        daily_discretionary_burn=burn,
        daily_burn_std=std,
        upcoming_recurring_items=[],
        horizon_days=30,
        shortage_threshold=10000.0,
    )
    # Starting 25k, burning 2k/day.
    # At day 8, balance is 9k (< 10k threshold)
    assert result["shortage_warning"]["has_shortage"] is True
    assert result["shortage_warning"]["days_to_shortage"] == 8
    assert "projected to breach" in result["shortage_warning"]["advice"]
