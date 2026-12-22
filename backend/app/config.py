from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "GatePool"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    SUPABASE_URL: str
    DATABASE_URL: str = ""
    CART_SEARCH_LIMIT: int = 100000
    CAMPUS_POLL_SECONDS: float = 2
    SUPABASE_PUBLISHABLE_KEY: str

    REDIS_URL: str = "redis://localhost:6379/0"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    DELIVERY_MAX_ACTIVE_ASSIGNMENTS: int = 2
    DEFAULT_DELIVERY_FEE: float = 60.0
    DEFAULT_DELIVERY_ALLOCATION_METHOD: str = "proportional"
    PLATFORM_FEE: float = 5.0
    GST_RATE: float = 0.05
    PARCEL_OTP_TTL_MINUTES: int = 120
    PARCEL_OTP_MAX_ATTEMPTS: int = 5
    LOCATION_UPDATE_MIN_INTERVAL_SECONDS: int = 5
    ADMIN_USER_IDS: str = ""

    PAYMENT_DEADLINE_MINUTES: int = 15
    PAYMENT_WEBHOOK_SECRET: str = "gatepool-dev-webhook-secret"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
