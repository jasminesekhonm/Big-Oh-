"""Settings from the environment (and .env). Model IDs and backends live here, never in code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sandbox_backend: Literal["docker", "hosted"] = "docker"
    sandbox_image: str = "bigoh-worker:latest"
    docker_bin: str = "docker"
    sandbox_workdir_root: Path | None = None
    """Where sandbox job directories are made (default: the system temp dir). When the
    worker itself runs in a container, a path that is identical inside it and on the host."""
    work_dir: Path = Path(".bigoh")
    """Per-problem artifacts: .bigoh/NNNN/{problem,lesson,traces}.json."""
    cache_dir: Path = Path(".bigoh/cache")
    llm_planner_model: str = "claude-opus-5-5"
    llm_repair_model: str = "claude-sonnet-5-5"
    llm_planner_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_repair_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"

    # ── web app (M4) ──
    database_url: str = "sqlite:///.bigoh/bigoh.db"
    """postgresql+psycopg://... in compose and production; SQLite for local dev and tests."""
    redis_url: str = "redis://localhost:6379"
    jobs_dir: Path = Path(".bigoh/jobs")
    """One directory per web job. When the worker runs in a container this must be the same
    absolute path inside it and on the host: sandboxes are sibling containers."""
    storage_endpoint: str | None = None
    """S3-compatible endpoint (R2, MinIO). Unset: files go to storage_local_dir."""
    storage_bucket: str = "bigoh"
    storage_access_key_id: str | None = None
    storage_secret_access_key: str | None = None
    storage_region: str = "auto"
    storage_local_dir: Path = Path(".bigoh/media")
    public_video_base_url: str = "http://localhost:8000/media"
    """Where stored files are served from: the CDN in production, the API's /media locally."""
    admin_token: str | None = None
    """Bearer token for POST /api/problems/{id}/regenerate. Unset: regenerate is disabled."""
    cors_origins: list[str] = ["http://localhost:3000"]
    worker_max_jobs: int = 2


@lru_cache
def settings() -> Settings:
    return Settings()


# USD per million tokens: (input, output, cache read, cache write). Unknown models cost None.
PRICING: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
    "claude-sonnet-5": (2.00, 10.00, 0.20, 2.50),
}
