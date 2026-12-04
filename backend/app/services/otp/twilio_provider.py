import asyncio
from typing import Optional
from twilio.base.exceptions import TwilioException, TwilioRestException
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from app.services.otp.base import (
    OTPProvider,
    OTPProviderConfigError,
    OTPProviderError,
    OTPSendResult,
    OTPVerifyResult,
)
from app.services.otp.phone import mask_phone


class TwilioOTPProvider(OTPProvider):
    """Twilio Verify SMS OTP provider running SDK I/O off the FastAPI event loop."""

    provider_name = "twilio"

    def __init__(
        self,
        account_sid: str,
        auth_token: str,
        verify_service_sid: str,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not account_sid or not auth_token or not verify_service_sid:
            raise OTPProviderConfigError(
                "Twilio Verify requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_VERIFY_SERVICE_SID."
            )
        if account_sid.startswith("ACxxxx") or verify_service_sid.startswith("VAxxxx"):
            raise OTPProviderConfigError("Twilio Verify is configured with placeholder credentials.")

        self.account_sid = account_sid
        self.verify_service_sid = verify_service_sid
        self.timeout_seconds = timeout_seconds
        self._http_client = TwilioHttpClient(timeout=timeout_seconds)
        self._client = Client(account_sid, auth_token, http_client=self._http_client)

    def _send_sync(self, phone_e164: str) -> OTPSendResult:
        verification = self._client.verify.v2.services(self.verify_service_sid).verifications.create(
            to=phone_e164,
            channel="sms",
        )
        return OTPSendResult(
            provider=self.provider_name,
            provider_sid=verification.sid or "",
            status=verification.status or "pending",
        )

    def _check_sync(self, phone_e164: str, code: str) -> OTPVerifyResult:
        check = self._client.verify.v2.services(self.verify_service_sid).verification_checks.create(
            to=phone_e164,
            code=code,
        )
        approved = str(check.status or "").lower() == "approved"
        return OTPVerifyResult(
            provider=self.provider_name,
            approved=approved,
            status=str(check.status or "pending"),
            provider_sid=getattr(check, "sid", None),
        )

    async def send_verification(self, phone_e164: str) -> OTPSendResult:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._send_sync, phone_e164),
                timeout=self.timeout_seconds + 1.0,
            )
        except asyncio.TimeoutError as exc:
            raise OTPProviderError(
                f"OTP delivery timed out for {mask_phone(phone_e164)}"
            ) from exc
        except TwilioRestException as exc:
            raise OTPProviderError(
                f"OTP provider rejected request (status={exc.status}, code={exc.code})"
            ) from exc
        except TwilioException as exc:
            raise OTPProviderError("OTP provider transport failure during SMS delivery") from exc

    async def check_verification(
        self,
        phone_e164: str,
        code: str,
        provider_sid: Optional[str] = None,
    ) -> OTPVerifyResult:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._check_sync, phone_e164, code),
                timeout=self.timeout_seconds + 1.0,
            )
        except asyncio.TimeoutError as exc:
            raise OTPProviderError(
                f"OTP verification timed out for {mask_phone(phone_e164)}"
            ) from exc
        except TwilioRestException as exc:
            # Twilio Verify returns 404 when verification has expired or been consumed
            if exc.status == 404:
                return OTPVerifyResult(provider=self.provider_name, approved=False, status="expired")
            raise OTPProviderError(
                f"OTP verification provider error (status={exc.status}, code={exc.code})"
            ) from exc
        except TwilioException as exc:
            raise OTPProviderError("OTP provider transport failure during verification") from exc
