from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


class OTPProviderConfigError(RuntimeError):
    """Raised when the configured OTP provider lacks valid credentials or is disallowed."""


class OTPProviderError(RuntimeError):
    """Raised when upstream OTP delivery or verification fails cleanly."""

    def __init__(
        self,
        message: str,
        *,
        provider_code: Optional[int] = None,
        http_status: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.provider_code = provider_code
        self.http_status = http_status


@dataclass(frozen=True)
class OTPSendResult:
    provider: str
    provider_sid: str
    status: str


@dataclass(frozen=True)
class OTPVerifyResult:
    provider: str
    approved: bool
    status: str
    provider_sid: Optional[str] = None


class OTPProvider(ABC):
    """Interchangeable provider abstraction for OTP delivery and verification."""

    provider_name: str

    @abstractmethod
    async def send_verification(self, phone_e164: str) -> OTPSendResult:
        """Initiate SMS OTP verification to an E.164 phone number without blocking event loop."""

    @abstractmethod
    async def check_verification(
        self,
        phone_e164: str,
        code: str,
        provider_sid: Optional[str] = None,
    ) -> OTPVerifyResult:
        """Verify an OTP code for the given phone number without blocking event loop."""
