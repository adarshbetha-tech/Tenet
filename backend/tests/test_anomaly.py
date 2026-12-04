import pytest
from datetime import datetime
from app.services.anomaly.detector import anomaly_detector

def test_category_outlier_detection():
    # Historical food spend between 300 and 600
    history = [350.0, 420.0, 500.0, 380.0, 450.0, 520.0, 400.0, 480.0]
    normal_tx = 460.0
    outlier_tx = 4500.0 # 9x normal spend

    # Normal spend should not flag
    res_normal = anomaly_detector.detect_category_outliers(normal_tx, history, "Food & Dining")
    assert res_normal is None

    # Large spike should flag with explainable rationale
    res_outlier = anomaly_detector.detect_category_outliers(outlier_tx, history, "Food & Dining")
    assert res_outlier is not None
    assert res_outlier["is_anomaly"] is True
    assert "median spend" in res_outlier["reason"]

def test_odd_hour_detection():
    normal_time = datetime(2026, 11, 28, 14, 30, 0) # 2:30 PM
    odd_time = datetime(2026, 11, 28, 2, 45, 0) # 2:45 AM

    assert anomaly_detector.detect_odd_hours(normal_time) is None

    odd_res = anomaly_detector.detect_odd_hours(odd_time)
    assert odd_res is not None
    assert odd_res["is_anomaly"] is True
    assert "late-night" in odd_res["reason"]

def test_fuzzy_duplicate_detection():
    now = datetime(2026, 11, 28, 12, 0, 0)
    recent_txs = [
        {
            "id": "tx_prev_1",
            "amount": -480.0,
            "payee_merchant": "Swiggy UPI",
            "date": datetime(2026, 11, 28, 11, 55, 0), # 5 mins ago
        }
    ]

    dupe_res = anomaly_detector.detect_fuzzy_duplicate(
        candidate_amount=-480.0,
        candidate_payee="Swiggy UPI",
        candidate_date=now,
        recent_transactions=recent_txs,
        window_hours=24,
    )
    assert dupe_res is not None
    assert dupe_res["is_duplicate"] is True
    assert dupe_res["matched_tx_id"] == "tx_prev_1"
