from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from typing import Protocol

ALLOWED_ACCOUNT_TYPES = (
    "savings",
    "current",
    "salary",
    "joint",
    "fixed_deposit",
    "recurring_deposit",
    # Preserved legacy/internal types for backward test/API compatibility
    "credit_card",
    "wallet",
    "cash",
)

ONBOARDING_ACCOUNT_TYPES = (
    "savings",
    "current",
    "salary",
    "joint",
    "fixed_deposit",
    "recurring_deposit",
)

ALLOWED_OWNERSHIP_TYPES = ("personal", "family", "joint")


@dataclass(frozen=True)
class InstitutionMetadata:
    code: str
    name: str
    ifsc_prefix: str
    supports_account_discovery: bool
    supports_statement_import: bool
    supported_account_types: tuple[str, ...]
    integration_mode: str  # "aa_sandbox" | "statement_import" | "manual"


@dataclass(frozen=True)
class DiscoveredBankAccount:
    institution_code: str
    bank_name: str
    account_name: str
    account_number_mask: str
    suggested_account_type: str
    supports_auto_classification: bool
    available_balance_minor: int
    posted_balance_minor: int
    currency: str
    integration_provider: str
    external_account_ref: str
    retrieved_at: datetime


class BankingIntegrationProvider(Protocol):
    """Adapter contract for future Open Banking / Account Aggregator (AA) integrations."""

    def list_institutions(self) -> list[InstitutionMetadata]:
        ...

    def discover_accounts(
        self,
        *,
        institution_code: str,
        account_hint: str,
        account_type: str | None = None,
        opening_balance_minor: int = 0,
    ) -> list[DiscoveredBankAccount]:
        ...


INSTITUTIONS: tuple[InstitutionMetadata, ...] = (
    InstitutionMetadata(
        code="HDFC",
        name="HDFC Bank",
        ifsc_prefix="HDFC0",
        supports_account_discovery=True,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="aa_sandbox",
    ),
    InstitutionMetadata(
        code="ICICI",
        name="ICICI Bank",
        ifsc_prefix="ICIC0",
        supports_account_discovery=True,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="aa_sandbox",
    ),
    InstitutionMetadata(
        code="SBI",
        name="State Bank of India",
        ifsc_prefix="SBIN0",
        supports_account_discovery=True,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="aa_sandbox",
    ),
    InstitutionMetadata(
        code="AXIS",
        name="Axis Bank",
        ifsc_prefix="UTIB0",
        supports_account_discovery=True,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="aa_sandbox",
    ),
    InstitutionMetadata(
        code="KOTAK",
        name="Kotak Mahindra Bank",
        ifsc_prefix="KKBK0",
        supports_account_discovery=False,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="statement_import",
    ),
    InstitutionMetadata(
        code="INDIAN",
        name="Indian Bank",
        ifsc_prefix="IDIB0",
        supports_account_discovery=False,
        supports_statement_import=True,
        supported_account_types=ONBOARDING_ACCOUNT_TYPES,
        integration_mode="statement_import",
    ),
)

_INSTITUTIONS_BY_CODE = {inst.code: inst for inst in INSTITUTIONS}


def normalize_account_type(raw: str | None) -> str:
    val = (raw or "savings").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "fd": "fixed_deposit",
        "fixed": "fixed_deposit",
        "rd": "recurring_deposit",
        "recurring": "recurring_deposit",
        "savings_account": "savings",
        "current_account": "current",
        "salary_account": "salary",
        "joint_account": "joint",
    }
    normalized = aliases.get(val, val)
    if normalized not in ALLOWED_ACCOUNT_TYPES:
        raise ValueError(
            f"Unsupported account_type '{raw}'. Must be one of: {', '.join(ONBOARDING_ACCOUNT_TYPES)}."
        )
    return normalized


def normalize_ownership_type(raw: str | None) -> str:
    val = (raw or "personal").strip().lower()
    if val not in ALLOWED_OWNERSHIP_TYPES:
        raise ValueError(
            f"Unsupported ownership_type '{raw}'. Must be one of: {', '.join(ALLOWED_OWNERSHIP_TYPES)}."
        )
    return val


class SandboxAccountAggregatorProvider:
    """
    Simulated Account Aggregator & institution metadata adapter.
    Never connects live bank feeds or real payment rails, and never infers
    account type or ownership classification from a user's phone number alone.
    """

    def list_institutions(self) -> list[InstitutionMetadata]:
        return list(INSTITUTIONS)

    def get_institution(self, institution_code: str) -> InstitutionMetadata | None:
        return _INSTITUTIONS_BY_CODE.get((institution_code or "").strip().upper())

    def discover_accounts(
        self,
        *,
        institution_code: str,
        account_hint: str,
        account_type: str | None = None,
        opening_balance_minor: int = 0,
    ) -> list[DiscoveredBankAccount]:
        inst = self.get_institution(institution_code)
        if not inst:
            raise ValueError(f"Unsupported institution_code '{institution_code}'.")

        digits = "".join(ch for ch in (account_hint or "") if ch.isdigit())
        last4 = digits[-4:] if len(digits) >= 4 else (digits.zfill(4) if digits else "0000")
        mask = f"XX{last4}"

        # Never infer classification from phone number; require explicit user choice when bank doesn't expose it.
        resolved_type = normalize_account_type(account_type) if account_type else "savings"
        digest = hashlib.sha256(f"{inst.code}:{mask}:{resolved_type}".encode("utf-8")).hexdigest()[:12]

        label_map = {
            "savings": "Savings Account",
            "current": "Current Account",
            "salary": "Salary Account",
            "joint": "Joint Account",
            "fixed_deposit": "Fixed Deposit",
            "recurring_deposit": "Recurring Deposit",
        }
        acc_label = f"{inst.name} {label_map.get(resolved_type, resolved_type.title())}"

        return [
            DiscoveredBankAccount(
                institution_code=inst.code,
                bank_name=inst.name,
                account_name=acc_label,
                account_number_mask=mask,
                suggested_account_type=resolved_type,
                supports_auto_classification=inst.supports_account_discovery and account_type is not None,
                available_balance_minor=max(0, int(opening_balance_minor)),
                posted_balance_minor=max(0, int(opening_balance_minor)),
                currency="INR",
                integration_provider=inst.integration_mode,
                external_account_ref=f"aa:{inst.code.lower()}:{digest}",
                retrieved_at=datetime.now(timezone.utc),
            )
        ]


def get_banking_provider() -> BankingIntegrationProvider:
    return SandboxAccountAggregatorProvider()
