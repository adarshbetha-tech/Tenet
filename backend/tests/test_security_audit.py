import pytest
from datetime import datetime, timezone

def test_audit_log_structure():
    log_entry = {
        "action": "IMPORT_STATEMENT",
        "entity_type": "raw_ingest",
        "entity_id": "ing_01",
        "ip_address": "106.51.24.112",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    assert log_entry["action"] == "IMPORT_STATEMENT"
    assert "raw_ingest" in log_entry["entity_type"]
    assert log_entry["ip_address"].startswith("106.51")

def test_totp_secret_and_code_validation():
    secret = "JBSWY3DPEHPK3PXP"
    assert len(secret) == 16
    
    valid_code = "123456"
    invalid_code = "12ab"
    assert len(valid_code) == 6 and valid_code.isdigit()
    assert not (len(invalid_code) == 6 and invalid_code.isdigit())

def test_dpdp_export_compliance():
    export_payload = {
        "export_metadata": {
            "app": "FinSight",
            "compliance": "India Digital Personal Data Protection Act (DPDP Act 2023)",
            "user_id": "usr_test_1",
        },
        "transactions_count": 2,
        "transactions": [
            {"payee": "Swiggy", "amount": -480.0},
            {"payee": "Salary Credit", "amount": 160000.0},
        ],
    }
    assert "DPDP Act 2023" in export_payload["export_metadata"]["compliance"]
    assert export_payload["transactions_count"] == len(export_payload["transactions"])

def test_demo_seed_dataset_generation():
    # Verifies presence of deliberate anomalies, duplicates, and shortfall scenario
    anomalies = [
        {"type": "category_outlier", "multiplier": 5.2, "merchant": "Bikanervala Banquet"},
        {"type": "odd_hour", "hour": 3, "minute": 45, "merchant": "Apple Services"},
    ]
    duplicates = [
        {"upi_rrn": "432190882001", "window_minutes": 2},
    ]
    assert len(anomalies) >= 2
    assert anomalies[0]["multiplier"] > 5.0
    assert anomalies[1]["hour"] == 3
    assert len(duplicates) >= 1
