from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.money import rupees_to_paise
from app.services.parsers.base import ParsedRow, generate_dedupe_hash

SUPPORTED_INDIAN_BANKS: List[Dict[str, Any]] = [
    {"id": "sbi", "name": "State Bank of India", "short_name": "SBI", "ifsc_prefix": "SBIN", "aa_fip_id": "SBI-FIP"},
    {"id": "hdfc", "name": "HDFC Bank", "short_name": "HDFC", "ifsc_prefix": "HDFC", "aa_fip_id": "HDFC-FIP"},
    {"id": "icici", "name": "ICICI Bank", "short_name": "ICICI", "ifsc_prefix": "ICIC", "aa_fip_id": "ICICI-FIP"},
    {"id": "axis", "name": "Axis Bank", "short_name": "Axis", "ifsc_prefix": "UTIB", "aa_fip_id": "AXIS-FIP"},
    {"id": "kotak", "name": "Kotak Mahindra Bank", "short_name": "Kotak", "ifsc_prefix": "KKBK", "aa_fip_id": "KOTAK-FIP"},
    {"id": "indian_bank", "name": "Indian Bank", "short_name": "Indian Bank", "ifsc_prefix": "IDIB", "aa_fip_id": "IDIB-FIP"},
    {"id": "canara", "name": "Canara Bank", "short_name": "Canara", "ifsc_prefix": "CNRB", "aa_fip_id": "CANARA-FIP"},
    {"id": "pnb", "name": "Punjab National Bank", "short_name": "PNB", "ifsc_prefix": "PUNB", "aa_fip_id": "PNB-FIP"},
    {"id": "other", "name": "Other Bank", "short_name": "Other", "ifsc_prefix": "", "aa_fip_id": "OTHER-FIP"},
]

WORKSPACE_ACCOUNT_TYPES: Dict[str, List[Dict[str, str]]] = {
    "personal": [
        {"value": "savings", "label": "Savings Account", "backend_enum": "savings"},
        {"value": "salary", "label": "Salary Account", "backend_enum": "salary"},
        {"value": "current", "label": "Current Account", "backend_enum": "current"},
        {"value": "other", "label": "Other Supported Account", "backend_enum": "other"},
    ],
    "parent": [
        {"value": "savings", "label": "Savings Account", "backend_enum": "savings"},
        {"value": "minor_savings", "label": "Minor Savings Account", "backend_enum": "minor_savings"},
        {"value": "authorized_linked", "label": "Authorized Linked Account", "backend_enum": "authorized_linked"},
    ],
    "minor": [
        {"value": "minor_savings", "label": "Minor Savings Account", "backend_enum": "minor_savings"},
        {"value": "savings", "label": "Savings Account", "backend_enum": "savings"},
        {"value": "authorized_linked", "label": "Authorized Linked Account", "backend_enum": "authorized_linked"},
    ],
    "business": [
        {"value": "current", "label": "Current Account", "backend_enum": "current"},
        {"value": "business_savings", "label": "Business Savings Account", "backend_enum": "business_savings"},
        {"value": "other", "label": "Other Supported Business Account", "backend_enum": "other"},
    ],
}

ALL_VALID_ACCOUNT_TYPES = {
    "savings",
    "salary",
    "current",
    "wallet",
    "credit_card",
    "cash",
    "minor_savings",
    "authorized_linked",
    "business_savings",
    "joint",
    "fixed_deposit",
    "recurring_deposit",
    "other",
}


def get_bank_catalog() -> Dict[str, Any]:
    return {
        "banks": SUPPORTED_INDIAN_BANKS,
        "account_types_by_workspace": WORKSPACE_ACCOUNT_TYPES,
    }


def mask_account_number(raw: Optional[str], fallback_suffix: str = "1001") -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) >= 4:
        return f"XX{digits[-4:]}"
    cleaned = (raw or "").strip().upper()
    if cleaned.startswith("XX") and len(cleaned) >= 4:
        return cleaned[:16]
    return f"XX{fallback_suffix[-4:]}"


class AccountAggregatorProvider(ABC):
    """
    Abstract interface for India's NBFC Account Aggregator (AA) framework
    (e.g., Setu, Finvu, OneMoney, Anumati).
    """

    @abstractmethod
    async def discover_accounts(
        self,
        *,
        user_id: str,
        bank_name: str,
        account_type: str,
        workspace_type: str,
    ) -> List[Dict[str, Any]]:
        """Discover eligible masked accounts from the FIP/AA provider."""
        pass

    @abstractmethod
    async def create_consent_request(self, user_id: str, phone: str) -> Dict[str, Any]:
        """Initiates consent handle with the Account Aggregator"""
        pass

    @abstractmethod
    async def fetch_financial_data(self, consent_id: str, user_id: str, account_id: str) -> List[ParsedRow]:
        """Fetches normalized FIU transaction data for the approved consent"""
        pass


class MockAccountAggregatorSandbox(AccountAggregatorProvider):
    """
    Clearly labeled AA Sandbox provider supplying deterministic Indian demonstration feeds
    for hackathon verification without claiming live bank connectivity.
    """

    def __init__(self):
        self.provider_name = "FinSight AA Sandbox (Simulated)"
        self.status_label = "Simulated Sandbox Connection"

    async def discover_accounts(
        self,
        *,
        user_id: str,
        bank_name: str,
        account_type: str,
        workspace_type: str,
    ) -> List[Dict[str, Any]]:
        seed_src = f"{user_id}:{bank_name}:{workspace_type}:{account_type}"
        digest = hashlib.sha256(seed_src.encode("utf-8")).hexdigest()
        suffix_primary = str(1000 + (int(digest[:4], 16) % 8999))
        suffix_secondary = str(1000 + (int(digest[4:8], 16) % 8999))
        if suffix_secondary == suffix_primary:
            suffix_secondary = str(int(suffix_primary) + 1)[-4:]

        bank_meta = next(
            (b for b in SUPPORTED_INDIAN_BANKS if b["name"].lower() == bank_name.strip().lower() or b["id"] == bank_name.strip().lower()),
            None,
        )
        canonical_bank = bank_meta["name"] if bank_meta else bank_name.strip()
        ifsc_prefix = bank_meta["ifsc_prefix"] if bank_meta and bank_meta["ifsc_prefix"] else "BANK"

        secondary_type = (
            "business_savings"
            if workspace_type == "business" and account_type == "current"
            else ("salary" if workspace_type == "personal" and account_type == "savings" else "savings")
        )
        return [
            {
                "account_ref": f"aa_sbx_{digest[:10]}_1",
                "bank_name": canonical_bank,
                "account_type": account_type,
                "masked_number": f"XX{suffix_primary}",
                "ifsc_code": f"{ifsc_prefix}0000412",
                "fip_id": bank_meta["aa_fip_id"] if bank_meta else "SANDBOX-FIP",
                "is_simulated": True,
                "provider_label": self.status_label,
            },
            {
                "account_ref": f"aa_sbx_{digest[:10]}_2",
                "bank_name": canonical_bank,
                "account_type": secondary_type,
                "masked_number": f"XX{suffix_secondary}",
                "ifsc_code": f"{ifsc_prefix}0000819",
                "fip_id": bank_meta["aa_fip_id"] if bank_meta else "SANDBOX-FIP",
                "is_simulated": True,
                "provider_label": self.status_label,
            },
        ]

    async def create_consent_request(self, user_id: str, phone: str) -> Dict[str, Any]:
        consent_id = f"aa_consent_sbx_{uuid.uuid4().hex[:12]}"
        digits = "".join(ch for ch in (phone or "") if ch.isdigit())
        masked = f"+91-{digits[-10:-8]}******{digits[-2:]}" if len(digits) >= 10 else "+91-98******10"
        return {
            "consent_id": consent_id,
            "status": "pending",
            "provider": self.provider_name,
            "label": self.status_label,
            "is_simulated": True,
            "expires_in_hours": 720,
            "phone_masked": masked,
            "redirect_url": f"/onboarding?aa_consent={consent_id}",
        }

    async def fetch_financial_data(self, consent_id: str, user_id: str, account_id: str) -> List[ParsedRow]:
        rows, _ = await self.fetch_account_dataset(
            consent_id=consent_id,
            user_id=user_id,
            account_id=account_id,
            bank_name="HDFC Bank",
            account_type="savings",
            workspace_type="personal",
        )
        return rows

    async def fetch_account_dataset(
        self,
        *,
        consent_id: str,
        user_id: str,
        account_id: str,
        bank_name: str,
        account_type: str,
        workspace_type: str,
        selected_account_ref: Optional[str] = None,
    ) -> tuple[List[ParsedRow], int]:
        """
        Return deterministic simulated transactions scoped to workspace_type, bank_name,
        and account_type alongside a deterministic opening reserve balance in minor units.
        """
        now = datetime.now(timezone.utc).replace(hour=13, minute=30, second=0, microsecond=0)
        ref_seed = hashlib.sha256(f"{bank_name}:{account_type}:{selected_account_ref or account_id}".encode("utf-8")).hexdigest()[:6].upper()

        if workspace_type == "business":
            opening_balance_minor = rupees_to_paise(185000)
            template = [
                (22, "Kaveri Wholesale Client", "kaveri@icici", f"AA{ref_seed}B01", "NEFT/B2B Invoice Settlement", 64500.0, "Business Sales"),
                (18, "BESCOM Commercial Supply", "bescom@sbi", f"AA{ref_seed}B02", "UPI/BESCOM Commercial Power", -4850.0, "Bills & Utilities"),
                (15, "Metro Cash & Carry", "metrocc@hdfc", f"AA{ref_seed}B03", "NEFT/Inventory Restock", -18200.0, "Shopping & E-Commerce"),
                (11, "FreshBite Counter Settlement", "freshbite@axis", f"AA{ref_seed}B04", "UPI/Retail POS Batch", 29400.0, "Business Sales"),
                (8, "Airtel Business Fiber", "airtelbiz@icici", f"AA{ref_seed}B05", "UPI/Airtel Lease Line", -1999.0, "Bills & Utilities"),
                (5, "Zoho Books India", "zoho@hdfc", f"AA{ref_seed}B06", "UPI/Accounting SaaS Subscription", -1499.0, "Entertainment & OTT"),
                (3, "Hotel Shanti Sagar", "shantisagar@okicici", f"AA{ref_seed}B07", "IMPS/Bulk Supply Payment", 38500.0, "Business Sales"),
                (1, "Delhivery Freight", "delhivery@axis", f"AA{ref_seed}B08", "UPI/Courier & Logistics", -2650.0, "Transport & Travel"),
            ]
        elif workspace_type == "minor":
            opening_balance_minor = rupees_to_paise(2500)
            template = [
                (18, "Parent Allowance Credit", "parent@icici", f"AA{ref_seed}M01", "UPI/Monthly Pocket Allowance", 3500.0, "Salary & Income"),
                (14, "Sapna Book House", "sapna@sbi", f"AA{ref_seed}M02", "UPI/School Textbooks & Notes", -480.0, "Education"),
                (10, "Namma Metro Student", "metro@sbi", f"AA{ref_seed}M03", "UPI/Metro Card Topup", -300.0, "Transport & Travel"),
                (7, "Corner Cafe Snacks", "cafe@hdfc", f"AA{ref_seed}M04", "UPI/After-school snacks", -220.0, "Food & Dining"),
                (3, "School Science Kit", "edukit@axis", f"AA{ref_seed}M05", "UPI/Robotics Component Pack", -650.0, "Education"),
            ]
        else:
            opening_balance_minor = rupees_to_paise(95000 if workspace_type == "personal" else 140000)
            template = [
                (28, "Tech Corp India Payroll", "payroll@hdfc", f"AA{ref_seed}P01", "NEFT/MONTHLY SALARY CREDIT", 132000.0, "Salary & Income"),
                (25, "House Landlord", "landlord@icici", f"AA{ref_seed}P02", "UPI/Monthly Apartment Rent", -24000.0, "Housing & Rent"),
                (21, "Netflix India", "netflix@citi", f"AA{ref_seed}P03", "UPI/NETFLIX AUTO-PAY SUBSCRIPTION", -649.0, "Entertainment & OTT"),
                (18, "Jio Fiber Broadband", "jio@axis", f"AA{ref_seed}P04", "UPI/JIOFIBER MONTHLY BILL", -799.0, "Bills & Utilities"),
                (15, "BigBasket Groceries", "bigbasket@icici", f"AA{ref_seed}P05", "UPI/BIGBASKET HOUSEHOLD ORDER", -1850.0, "Groceries"),
                (12, "Swiggy Instamart", "swiggy@icici", f"AA{ref_seed}P06", "UPI/SWIGGY DINING ORDER", -540.0, "Food & Dining"),
                (9, "IndianOil Fuel Station", "iocl@sbi", f"AA{ref_seed}P07", "UPI/PETROL FUEL REFILL", -2100.0, "Transport & Travel"),
                (6, "Apollo Pharmacy", "apollo@hdfc", f"AA{ref_seed}P08", "UPI/APOLLO PHARMACY HEALTH", -890.0, "Healthcare"),
                (4, "Uber Rides India", "uber@axis", f"AA{ref_seed}P09", "UPI/CAB COMMUTE", -360.0, "Transport & Travel"),
                (2, "Amazon Retail India", "amazon@apl", f"AA{ref_seed}P10", "UPI/AMAZON ELECTRONICS STORE", -2499.0, "Shopping & E-Commerce"),
            ]

        # Ensure subtle differentiation across bank names/account types deterministically without random noise
        bank_bonus = 100.0 if "icici" in bank_name.lower() else (50.0 if "axis" in bank_name.lower() else 0.0)
        results: List[ParsedRow] = []
        for days_ago, merchant, vpa, upi_ref, desc, amount, category in template:
            tx_date = now - timedelta(days=days_ago)
            adj_amt = amount + (bank_bonus if amount > 0 else 0.0)
            dedupe = generate_dedupe_hash(
                user_id=user_id,
                account_id=account_id,
                date=tx_date.replace(tzinfo=None),
                amount=adj_amt,
                upi_ref=upi_ref,
                payee=merchant,
            )
            results.append(
                ParsedRow(
                    date=tx_date,
                    payee_merchant=merchant,
                    vpa=vpa,
                    upi_ref=upi_ref,
                    description=f"[{bank_name} Sandbox] {desc}",
                    amount=adj_amt,
                    txn_type="credit" if adj_amt >= 0 else "debit",
                    dedupe_hash=dedupe,
                    suggested_category=category,
                    confidence=0.96,
                    source="aa_sandbox",
                )
            )
        return results, opening_balance_minor


class DisabledLicensedAccountAggregator:
    """Fail-closed placeholder for a licensed RBI Account Aggregator TSP integration."""

    provider_name = "licensed_disabled"

    def provider_info(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "mode": "disabled",
            "synthetic_demo": False,
            "message": "Licensed AA provider is disabled. Set AA_PROVIDER=sandbox for synthetic demo flows.",
        }

    def discover_accounts(self, *args, **kwargs):
        raise RuntimeError("Licensed Account Aggregator provider is disabled in this environment.")

    def fetch_consent_transactions(self, *args, **kwargs):
        raise RuntimeError("Licensed Account Aggregator provider is disabled in this environment.")


def get_aa_provider():
    if settings.AA_PROVIDER.strip().lower() == "licensed_disabled":
        return DisabledLicensedAccountAggregator()
    return aa_service


aa_service = MockAccountAggregatorSandbox()
