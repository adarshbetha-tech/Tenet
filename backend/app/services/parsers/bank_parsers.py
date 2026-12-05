import io
import math
import re
import zipfile
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from app.core.money import paise_to_rupees, rupees_to_paise
from app.services.parsers.base import (
    ParsedRow,
    extract_upi_details,
    extract_merchant_name,
    generate_dedupe_hash,
    normalize_merchant_name,
    normalize_upi_ref,
)

MAX_STATEMENT_BYTES = 10 * 1024 * 1024  # 10 MB upload cap


class StatementValidationError(ValueError):
    """Structured validation error carrying an HTTP status code."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def validate_statement_upload(filename: Optional[str], file_bytes: bytes) -> Tuple[str, str]:
    """Validate uploaded statement extension, byte size, and file magic bytes."""
    clean_name = (filename or "statement.csv").strip()
    if "." not in clean_name:
        raise StatementValidationError("Uploaded file must have a .csv, .xlsx, .xls, or .pdf extension.", status_code=400)
    ext = clean_name.rsplit(".", 1)[-1].lower()
    if ext not in {"csv", "xlsx", "xls", "pdf"}:
        raise StatementValidationError("Only CSV, Excel (.xlsx, .xls), and PDF (.pdf) files are supported.", status_code=400)
    if not file_bytes:
        raise StatementValidationError("Uploaded statement file is empty.", status_code=400)
    if len(file_bytes) > MAX_STATEMENT_BYTES:
        raise StatementValidationError("Uploaded file exceeds the 10 MB maximum size limit.", status_code=413)

    if ext == "pdf":
        if not file_bytes.startswith(b"%PDF-"):
            raise StatementValidationError("File contents do not match a valid PDF statement.", status_code=422)
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                if len(pdf.pages) == 0:
                    raise StatementValidationError("Uploaded PDF contains zero pages.", status_code=422)
                if len(pdf.pages) > 25:
                    raise StatementValidationError("PDF statement exceeds maximum allowed 25 pages.", status_code=413)
        except StatementValidationError:
            raise
        except Exception as exc:
            raise StatementValidationError(f"Invalid or unreadable PDF statement: {exc}", status_code=422) from exc
        return ext, "pdf"

    if ext == "csv":
        if file_bytes.startswith(b"%PDF") or file_bytes.startswith(b"PK\x03\x04") or file_bytes.startswith(b"MZ"):
            raise StatementValidationError("File contents do not match a valid text CSV statement.", status_code=422)
        if b"\x00" in file_bytes[:4096]:
            raise StatementValidationError("Binary content is not allowed in CSV uploads.", status_code=422)
        return ext, "csv"

    if ext == "xlsx":
        if not zipfile.is_zipfile(io.BytesIO(file_bytes)):
            raise StatementValidationError("Invalid or corrupted .xlsx workbook.", status_code=422)
    elif ext == "xls":
        # OLE2 compound document signature for legacy .xls
        if not file_bytes.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
            raise StatementValidationError("Invalid or corrupted .xls workbook.", status_code=422)

    return ext, "excel"


def _clean_numeric_str(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and not math.isfinite(val):
            raise ValueError(f"Non-finite numeric amount: {val!r}")
        return str(val)
    val_str = str(val).replace(",", "").replace("₹", "").replace("Rs.", "").replace("INR", "").strip()
    if not val_str or val_str in {"-", "--", "N/A", "na", "NA"}:
        return None
    if val_str.startswith("(") and val_str.endswith(")"):
        val_str = "-" + val_str[1:-1].strip()
    return val_str


def parse_float(val: Any) -> float:
    cleaned = _clean_numeric_str(val)
    if cleaned is None:
        return 0.0
    try:
        parsed = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid numeric amount: {val!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite numeric amount: {val!r}")
    return parsed


def parse_amount_minor(val: Any) -> Optional[int]:
    cleaned = _clean_numeric_str(val)
    if cleaned is None:
        return None
    try:
        return rupees_to_paise(cleaned)
    except Exception as exc:
        raise ValueError(f"Invalid monetary amount: {val!r}") from exc


def parse_date(date_val: Any) -> datetime:
    if date_val is None or pd.isna(date_val):
        raise ValueError("Missing transaction date")
    if isinstance(date_val, pd.Timestamp):
        return date_val.to_pydatetime()
    if isinstance(date_val, datetime):
        return date_val
    date_str = str(date_val).strip()
    if not date_str:
        raise ValueError("Empty transaction date")
    for fmt in [
        "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y",
        "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%Y/%m/%d",
        "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S",
        "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M",
    ]:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Unrecognized date format: {date_str!r}") from exc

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
    if file_type == "pdf":
        import pdfplumber

        extracted_rows: list[list[str]] = []
        text_lines: list[str] = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages[:25]:
                for tbl in page.extract_tables() or []:
                    for r in tbl:
                        if r and any(cell and str(cell).strip() for cell in r):
                            extracted_rows.append([str(c or "").strip() for c in r])
                txt = page.extract_text() or ""
                if txt:
                    text_lines.extend(txt.splitlines())

        if len(extracted_rows) >= 2:
            headers = extracted_rows[0]
            df = pd.DataFrame(extracted_rows[1:], columns=headers)
        else:
            # Fallback text-line parser: Date | Description | Amount
            line_records = []
            line_re = re.compile(
                r"^\s*(\d{2}[/-]\d{2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\s+(.+?)\s+([+-]?(?:Rs\.?|INR|₹)?\s*\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*$",
                re.IGNORECASE,
            )
            for ln in text_lines:
                m = line_re.match(ln.strip())
                if m:
                    line_records.append({"Date": m.group(1), "Description": m.group(2).strip(), "Amount": m.group(3)})
            df = pd.DataFrame(line_records)
    elif file_type == "csv":
        # Attempt to read CSV with flexible delimiters
        try:
            df = pd.read_csv(io.BytesIO(file_bytes))
            if len(df.columns) == 1 and ";" in str(df.columns[0]):
                df = pd.read_csv(io.BytesIO(file_bytes), sep=";")
        except Exception:
            df = pd.read_csv(io.BytesIO(file_bytes), sep=";", on_bad_lines="skip")
    else:
        df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl" if file_bytes.startswith(b"PK") else None)

    if df.empty or len(df.columns) < 2:
        raise ValueError("Statement file has insufficient columns or no rows.")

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
        debit_minor = 0
        credit_minor = 0
        balance_minor: Optional[int] = None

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
            debit_minor = abs(parse_amount_minor(row[deb_col]) or 0) if deb_col else 0
            credit_minor = abs(parse_amount_minor(row[crd_col]) or 0) if crd_col else 0
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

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
            debit_minor = abs(parse_amount_minor(row[deb_col]) or 0) if deb_col else 0
            credit_minor = abs(parse_amount_minor(row[crd_col]) or 0) if crd_col else 0
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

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
            raw_minor = parse_amount_minor(row[amt_col]) or 0 if amt_col else 0
            if cr_dr_col and pd.notna(row[cr_dr_col]):
                is_cr = "CR" in str(row[cr_dr_col]).upper()
                if is_cr:
                    credit_minor = abs(raw_minor)
                else:
                    debit_minor = abs(raw_minor)
            elif raw_minor >= 0:
                credit_minor = raw_minor
            else:
                debit_minor = abs(raw_minor)
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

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
            debit_minor = abs(parse_amount_minor(row[deb_col]) or 0) if deb_col else 0
            credit_minor = abs(parse_amount_minor(row[crd_col]) or 0) if crd_col else 0
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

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
            debit_minor = abs(parse_amount_minor(row[deb_col]) or 0) if deb_col else 0
            credit_minor = abs(parse_amount_minor(row[crd_col]) or 0) if crd_col else 0
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        else:
            # Generic fallback with mapping or intelligent column guessing
            mapping = column_mapping or {}
            date_col = mapping.get("date") or next((c for c in df.columns if "date" in c.lower()), None)
            if not date_col:
                raise ValueError("Missing required date column in uploaded statement.")
            desc_col = mapping.get("description") or next(
                (c for c in df.columns if any(k in c.lower() for k in ["desc", "narration", "particular", "merchant", "details", "payee"])),
                df.columns[1] if len(df.columns) > 1 else df.columns[0],
            )
            deb_col = mapping.get("debit") or next((c for c in df.columns if any(k in c.lower() for k in ["debit", "withdrawal", "out", "expense"])), None)
            crd_col = mapping.get("credit") or next((c for c in df.columns if any(k in c.lower() for k in ["credit", "deposit", "in", "income"])), None)
            amt_col = mapping.get("amount") or next((c for c in df.columns if "amount" in c.lower()), None)
            dir_col = mapping.get("direction") or next((c for c in df.columns if any(k in c.lower() for k in ["cr/dr", "type", "direction"])), None)
            bal_col = mapping.get("balance") or next((c for c in df.columns if "balance" in c.lower()), None)
            ref_col = mapping.get("reference") or next((c for c in df.columns if any(k in c.lower() for k in ["ref", "rrn", "cheque", "chq", "id", "upi"])), None)

            if not deb_col and not crd_col and not amt_col:
                raise ValueError("Missing debit/credit or amount column in uploaded statement.")

            date_val = parse_date(row[date_col])
            desc_val = str(row[desc_col]) if desc_col and pd.notna(row[desc_col]) else ""
            ref_val = str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None
            if deb_col or crd_col:
                debit_minor = abs(parse_amount_minor(row[deb_col]) or 0) if deb_col else 0
                credit_minor = abs(parse_amount_minor(row[crd_col]) or 0) if crd_col else 0
            elif amt_col:
                raw_minor = parse_amount_minor(row[amt_col]) or 0
                if dir_col and pd.notna(row[dir_col]):
                    d_str = str(row[dir_col]).strip().upper()
                    if any(tok in d_str for tok in ("CR", "CREDIT", "INCOME", "IN")):
                        credit_minor = abs(raw_minor)
                    else:
                        debit_minor = abs(raw_minor)
                elif raw_minor >= 0:
                    credit_minor = raw_minor
                else:
                    debit_minor = abs(raw_minor)
            balance_minor = parse_amount_minor(row[bal_col]) if bal_col and pd.notna(row[bal_col]) else None

        # Skip zero-amount informational rows
        if debit_minor == 0 and credit_minor == 0:
            continue

        # Calculate net amount in exact paise (credit > 0, debit < 0)
        if credit_minor > 0:
            signed_minor = credit_minor
            txn_type = "credit"
        else:
            signed_minor = -abs(debit_minor)
            txn_type = "debit"

        net_amount = paise_to_rupees(signed_minor)
        balance_val = paise_to_rupees(balance_minor) if balance_minor is not None else None

        # Extract UPI VPA and 12-digit UPI RRN, and normalize merchant/ref
        upi_info = extract_upi_details(desc_val)
        vpa = upi_info["vpa"]
        final_upi_ref = normalize_upi_ref(upi_info["upi_ref"] or ref_val)
        merchant = normalize_merchant_name(extract_merchant_name(desc_val, vpa))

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
                description=" ".join(desc_val.strip().split()),
                amount=net_amount,
                txn_type=txn_type,
                balance_after=balance_val,
                amount_minor=abs(signed_minor),
                balance_after_minor=balance_minor,
                row_index=len(results),
                dedupe_hash=dedupe_hash,
            )
        )

    return bank, results
