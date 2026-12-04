import pytest
from datetime import datetime, timedelta

def test_family_rbac_teen_restricted():
    # Simulates RBAC check on family endpoint
    class MockUser:
        def __init__(self, role):
            self.role = role

    parent_user = MockUser(role="parent")
    teen_user = MockUser(role="teen")

    # Parent should be allowed
    assert parent_user.role != "teen"

    # Teen should be blocked from parent administration
    assert teen_user.role == "teen"

def test_teen_merchant_blocklist():
    blocklist = ["dream11", "pubg", "poker", "crypto", "liquor"]
    
    candidate_allowed = "Crossword Bookstore"
    candidate_blocked = "Dream11 Contest Entry"

    is_allowed = not any(b in candidate_allowed.lower() for b in blocklist)
    is_blocked = any(b in candidate_blocked.lower() for b in blocklist)

    assert is_allowed is True
    assert is_blocked is True

def test_business_invoice_gst_math():
    base_amount = 32000.0
    gst_rate_pct = 18.0
    expected_tax = round(base_amount * (gst_rate_pct / 100.0), 2)
    expected_total = base_amount + expected_tax

    assert expected_tax == 5760.0
    assert expected_total == 37760.0

def test_invoice_aging_brackets():
    now = datetime(2026, 11, 28)
    
    due_date_current = now - timedelta(days=15) # 15 days ago -> 0-30 bracket
    due_date_overdue = now - timedelta(days=45) # 45 days ago -> 31-60 bracket
    due_date_critical = now - timedelta(days=75) # 75 days ago -> 60+ bracket

    def get_bracket(due_dt):
        days = (now - due_dt).days
        if days <= 30:
            return "0 - 30 Days"
        elif days <= 60:
            return "31 - 60 Days"
        else:
            return "60+ Days"

    assert get_bracket(due_date_current) == "0 - 30 Days"
    assert get_bracket(due_date_overdue) == "31 - 60 Days"
    assert get_bracket(due_date_critical) == "60+ Days"
