from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Union

PAISE_FACTOR = Decimal("100")
DEFAULT_APPROVAL_THRESHOLD_MINOR = 300_000  # ₹3,000.00 = 300,000 paise


def rupees_to_paise(amount: Union[int, float, Decimal, str]) -> int:
    """
    Convert a rupee amount into exact integer minor units (paise) using Decimal
    arithmetic with ROUND_HALF_UP. Never uses binary float multiplication.
    """
    try:
        dec = amount if isinstance(amount, Decimal) else Decimal(str(amount).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid monetary amount: {amount!r}") from exc

    if not dec.is_finite():
        raise ValueError(f"Non-finite monetary amount is not allowed: {amount!r}")

    paise = (dec * PAISE_FACTOR).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise)


def paise_to_rupees_decimal(amount_minor: int | None) -> Decimal:
    """Convert integer paise to exact Decimal rupees quantized to 2 decimal places."""
    if amount_minor is None:
        return Decimal("0.00")
    return (Decimal(int(amount_minor)) / PAISE_FACTOR).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def paise_to_rupees(amount_minor: int | None) -> float:
    """Convert integer paise to 2-decimal rupee value for JSON display serialization."""
    return float(paise_to_rupees_decimal(amount_minor))


def apply_bps(amount_minor: int, bps: int) -> int:
    """
    Compute exact tax/percentage share from minor units and basis points
    (e.g. 18% GST = 1800 bps) using Decimal with ROUND_HALF_UP.
    """
    val = (Decimal(int(amount_minor)) * Decimal(int(bps))) / Decimal("10000")
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
