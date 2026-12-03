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
    # Auth (P1-04).
    session_ttl_hours: int = 12
    # False while bound to 127.0.0.1 over plain HTTP. Phase 5 (HTTPS) sets True.
    cookie_secure: bool = False
    login_max_failures: int = 5
    login_window_seconds: int = 900


@lru_cache
def get_settings() -> Settings:
    return Settings()
