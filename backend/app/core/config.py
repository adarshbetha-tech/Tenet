import os
from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "super-secret-jwt-encryption-key-for-finsight-production-minimum-32-chars"


class Settings(BaseSettings):
    APP_NAME: str = "FinSight"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    PORT: int = 8000

    SECRET_KEY: str = INSECURE_DEFAULT_SECRET
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Defaults to SQLite for immediate local dev if PostgreSQL is not active
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "sqlite+aiosqlite:///./finsight.db",
    )
    SYNC_DATABASE_URL: str = os.getenv(
        "SYNC_DATABASE_URL",
        "sqlite:///./finsight.db",
    )
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_RECYCLE_SECONDS: int = 300
    DB_POOL_TIMEOUT_SECONDS: int = 15
    DB_CONNECT_TIMEOUT_SECONDS: float = 10.0
    DB_COMMAND_TIMEOUT_SECONDS: float = 30.0
    DB_STATEMENT_CACHE_SIZE: int = 0
    DB_SSL_VERIFY: bool = True
    DB_SSL_ROOT_CERT: str = ""

    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL: str = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
    CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

    ENABLE_LLM_CATEGORIZATION: bool = False
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "models/gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: float = 15.0
    GEMINI_MAX_OUTPUT_TOKENS: int = 1024
    AI_CHAT_RATE_LIMIT_PER_MINUTE: int = 20
    CATEGORY_AUTO_CONFIDENCE_THRESHOLD: float = 0.85
    CATEGORY_SUGGEST_CONFIDENCE_THRESHOLD: float = 0.60
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")

    # Mobile OTP Verification (Twilio Verify / Test-only Mock)
    OTP_PROVIDER: str = "twilio"
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_VERIFY_SERVICE_SID: str = ""
    OTP_LENGTH: int = 6
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_EXPIRY_SECONDS: int = 600
    OTP_DAILY_SMS_LIMIT: int = 5
    OTP_IP_HOURLY_LIMIT: int = 15
    OTP_PROVIDER_TIMEOUT_SECONDS: float = 10.0

    # Account Aggregator provider mode: sandbox (synthetic demo) | licensed_disabled (fail-closed placeholder)
    AA_PROVIDER: str = "sandbox"
    AA_BASE_URL: str = ""
    AA_CLIENT_ID: str = ""
    AA_CLIENT_SECRET: str = ""

    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        if self.ENVIRONMENT.lower() == "production":
            if not self.SECRET_KEY or self.SECRET_KEY == INSECURE_DEFAULT_SECRET or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "Production ENVIRONMENT requires an explicit SECRET_KEY (>= 32 chars) distinct from the dev fallback."
                )
            if self.OTP_PROVIDER.strip().lower() == "mock":
                raise ValueError("Mock OTP provider cannot operate when ENVIRONMENT=production.")
        return self

    model_config = SettingsConfigDict(env_file=".env", extra="allow")


settings = Settings()
