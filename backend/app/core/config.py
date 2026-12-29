from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "RAQEEB Call Center QA"
    ENVIRONMENT: str = "development"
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
    AUDIO_URL_EXPIRES_SECONDS: int = 900
    SUPABASE_URL: str = Field(min_length=1)
    SUPABASE_SERVICE_ROLE_KEY: str = Field(min_length=1)
    SUPABASE_STORAGE_BUCKET: str = Field(min_length=1)

    # Default Business Thresholds
    DEFAULT_QC_SCORE_THRESHOLD: float = 50.0

    # Auth
    JWT_SECRET_KEY: str = "dev-only-change-this-secret-key-before-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    API_KEY: str = "dev-only-change-me"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()