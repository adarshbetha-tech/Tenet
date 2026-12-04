import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from abc import ABC, abstractmethod
from app.services.parsers.base import ParsedRow, generate_dedupe_hash

class AccountAggregatorProvider(ABC):
    """
    Abstract interface for India's NBFC Account Aggregator (AA) framework
    (e.g., Setu, Finvu, OneMoney, Anumati).
    """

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
    Mock AA Sandbox implementation providing realistic Indian banking feeds
    without requiring live NBFC certificates or client production secrets.
    """

    def __init__(self):
        self.provider_name = "Setu / OneMoney Sandbox (Mock)"
        self.status_label = "Coming soon / Sandbox"

    async def create_consent_request(self, user_id: str, phone: str) -> Dict[str, Any]:
        consent_id = f"aa_consent_sbx_{uuid.uuid4().hex[:12]}"
        return {
            "consent_id": consent_id,
            "status": "AWAITING_OTP",
            "provider": self.provider_name,
            "label": self.status_label,
            "expires_in_hours": 720,
            "phone_masked": f"+91-{phone[:2]}******{phone[-2:]}" if len(phone) >= 10 else "+91-98******10",
            "redirect_url": f"https://sandbox.accountaggregator.mock/consent/{consent_id}",
        }

    async def fetch_financial_data(self, consent_id: str, user_id: str, account_id: str) -> List[ParsedRow]:
        now = datetime.utcnow()
        mock_records = [
            {
                "days_ago": 1,
                "merchant": "Swiggy",
                "vpa": "swiggy@icici",
                "desc": "UPI/432190881101/PAYTO/swiggy@icici",
                "amount": -549.0,
                "ref": "432190881101",
                "category": "Food & Dining",
            },
            {
                "days_ago": 2,
                "merchant": "Uber India",
                "vpa": "uber@hdfcbank",
                "desc": "UPI/432190881102/PAYTO/uber@hdfcbank",
                "amount": -320.0,
                "ref": "432190881102",
                "category": "Transport & Travel",
            },
            {
                "days_ago": 4,
                "merchant": "Reliance Jio",
                "vpa": "jio@axisbank",
                "desc": "UPI/432190881103/PAYTO/jio@axisbank",
                "amount": -749.0,
                "ref": "432190881103",
                "category": "Home & Utilities",
            },
            {
                "days_ago": 6,
                "merchant": "Salary Credit",
                "vpa": "techcorp@icici",
                "desc": "NEFT/432190881104/SALARY/CORP",
                "amount": 125000.0,
                "ref": "432190881104",
                "category": "Salary & Income",
            },
        ]

        results = []
        for item in mock_records:
            tx_date = now - timedelta(days=item["days_ago"])
            dedupe = generate_dedupe_hash(
                user_id=user_id,
                account_id=account_id,
                date=tx_date,
                amount=item["amount"],
                upi_ref=item["ref"],
                payee=item["merchant"]
            )
            results.append(
                ParsedRow(
                    date=tx_date,
                    payee_merchant=item["merchant"],
                    vpa=item["vpa"],
                    upi_ref=item["ref"],
                    description=item["desc"],
                    amount=item["amount"],
                    txn_type="credit" if item["amount"] > 0 else "debit",
                    dedupe_hash=dedupe,
                    suggested_category=item["category"],
                    confidence=0.99,
                    source="aa_mock",
                )
            )
        return results

# Singleton instance
aa_service = MockAccountAggregatorSandbox()
