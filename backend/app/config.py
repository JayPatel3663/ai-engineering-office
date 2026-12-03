from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration from the environment (or .env). Never hard-code secrets."""

    model_config = SettingsConfigDict(env_prefix="OFFICE_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./office-dev.db"
    environment: str = "development"
    # Execution-plane limits (enforced from Phase 3).
    max_concurrent_runs: int = 3
    heartbeat_interval_seconds: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
