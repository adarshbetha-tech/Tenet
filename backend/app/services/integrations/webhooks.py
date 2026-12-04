import hashlib
from datetime import datetime
from typing import Dict, Any, Tuple
from app.services.parsers.base import ParsedRow, generate_dedupe_hash

def process_razorpay_webhook_payload(
    payload: Dict[str, Any],
    user_id: str,
    account_id: str
) -> Tuple[bool, str, ParsedRow]:
    """
    Parses a Razorpay payment webhook event (e.g. payment.captured or payment.authorized).
    Converts amount from paise (100 paise = ₹1) to standard INR float.
    """
    event_type = payload.get("event", "")
    payment_obj = payload.get("payload", {}).get("payment", {}).get("entity", {})

    if not payment_obj:
        raise ValueError("Invalid Razorpay payload structure: missing payment.entity")

    payment_id = payment_obj.get("id")
    amount_paise = payment_obj.get("amount", 0)
    amount_inr = float(amount_paise) / 100.0 # Convert paise to INR
    vpa = payment_obj.get("vpa")
    method = payment_obj.get("method", "upi")
    contact = payment_obj.get("contact", "")
    email = payment_obj.get("email", "")
    created_at_ts = payment_obj.get("created_at")

    tx_date = datetime.fromtimestamp(created_at_ts) if created_at_ts else datetime.utcnow()
    merchant = f"Customer ({vpa or contact or email or 'Business Sale'})"
    desc = f"Razorpay Payment {payment_id} via {method.upper()}"

    # Dedupe hash for webhook using payment_id as reference
    dedupe_hash = hashlib.sha256(f"{user_id}:{account_id}:RZP:{payment_id}".encode("utf-8")).hexdigest()

    parsed = ParsedRow(
        date=tx_date,
        payee_merchant=merchant,
        vpa=vpa,
        upi_ref=payment_id,
        description=desc,
        amount=amount_inr, # Sales credit is positive
        txn_type="credit",
        balance_after=None,
        dedupe_hash=dedupe_hash,
        suggested_category="Business Sales",
        confidence=1.0,
        source="webhook",
    )

    return True, event_type, parsed
