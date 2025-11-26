from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration pulled from environment variables or .env."""
    model_config = SettingsConfigDict(
        env_file=".env",
        populate_by_name=True,
    )
    
    # SQLAlchemy-style database connection string.
    database_url: str = Field(default="sqlite:///./notes.db", alias="DATABASE_URL")
    # Redis connection string (supports Redis Cloud or local).
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    # Maximum requests allowed in each window.
    rate_limit: int = Field(default=100, alias="RATE_LIMIT")
    # Window size for rate limiting in seconds.
    rate_limit_window_seconds: int = Field(default=600, alias="RATE_LIMIT_WINDOW")
    # TTL for cached notes in seconds.
    note_cache_ttl_seconds: int = Field(default=300, alias="NOTE_CACHE_TTL")
    # Number of recent notes stored per client.
    recent_notes_limit: int = Field(default=5, alias="RECENT_NOTES_LIMIT")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance to avoid repeated file reads."""
    return Settings()

