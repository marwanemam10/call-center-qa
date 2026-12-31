from functools import lru_cache

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Development/test defaults are convenient locally but must never reach other environments.
_DEVELOPMENT_ENVIRONMENTS = frozenset({"development", "dev", "local", "test", "testing"})
_WEAK_SECRET_MARKERS = ("change-this", "change-me", "your-", "example", "placeholder")
_MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Application
    APP_NAME: str = "RAQEEB Call Center QA"
    # .env / .env.example / README use APP_ENV; accept ENVIRONMENT too for backwards compatibility.
    ENVIRONMENT: str = Field(
        default="development",
        validation_alias=AliasChoices("ENVIRONMENT", "APP_ENV"),
    )
    DEBUG: bool = False

    # Business Time & Calendar Rules
    BUSINESS_TIMEZONE: str = "Africa/Cairo"
    WEEK_START_DAY: str = "sunday"  # Sunday to Saturday

    # Database (PostgreSQL)
    DATABASE_URL: str = Field(
        description="SQLAlchemy PostgreSQL connection string",
    )
    DB_ECHO: bool = False

    # Audio Storage (Supabase Storage only)
    SUPABASE_SIGNED_URL_EXPIRES: int = Field(default=300, gt=0)
    SUPABASE_URL: str = Field(min_length=1)
    SUPABASE_SERVICE_ROLE_KEY: str = Field(min_length=1)
    SUPABASE_STORAGE_BUCKET: str = Field(min_length=1)

    # Redis (optional; inactive until enabled in a later phase)
    REDIS_URL: str | None = None

    # Default Business Thresholds
    DEFAULT_QC_SCORE_THRESHOLD: float = 50.0

    # Auth
    JWT_SECRET_KEY: str = "dev-only-change-this-secret-key-before-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    API_KEY: str = "dev-only-change-me"

    @model_validator(mode="after")
    def _require_strong_secrets_outside_dev(self) -> "Settings":
        if self.ENVIRONMENT.strip().lower() in _DEVELOPMENT_ENVIRONMENTS:
            return self
        for name in ("JWT_SECRET_KEY", "API_KEY"):
            value = getattr(self, name).strip()
            lowered = value.lower()
            if len(value) < _MIN_SECRET_LENGTH or any(
                marker in lowered for marker in _WEAK_SECRET_MARKERS
            ):
                raise ValueError(
                    f"{name} must be a strong secret (>= {_MIN_SECRET_LENGTH} chars, "
                    "not a placeholder) when ENVIRONMENT/APP_ENV is not development/test."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()