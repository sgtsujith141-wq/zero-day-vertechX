"""Environment configuration. All variables are prefixed GHOST_. See .env.example."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GHOST_", env_file=".env", extra="ignore")

    env: str = "development"
    data_dir: Path = Path("data")
    database_path: Path = Path("data/ghost_paper.sqlite3")
    exam_id: str = "EX-DEMO2026"
    cors_origins: list[str] = ["http://localhost:5173"]
    time_service_url: str = "http://127.0.0.1:8100"
    # Pinned time-service Ed25519 public key. If empty, it is fetched once from
    # /v1/identity and pinned to data/central/time_service_pin.json (trust on first use).
    time_service_public_b64: str = ""
    blockchain_rpc_url: str = "http://127.0.0.1:8545"
    chain_enabled: bool = False
    chain_deployment_file: Path = Path("data/chain/deployment.json")
    # Allow POST .../papers:synthetic (clearly labelled synthetic fixtures) — demo only.
    allow_synthetic: bool = True
    key_dir: Path = Path("data/keys")
    # --- forensic evidence intake (M1, D032) ---
    evidence_max_upload_bytes: int = 10 * 1024 * 1024
    pdf_max_pages: int = 100
    pdf_max_text_chars: int = 2_000_000
    pdf_parse_timeout_s: float = 20.0
    pdf_parse_memory_mb: int = 768
    pdf_allow_without_os_limits: bool = False  # Windows has no rlimits: off = fail closed (D043)
    early_access_max_minutes: int = 240
    # --- final full-stack deployment ---
    # Static role tokens (data/central/api_tokens.json) for scripts/tests. Live deployments set this to false so
    # only institutional sessions (/api/v1/auth/login) can call protected routes.
    static_role_tokens: bool = True
    # internal: per-trustee stores on this host also hold approval keys (tests/simulation).
    # external: approvals verify only against keys enrolled from the trustees' own signing devices.
    trustee_key_mode: str = "internal"
    setter_min_submissions: int = 1
    # Serve the built frontend (frontend/dist) on the API's own origin (main host deployment).
    frontend_dist: Path | None = None
    # CA bundle used to verify the time service's TLS certificate when it runs on another LAN device.
    time_service_ca: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
