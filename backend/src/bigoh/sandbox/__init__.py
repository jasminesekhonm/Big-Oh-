"""Isolated execution of untrusted code (solutions, generated scenes). See base.py."""

from bigoh.config import Settings, settings
from bigoh.sandbox.base import (
    TIMEOUT_RENDER_S,
    TIMEOUT_TESTS_S,
    TIMEOUT_TRACE_S,
    SandboxError,
    SandboxResult,
    SandboxRunner,
)
from bigoh.sandbox.docker import DockerRunner


def get_runner(cfg: Settings | None = None) -> SandboxRunner:
    cfg = cfg or settings()
    if cfg.sandbox_backend == "docker":
        return DockerRunner(docker=cfg.docker_bin, workdir_root=cfg.sandbox_workdir_root)
    raise NotImplementedError("the hosted sandbox runner is chosen at deploy time (M6)")


__all__ = [
    "TIMEOUT_RENDER_S",
    "TIMEOUT_TESTS_S",
    "TIMEOUT_TRACE_S",
    "DockerRunner",
    "SandboxError",
    "SandboxResult",
    "SandboxRunner",
    "get_runner",
]
