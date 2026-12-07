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
    work_dir: Path = Path(".bigoh")
    """Per-problem artifacts: .bigoh/NNNN/{problem,lesson,traces}.json."""
    cache_dir: Path = Path(".bigoh/cache")
    llm_planner_model: str = "claude-opus-5-5"
    llm_repair_model: str = "claude-sonnet-5-5"
    llm_planner_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_repair_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"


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
