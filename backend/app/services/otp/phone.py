import re

_NON_DIGIT_RE = re.compile(r"[^\d+]")
_INDIAN_MOBILE_E164_RE = re.compile(r"^\+91([6-9]\d{9})$")


def normalize_indian_phone(raw_phone: str) -> str:
    """
    Normalize Indian mobile numbers into strict E.164 '+91XXXXXXXXXX' format.
    Accepts '+91XXXXXXXXXX', '91XXXXXXXXXX', '0XXXXXXXXXX', or 'XXXXXXXXXX'
    with spaces, hyphens, or parentheses. Rejects non-Indian or invalid prefixes.
    """
    if not raw_phone or not isinstance(raw_phone, str):
        raise ValueError("Mobile number is required")

    cleaned = re.sub(r"[\s\-().]", "", raw_phone.strip())
    if _NON_DIGIT_RE.sub("", cleaned) != cleaned:
        raise ValueError("Mobile number contains invalid characters")

    if cleaned.startswith("+"):
        if not _INDIAN_MOBILE_E164_RE.match(cleaned):
            raise ValueError("Enter a valid 10-digit Indian mobile number (+91)")
        return cleaned

    digits = re.sub(r"\D", "", cleaned)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    elif len(digits) != 10:
        raise ValueError("Enter a valid 10-digit Indian mobile number (+91)")

    candidate = f"+91{digits}"
    if not _INDIAN_MOBILE_E164_RE.match(candidate):
        raise ValueError("Indian mobile numbers must start with digits 6–9")
    return candidate


def mask_phone(phone_e164: str) -> str:
    """Return a masked E.164 display string such as '+91******3210' safe for logs & responses."""
    if not phone_e164 or len(phone_e164) < 6:
        return "***"
    return f"{phone_e164[:3]}******{phone_e164[-4:]}"


def validate_otp_code(code: str, expected_length: int = 6) -> str:
    """Validate strictly numeric OTP code of expected length without logging it."""
    if not code or not isinstance(code, str):
        raise ValueError(f"OTP must be a {expected_length}-digit numeric code")
    stripped = code.strip()
    if not stripped.isdigit() or len(stripped) != expected_length:
        raise ValueError(f"OTP must be exactly {expected_length} digits")
    return stripped
