import os
import pytest
from datetime import datetime
from app.services.parsers.bank_parsers import parse_bank_statement, detect_bank_format
from app.services.parsers.base import extract_upi_details, extract_merchant_name, generate_dedupe_hash

def test_extract_upi_vpa_and_ref():
    sample_text = "UPI/432190881290/PAYTO/swiggy@icici/Food Order"
    details = extract_upi_details(sample_text)
    assert details["vpa"] == "swiggy@icici"
    assert details["upi_ref"] == "432190881290"

def test_extract_merchant_name():
    assert extract_merchant_name("UPI/432190881290/PAYTO/swiggy@icici") == "Swiggy"
    assert extract_merchant_name("UPI-ZOMATO-zomato@paytm-ORDER") == "Zomato"
    assert extract_merchant_name("UBER INDIA RIDES PVT LTD") == "Uber"
    assert extract_merchant_name("ACH SALARY CREDIT TECH CORP") == "Salary Credit"
    assert extract_merchant_name("BESCOM ELECTRICITY BILL") == "Electricity / BESCOM"

def test_deterministic_dedupe_hash():
    user_id = "user_123"
    account_id = "acc_456"
    date = datetime(2026, 11, 28, 12, 0, 0)
    amount = -480.0
    ref = "432190882001"

    hash1 = generate_dedupe_hash(user_id, account_id, date, amount, upi_ref=ref, payee="Swiggy")
    hash2 = generate_dedupe_hash(user_id, account_id, date, amount, upi_ref=ref, payee="Swiggy")
    assert hash1 == hash2

    # Different ref yields different hash
    hash3 = generate_dedupe_hash(user_id, account_id, date, amount, upi_ref="432190882002", payee="Swiggy")
    assert hash1 != hash3

def test_sbi_statement_parsing():
    sample_csv = b"""Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance
2026-11-20,2026-11-20,UPI/432190882001/PAYTO/swiggy@icici/Food Order,432190882001,480.00,,124520.00
2026-11-25,2026-11-25,SALARY CREDIT / TECH CORP PRIVATE LTD,SAL987211,,145000.00,265265.00
"""
    bank, rows = parse_bank_statement(
        file_bytes=sample_csv,
        file_type="csv",
        user_id="u1",
        account_id="a1"
    )
    assert bank == "SBI"
    assert len(rows) == 2
    assert rows[0].payee_merchant == "Swiggy"
    assert rows[0].amount == -480.0
    assert rows[0].txn_type == "debit"
    assert rows[1].payee_merchant == "Salary Credit"
    assert rows[1].amount == 145000.0
    assert rows[1].txn_type == "credit"

def test_hdfc_statement_parsing():
    sample_csv = b"""Date,Narration,Chq/Ref No,Value Dt,Withdrawal Amt,Deposit Amt,Closing Balance
20/11/2026,UPI-SWIGGY-swiggy@icici-432190883001-PAYMENT,432190883001,20/11/2026,520.00,,95400.00
24/11/2026,ACH CR-SALARY-INFOTECH LTD,ACH98231,24/11/2026,,160000.00,251631.00
"""
    bank, rows = parse_bank_statement(
        file_bytes=sample_csv,
        file_type="csv",
        user_id="u1",
        account_id="a1"
    )
    assert bank == "HDFC"
    assert len(rows) == 2
    assert rows[0].payee_merchant == "Swiggy"
    assert rows[0].amount == -520.0
    assert rows[1].amount == 160000.0
