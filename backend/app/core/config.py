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

    # Business Time & Calendar Rules (from DATABASE_README.md)
    BUSINESS_TIMEZONE: str = "Africa/Cairo"
    WEEK_START_DAY: str = "sunday"  # Sunday to Saturday

    # Database (PostgreSQL)
    DATABASE_URL: str = Field(
        description="SQLAlchemy PostgreSQL connection string",
    )
    DB_ECHO: bool = False

    # Default Business Thresholds (fallbacks if not set in app_settings)
    DEFAULT_QC_SCORE_THRESHOLD: float = 50.0


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()