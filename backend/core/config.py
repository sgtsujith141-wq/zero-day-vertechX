"""Environment configuration. All variables are prefixed GHOST_. See .env.example."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GHOST_", env_file=".env", extra="ignore")

    env: str = "development"
    database_path: Path = Path("data/ghost_paper.sqlite3")
    exam_id: str = "EX-DEMO2026"
    cors_origins: list[str] = ["http://localhost:5173"]
    time_service_url: str = "http://localhost:8100"
    blockchain_rpc_url: str = "http://localhost:8545"
    # Directory for locally generated demo keys. Never commit its contents.
    key_dir: Path = Path("data/keys")


@lru_cache
def get_settings() -> Settings:
    return Settings()
