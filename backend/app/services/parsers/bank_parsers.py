import io
import re
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from app.services.parsers.base import (
    ParsedRow,
    extract_upi_details,
    extract_merchant_name,
    generate_dedupe_hash,
)

def parse_float(val: Any) -> float:
    if val is None or pd.isna(val):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if not val_str or val_str in {"-", "--", "N/A", "na"}:
        return 0.0
    # Check if enclosed in parenthesis (e.g. (500.00) = negative)
    if val_str.startswith("(") and val_str.endswith(")"):
        val_str = "-" + val_str[1:-1]
    try:
        return float(val_str)
    except ValueError as exc:
        raise ValueError(f"Invalid numeric amount: {val!r}") from exc

def parse_date(date_val: Any) -> datetime:
    if date_val is None or pd.isna(date_val):
        raise ValueError("Missing transaction date")
    if isinstance(date_val, datetime):
        return date_val
    if isinstance(date_val, pd.Timestamp):
        return date_val.to_pydatetime()
    date_str = str(date_val).strip()
    if not date_str:
        raise ValueError("Empty transaction date")
    for fmt in [
        "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y",
        "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%Y/%m/%d"
    ]:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {date_str!r}")

def detect_bank_format(df: pd.DataFrame) -> str:
    """Auto-detects bank format based on header column names"""
    cols = [str(c).lower().strip() for c in df.columns]
    cols_joined = " ".join(cols)

    if any("narration" in c for c in cols) and (any("chq/ref" in c for c in cols) or "closing balance" in cols_joined):
        return "HDFC"
    elif "txn date" in cols_joined and "ref no./cheque no." in cols_joined:
        return "SBI"
    elif "cheque number" in cols_joined and ("cr/dr" in cols_joined or "transaction amount" in cols_joined):
        return "ICICI"
    elif "transaction particulars" in cols_joined and "chq no" in cols_joined:
        return "AXIS"
    elif "indian bank" in cols_joined or ("withdrawal" in cols_joined and "ref no" in cols_joined):
        return "INDIAN_BANK"
    else:
        return "GENERIC"

def parse_bank_statement(
    file_bytes: bytes,
    file_type: str,
    user_id: str,
    account_id: str,
    bank_override: Optional[str] = None,
    column_mapping: Optional[Dict[str, str]] = None
) -> Tuple[str, List[ParsedRow]]:
    """
    Parses a CSV or Excel statement file for SBI, HDFC, ICICI, Axis, Indian Bank,
    or falls back to generic column mapping.
    """
    if file_type == "csv":
        # Attempt to read CSV with flexible delimiters
        try:
            df = pd.read_csv(io.BytesIO(file_bytes))
        except Exception:
            df = pd.read_csv(io.BytesIO(file_bytes), sep=";", on_bad_lines="skip")
    else:
        df = pd.read_excel(io.BytesIO(file_bytes))

    # Strip column names
    df.columns = [str(c).strip() for c in df.columns]

    bank = bank_override or detect_bank_format(df)
    results: List[ParsedRow] = []

    for row_idx, row in df.iterrows():
        # Skip completely empty separator rows safely
        if row.isna().all():
            continue

        date_val = None
        desc_val = ""
        ref_val = None
        debit_amt = 0.0
        credit_amt = 0.0
        balance_val = None

        if bank == "SBI":
            # SBI columns: Txn Date, Value Date, Description, Ref No./Cheque No., Debit, Credit, Balance
            date_col = next((c for c in df.columns if "txn date" in c.lower()), df.columns[0])
            desc_col = next((c for c in df.columns if "description" in c.lower() or "narration" in c.lower()), df.columns[2])
            ref_col = next((c for c in df.columns if "ref" in c.lower()), None)
            deb_col = next((c for c in df.columns if "debit" in c.lower()), None)
            crd_col = next((c for c in df.columns if "credit" in c.lower()), None)
            bal_col = next((c for c in df.columns if "balance" in c.lower()), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            debit_amt = parse_float(row[deb_col]) if deb_col else 0.0
            credit_amt = parse_float(row[crd_col]) if crd_col else 0.0
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        elif bank == "HDFC":
            # HDFC columns: Date, Narration, Chq/Ref No, Value Dt, Withdrawal Amt, Deposit Amt, Closing Balance
            date_col = next((c for c in df.columns if "date" in c.lower()), df.columns[0])
            desc_col = next((c for c in df.columns if "narration" in c.lower()), df.columns[1])
            ref_col = next((c for c in df.columns if "chq/ref" in c.lower() or "ref" in c.lower()), None)
            deb_col = next((c for c in df.columns if "withdrawal" in c.lower() or "debit" in c.lower()), None)
            crd_col = next((c for c in df.columns if "deposit" in c.lower() or "credit" in c.lower()), None)
            bal_col = next((c for c in df.columns if "closing balance" in c.lower() or "balance" in c.lower()), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            debit_amt = parse_float(row[deb_col]) if deb_col else 0.0
            credit_amt = parse_float(row[crd_col]) if crd_col else 0.0
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        elif bank == "ICICI":
            # ICICI columns: Transaction Date, Value Date, Description, Cheque Number, Cr/Dr, Transaction Amount, Available Balance
            date_col = next((c for c in df.columns if "transaction date" in c.lower() or "date" in c.lower()), df.columns[0])
            desc_col = next((c for c in df.columns if "description" in c.lower() or "particulars" in c.lower()), df.columns[2])
            ref_col = next((c for c in df.columns if "cheque" in c.lower() or "ref" in c.lower()), None)
            cr_dr_col = next((c for c in df.columns if "cr/dr" in c.lower()), None)
            amt_col = next((c for c in df.columns if "transaction amount" in c.lower() or "amount" in c.lower()), None)
            bal_col = next((c for c in df.columns if "available balance" in c.lower() or "balance" in c.lower()), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            raw_amt = parse_float(row[amt_col]) if amt_col else 0.0
            if cr_dr_col and pd.notna(row[cr_dr_col]):
                is_cr = "CR" in str(row[cr_dr_col]).upper()
                if is_cr:
                    credit_amt = raw_amt
                else:
                    debit_amt = raw_amt
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        elif bank == "AXIS":
            # Axis columns: Tran Date, Value Date, Transaction Particulars, Chq No, Debit, Credit, Balance
            date_col = next((c for c in df.columns if "tran date" in c.lower() or "date" in c.lower()), df.columns[0])
            desc_col = next((c for c in df.columns if "particulars" in c.lower() or "description" in c.lower()), df.columns[2])
            ref_col = next((c for c in df.columns if "chq" in c.lower()), None)
            deb_col = next((c for c in df.columns if "debit" in c.lower()), None)
            crd_col = next((c for c in df.columns if "credit" in c.lower()), None)
            bal_col = next((c for c in df.columns if "balance" in c.lower()), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            debit_amt = parse_float(row[deb_col]) if deb_col else 0.0
            credit_amt = parse_float(row[crd_col]) if crd_col else 0.0
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        elif bank == "INDIAN_BANK":
            # Indian Bank: Date, Description, Ref No, Withdrawal, Deposit, Balance
            date_col = next((c for c in df.columns if "date" in c.lower()), df.columns[0])
            desc_col = next((c for c in df.columns if "description" in c.lower()), df.columns[1])
            ref_col = next((c for c in df.columns if "ref" in c.lower()), None)
            deb_col = next((c for c in df.columns if "withdrawal" in c.lower() or "debit" in c.lower()), None)
            crd_col = next((c for c in df.columns if "deposit" in c.lower() or "credit" in c.lower()), None)
            bal_col = next((c for c in df.columns if "balance" in c.lower()), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            debit_amt = parse_float(row[deb_col]) if deb_col else 0.0
            credit_amt = parse_float(row[crd_col]) if crd_col else 0.0
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        else:
            # Generic fallback with mapping or intelligent column guessing
            mapping = column_mapping or {}
            date_col = mapping.get("date") or next((c for c in df.columns if "date" in c.lower()), df.columns[0])
            desc_col = mapping.get("description") or next((c for c in df.columns if any(k in c.lower() for k in ["desc", "narration", "particular", "merchant", "details"])), df.columns[1])
            deb_col = mapping.get("debit") or next((c for c in df.columns if any(k in c.lower() for k in ["debit", "withdrawal", "out", "expense"])), None)
            crd_col = mapping.get("credit") or next((c for c in df.columns if any(k in c.lower() for k in ["credit", "deposit", "in", "income"])), None)
            bal_col = mapping.get("balance") or next((c for c in df.columns if "balance" in c.lower()), None)
            ref_col = mapping.get("reference") or next((c for c in df.columns if any(k in c.lower() for k in ["ref", "rrn", "cheque", "chq", "id", "upi"])), None)

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            debit_amt = parse_float(row[deb_col]) if deb_col else 0.0
            credit_amt = parse_float(row[crd_col]) if crd_col else 0.0
            balance_val = parse_float(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        # Skip zero-amount informational rows
        if debit_amt == 0.0 and credit_amt == 0.0:
            continue

        # Calculate net amount (credit > 0, debit < 0)
        if credit_amt > 0:
            net_amount = credit_amt
            txn_type = "credit"
        else:
            net_amount = -abs(debit_amt)
            txn_type = "debit"

        # Extract UPI VPA and 12-digit UPI RRN
        upi_info = extract_upi_details(desc_val)
        vpa = upi_info["vpa"]
        final_upi_ref = upi_info["upi_ref"] or ref_val
        merchant = extract_merchant_name(desc_val, vpa)

        # Generate dedupe hash
        dedupe_hash = generate_dedupe_hash(
            user_id=user_id,
            account_id=account_id,
            date=date_val,
            amount=net_amount,
            upi_ref=final_upi_ref,
            payee=merchant,
        )

        results.append(
            ParsedRow(
                date=date_val,
                payee_merchant=merchant,
                vpa=vpa,
                upi_ref=final_upi_ref,
                description=desc_val.strip(),
                amount=net_amount,
                txn_type=txn_type,
                balance_after=balance_val,
                dedupe_hash=dedupe_hash,
            )
        )

    return bank, results
