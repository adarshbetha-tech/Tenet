import hashlib
import os
import secrets
from typing import Dict, Optional

from app.core.config import settings
from app.services.otp.base import (
    OTPProvider,
    OTPProviderConfigError,
    OTPProviderError,
    OTPSendResult,
    OTPVerifyResult,
)


class MockOTPProvider(OTPProvider):
    """
    In-memory OTP provider strictly for automated tests and isolated dev runs.
    Refuses operation in production environments. Never stores plaintext codes in DB.
    """

    provider_name = "mock"
    DEFAULT_TEST_CODE = "123456"

    def __init__(self, environment: Optional[str] = None) -> None:
        env = (environment if environment is not None else settings.ENVIRONMENT).strip().lower()
        if env == "production":
            raise OTPProviderConfigError("MockOTPProvider cannot operate when ENVIRONMENT=production.")
        self._active_hashes: Dict[str, str] = {}
        self.fail_on_send: bool = False
        self.fail_on_verify: bool = False
        self.send_calls: int = 0
        self.next_code: str = self.DEFAULT_TEST_CODE

    def _hash_code(self, phone_e164: str, code: str) -> str:
        return hashlib.sha256(f"{phone_e164}:{code}".encode("utf-8")).hexdigest()

    def reset(self) -> None:
        self._active_hashes.clear()
        self.fail_on_send = False
        self.fail_on_verify = False
        self.send_calls = 0
        self.next_code = self.DEFAULT_TEST_CODE

    async def send_verification(self, phone_e164: str) -> OTPSendResult:
        if self.fail_on_send or os.getenv("OTP_MOCK_FORCE_FAIL") == "1":
            raise OTPProviderError("Simulated OTP provider failure during send")
        self.send_calls += 1
        sid = f"VE_mock_{secrets.token_hex(8)}"
        self._active_hashes[phone_e164] = self._hash_code(phone_e164, self.next_code)
        return OTPSendResult(provider=self.provider_name, provider_sid=sid, status="pending")

    async def check_verification(
        self,
        phone_e164: str,
        code: str,
        provider_sid: Optional[str] = None,
    ) -> OTPVerifyResult:
        if self.fail_on_verify:
            raise OTPProviderError("Simulated OTP provider failure during verify")
        expected_hash = self._active_hashes.get(phone_e164)
        if not expected_hash:
            return OTPVerifyResult(
                provider=self.provider_name,
                approved=False,
                status="expired",
                provider_sid=provider_sid,
            )
        matches = secrets.compare_digest(expected_hash, self._hash_code(phone_e164, code))
        if matches:
            self._active_hashes.pop(phone_e164, None)
            return OTPVerifyResult(
                provider=self.provider_name,
                approved=True,
                status="approved",
                provider_sid=provider_sid,
            )
        return OTPVerifyResult(
            provider=self.provider_name,
            approved=False,
            status="pending",
            provider_sid=provider_sid,
        )
