from typing import Optional

from app.core.config import Settings, settings
from app.services.otp.base import (
    OTPProvider,
    OTPProviderConfigError,
    OTPProviderError,
    OTPSendResult,
    OTPVerifyResult,
)
from app.services.otp.mock_provider import MockOTPProvider
from app.services.otp.phone import mask_phone, normalize_indian_phone, validate_otp_code
from app.services.otp.twilio_provider import TwilioOTPProvider

_mock_singleton: Optional[MockOTPProvider] = None


def get_mock_otp_provider() -> MockOTPProvider:
    global _mock_singleton
    if settings.ENVIRONMENT.strip().lower() == "production":
        raise OTPProviderConfigError("MockOTPProvider is forbidden in production.")
    if _mock_singleton is None:
        _mock_singleton = MockOTPProvider(environment=settings.ENVIRONMENT)
    return _mock_singleton


def get_otp_provider(cfg: Optional[Settings] = None) -> OTPProvider:
    active_cfg = cfg or settings
    provider_name = active_cfg.OTP_PROVIDER.strip().lower()
    if provider_name == "mock":
        if active_cfg.ENVIRONMENT.strip().lower() == "production":
            raise OTPProviderConfigError("Mock OTP provider cannot run in production.")
        return get_mock_otp_provider()
    if provider_name == "twilio":
        return TwilioOTPProvider(
            account_sid=active_cfg.TWILIO_ACCOUNT_SID,
            auth_token=active_cfg.TWILIO_AUTH_TOKEN,
            verify_service_sid=active_cfg.TWILIO_VERIFY_SERVICE_SID,
            timeout_seconds=active_cfg.OTP_PROVIDER_TIMEOUT_SECONDS,
        )
    raise OTPProviderConfigError(f"Unsupported OTP_PROVIDER '{active_cfg.OTP_PROVIDER}'")


__all__ = [
    "OTPProvider",
    "OTPProviderError",
    "OTPProviderConfigError",
    "OTPSendResult",
    "OTPVerifyResult",
    "TwilioOTPProvider",
    "MockOTPProvider",
    "get_otp_provider",
    "get_mock_otp_provider",
    "normalize_indian_phone",
    "mask_phone",
    "validate_otp_code",
]
