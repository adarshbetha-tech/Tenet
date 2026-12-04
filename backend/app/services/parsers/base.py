import re
import hashlib
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel

class ParsedRow(BaseModel):
    date: datetime
    payee_merchant: str
    vpa: Optional[str] = None
    upi_ref: Optional[str] = None
    description: str
    amount: float  # Positive for credit (income), negative for debit (expense)
    txn_type: str  # 'credit' or 'debit'
    balance_after: Optional[float] = None
    amount_minor: Optional[int] = None
    balance_after_minor: Optional[int] = None
    row_index: int = 0
    dedupe_hash: str
    suggested_category: Optional[str] = None
    confidence: float = 0.85
    source: str = "keyword"


_PLACEHOLDER_REFS = {"", "-", "--", "0", "000000", "n/a", "na", "none", "null", "nan"}


def normalize_merchant_name(name: str) -> str:
    cleaned = " ".join((name or "").strip().split())
    return (cleaned or "UPI Payee")[:255]


def normalize_upi_ref(ref: Optional[str]) -> Optional[str]:
    cleaned = " ".join((ref or "").strip().split())
    if not cleaned or cleaned.lower() in _PLACEHOLDER_REFS:
        return None
    if cleaned.endswith(".0") and cleaned[:-2].isdigit():
        cleaned = cleaned[:-2]
    if len(cleaned) < 4:
        return None
    return cleaned[:100]


def generate_transaction_fingerprint(
    *,
    account_id: str,
    tx_date: datetime,
    direction: str,
    amount_minor: int,
    payee_merchant: str,
    description: str = "",
) -> str:
    """Reliable normalized fingerprint over account, date, direction, exact paise, merchant, and narration."""
    norm_date = tx_date.strftime("%Y-%m-%d")
    norm_dir = direction.strip().lower()
    norm_payee = normalize_merchant_name(payee_merchant).lower()[:40]
    norm_desc = " ".join((description or "").strip().lower().split())[:120]
    raw = f"{account_id}:{norm_date}:{norm_dir}:{int(amount_minor)}:{norm_payee}:{norm_desc}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def extract_upi_details(text: str) -> Dict[str, Optional[str]]:
    """Extracts UPI Reference Number (RRN) and Virtual Payment Address (VPA)"""
    vpa = None
    upi_ref = None

    # Search for VPA (e.g. user@okhdfcbank, swiggy@icici, 9876543210@paytm)
    vpa_match = re.search(r'([a-zA-Z0-9.\-_]+@[a-zA-Z0-9]+)', text)
    if vpa_match:
        vpa = vpa_match.group(1).lower()

    # Search for 12-digit UPI reference number
    ref_match = re.search(r'\b(\d{12})\b', text)
    if ref_match:
        upi_ref = ref_match.group(1)

    return {"vpa": vpa, "upi_ref": upi_ref}

def extract_merchant_name(description: str, vpa: Optional[str] = None) -> str:
    """Intelligently cleans and extracts Indian merchant names from transaction narration"""
    desc_upper = description.upper()
    vpa_lower = (vpa or "").lower()

    # Common Indian Merchants & VPAs
    if "SWIGGY" in desc_upper or "swiggy" in vpa_lower or "BUNDL" in desc_upper:
        return "Swiggy"
    if "ZOMATO" in desc_upper or "zomato" in vpa_lower:
        return "Zomato"
    if "UBER" in desc_upper or "uber" in vpa_lower:
        return "Uber"
    if "OLA" in desc_upper or "olacabs" in vpa_lower:
        return "Ola Cabs"
    if "AMAZON" in desc_upper or "AMZN" in desc_upper or "amazonpay" in vpa_lower:
        return "Amazon India"
    if "FLIPKART" in desc_upper or "flipkart" in vpa_lower:
        return "Flipkart"
    if "IRCTC" in desc_upper or "RAILWAY" in desc_upper:
        return "IRCTC"
    if "NETFLIX" in desc_upper:
        return "Netflix"
    if "SPOTIFY" in desc_upper:
        return "Spotify"
    if "JIO" in desc_upper or "RELIANCE JIO" in desc_upper:
        return "Reliance Jio"
    if "AIRTEL" in desc_upper:
        return "Bharti Airtel"
    if "BESCOM" in desc_upper or "ELECTRICITY" in desc_upper or "TATA POWER" in desc_upper:
        return "Electricity / BESCOM"
    if "SALARY" in desc_upper or "SAL/" in desc_upper or "PAYROLL" in desc_upper:
        return "Salary Credit"
    if "RENT" in desc_upper:
        return "House Rent"
    if "EMI" in desc_upper or "LOAN" in desc_upper:
        return "Loan EMI"
    if "ZEPTO" in desc_upper or "zepto" in vpa_lower:
        return "Zepto"
    if "BLINKIT" in desc_upper or "blinkit" in vpa_lower or "GROFERS" in desc_upper:
        return "Blinkit"
    if "BIGBASKET" in desc_upper or "bigbasket" in vpa_lower:
        return "BigBasket"
    if "PETROL" in desc_upper or "HPCL" in desc_upper or "BPCL" in desc_upper or "IOCL" in desc_upper:
        return "Fuel / Petrol"
    if "APOLLO" in desc_upper or "PHARMACY" in desc_upper or "1MG" in desc_upper:
        return "Pharmacy / Healthcare"

    # Fallback to cleaned description slice
    parts = re.split(r'[/_\-\s:]+', description)
    meaningful = [p for p in parts if len(p) > 2 and not p.isdigit() and p.upper() not in ["UPI", "REV", "DR", "CR", "TRANSFER", "PAYTO", "INB", "NEFT", "RTGS", "IMPS"]]
    if meaningful:
        return " ".join(meaningful[:3]).title()

    return "UPI Payee"

def generate_dedupe_hash(user_id: str, account_id: str, date: datetime, amount: float, upi_ref: Optional[str] = None, payee: str = "") -> str:
    """
    Deterministic dedupe hash.
    If 12-digit UPI reference exists, uses user + account + upi_ref.
    Otherwise uses user + account + formatted_date + rounded_amount + cleaned_payee.
    """
    if upi_ref and len(upi_ref) >= 6:
        raw = f"{user_id}:{account_id}:UPI:{upi_ref}"
    else:
        date_str = date.strftime("%Y-%m-%d")
        amt_str = f"{abs(amount):.2f}"
        payee_clean = payee.strip().lower()[:20]
        raw = f"{user_id}:{account_id}:{date_str}:{amt_str}:{payee_clean}"

    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
