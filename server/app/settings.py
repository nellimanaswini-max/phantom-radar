"""Typed application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class SettingsError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


class DatabaseSettings(BaseSettings):
    """Minimal settings for database migrations without full runtime secrets."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(min_length=1, alias="DATABASE_URL")


class Settings(BaseSettings):
    """Application settings sourced strictly from environment or `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = Field(alias="APP_ENV")
    database_url: str = Field(min_length=1, alias="DATABASE_URL")
    session_secret: SecretStr = Field(min_length=32, alias="SESSION_SECRET")
    data_dir: str = Field(default="./data/parquet", min_length=1, alias="DATA_DIR")
    raw_data_dir: str = Field(default="./data/raw", min_length=1, alias="RAW_DATA_DIR")
    allowed_origins: str = Field(default="http://localhost:3000", alias="ALLOWED_ORIGINS")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    session_idle_minutes: int = Field(default=30, ge=1, alias="SESSION_IDLE_MINUTES")
    session_absolute_hours: int = Field(default=12, ge=1, alias="SESSION_ABSOLUTE_HOURS")
    request_max_body_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1024,
        alias="REQUEST_MAX_BODY_BYTES",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache validated settings, raising a clear error on missing keys.

    Invariants:
        Never includes secret field values in exception messages.
    """
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        missing_or_invalid = sorted(
            {".".join(str(part) for part in err["loc"]) or "unknown" for err in exc.errors()}
        )
        fields = ", ".join(missing_or_invalid)
        raise SettingsError(
            f"Missing or invalid required configuration for: {fields}. "
            "Check your environment or .env file (see .env.example)."
        ) from None


def resolve_r1_data_dir(raw_root: Path | None = None) -> Path:
    """Resolve the active R1 raw data directory (`RAW_DATA_DIR/data` or `RAW_DATA_DIR`)."""
    if raw_root is None:
        raw_path = Path(get_raw_data_dir())
        if not raw_path.is_absolute():
            repo_root = Path(__file__).resolve().parents[2]
            raw_root = repo_root / raw_path
        else:
            raw_root = raw_path
    nested = raw_root / "data"
    if nested.is_dir() and (nested / "daily_sales_inventory.parquet").is_file():
        return nested
    return raw_root


def get_raw_data_dir() -> str:
    """Return configured `RAW_DATA_DIR` (defaults to `./data/raw`) without requiring secrets."""

    class _RawDataSettings(BaseSettings):
        model_config = SettingsConfigDict(
            env_file=(".env", "../.env"),
            env_file_encoding="utf-8",
            extra="ignore",
        )
        raw_data_dir: str = Field(default="./data/raw", min_length=1, alias="RAW_DATA_DIR")

    try:
        return _RawDataSettings().raw_data_dir
    except ValidationError:
        return "./data/raw"


def get_database_url() -> str:
    """Return validated DATABASE_URL from environment or `.env` for migrations."""
    try:
        return DatabaseSettings().database_url  # type: ignore[call-arg]
    except ValidationError:
        raise SettingsError(
            "Missing or invalid required configuration for: DATABASE_URL. "
            "Set DATABASE_URL in your environment or .env file."
        ) from None
