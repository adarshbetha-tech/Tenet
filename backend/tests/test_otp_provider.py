import asyncio
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from twilio.base.exceptions import TwilioException, TwilioRestException

from app.core.config import Settings
from app.services.otp import (
    MockOTPProvider,
    OTPProviderConfigError,
    OTPProviderError,
    TwilioOTPProvider,
    get_otp_provider,
    mask_phone,
    normalize_indian_phone,
    validate_otp_code,
)


def test_indian_phone_normalization_and_validation():
    assert normalize_indian_phone("9876543210") == "+919876543210"
    assert normalize_indian_phone("09876543210") == "+919876543210"
    assert normalize_indian_phone("+91-98765 43210") == "+919876543210"
    assert normalize_indian_phone("919876543210") == "+919876543210"
    assert mask_phone("+919876543210") == "+91******3210"

    for invalid in ["", "12345", "+14155551234", "+911234567890", "+9198765432101", "98765abcde"]:
        with pytest.raises(ValueError):
            normalize_indian_phone(invalid)


def test_otp_code_validation():
    assert validate_otp_code(" 123456 ") == "123456"
    for bad in ["", "12345", "1234567", "12ab56", "abcdef"]:
        with pytest.raises(ValueError):
            validate_otp_code(bad)


def test_mock_provider_blocked_in_production():
    with pytest.raises(OTPProviderConfigError):
        MockOTPProvider(environment="production")

    with pytest.raises(ValueError, match="Mock OTP provider cannot operate"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a-very-long-production-secret-key-at-least-32-chars",
            OTP_PROVIDER="mock",
        )

    cfg = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        SECRET_KEY="a-very-long-production-secret-key-at-least-32-chars",
        OTP_PROVIDER="twilio",
        TWILIO_ACCOUNT_SID="",
        TWILIO_AUTH_TOKEN="",
        TWILIO_VERIFY_SERVICE_SID="",
    )
    # Missing Twilio creds must fail explicitly on provider construction
    with pytest.raises(OTPProviderConfigError):
        get_otp_provider(cfg)

    cfg_placeholder = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        SECRET_KEY="a-very-long-production-secret-key-at-least-32-chars",
        OTP_PROVIDER="twilio",
        TWILIO_ACCOUNT_SID="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        TWILIO_AUTH_TOKEN="placeholder",
        TWILIO_VERIFY_SERVICE_SID="VAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    )
    with pytest.raises(OTPProviderConfigError):
        get_otp_provider(cfg_placeholder)


@pytest.mark.asyncio
async def test_mock_otp_provider_flow_and_failures():
    provider = MockOTPProvider(environment="development")
    sent = await provider.send_verification("+919876543210")
    assert sent.provider == "mock"
    assert sent.status == "pending"

    wrong = await provider.check_verification("+919876543210", "000000", sent.provider_sid)
    assert wrong.approved is False

    right = await provider.check_verification("+919876543210", MockOTPProvider.DEFAULT_TEST_CODE, sent.provider_sid)
    assert right.approved is True
    assert right.status == "approved"

    # Reusing already-approved code must fail
    replay = await provider.check_verification("+919876543210", MockOTPProvider.DEFAULT_TEST_CODE, sent.provider_sid)
    assert replay.approved is False

    provider.fail_on_send = True
    with pytest.raises(OTPProviderError):
        await provider.send_verification("+919876543210")


@pytest.mark.asyncio
async def test_twilio_provider_sdk_off_event_loop_and_error_handling():
    provider = TwilioOTPProvider(
        account_sid="AC_TEST_SYNTHETIC_ACCOUNT_SID",
        auth_token="synthetic-test-auth-token",
        verify_service_sid="VA_TEST_SYNTHETIC_VERIFY_SERVICE",
        timeout_seconds=0.3,
    )

    mock_service = MagicMock()
    mock_service.verifications.create.return_value = SimpleNamespace(sid="VE999", status="pending")
    mock_service.verification_checks.create.return_value = SimpleNamespace(sid="VC999", status="approved")
    provider._client = MagicMock()
    provider._client.verify.v2.services.return_value = mock_service

    res_send = await provider.send_verification("+919876543210")
    assert res_send.provider == "twilio"
    assert res_send.provider_sid == "VE999"

    res_check = await provider.check_verification("+919876543210", "654321")
    assert res_check.approved is True

    # Simulate blocking slow SDK call -> timeout without wedging event loop
    def slow_send(**kwargs):
        time.sleep(2.0)
        return SimpleNamespace(sid="VE_slow", status="pending")

    mock_service.verifications.create.side_effect = slow_send
    with pytest.raises(OTPProviderError, match="timed out"):
        await provider.send_verification("+919876543210")

    # Simulate Twilio REST rejection
    mock_service.verifications.create.side_effect = TwilioRestException(status=429, uri="/v2/Verifications", code=60203)
    with pytest.raises(OTPProviderError, match="rejected"):
        await provider.send_verification("+919876543210")

    # Simulate Twilio network failure & 404 expired verification check
    mock_service.verification_checks.create.side_effect = TwilioRestException(status=404, uri="/v2/VerificationCheck")
    expired = await provider.check_verification("+919876543210", "654321")
    assert expired.approved is False
    assert expired.status == "expired"

    mock_service.verification_checks.create.side_effect = TwilioException("connection drop")
    with pytest.raises(OTPProviderError):
        await provider.check_verification("+919876543210", "654321")

    # Simulate Twilio Trial unverified recipient (21608) -> clear non-leaking 400 error
    from app.services.otp.challenge_service import _dispatch_error_http_exception

    mock_service.verifications.create.side_effect = TwilioRestException(status=403, uri="/v2/Verifications", code=21608)
    with pytest.raises(OTPProviderError) as exc_info:
        await provider.send_verification("+919876543210")
    assert exc_info.value.provider_code == 21608
    http_exc = _dispatch_error_http_exception(exc_info.value)
    assert http_exc.status_code == 400
    assert "Twilio-verified" in http_exc.detail
