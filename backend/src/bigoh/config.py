"""Settings from the environment (and .env). Model IDs and backends live here, never in code."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sandbox_backend: Literal["docker", "hosted"] = "docker"
    sandbox_image: str = "bigoh-worker:latest"
    docker_bin: str = "docker"


@lru_cache
def settings() -> Settings:
    return Settings()
