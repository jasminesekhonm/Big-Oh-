"""Shared by tests that run real sandbox containers."""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

IMAGE = os.environ.get("BIGOH_TEST_IMAGE", "bigoh-worker:latest")


def _docker_ready() -> str | None:
    if shutil.which("docker") is None:
        return "docker CLI not installed"
    try:
        subprocess.run(["docker", "info"], capture_output=True, check=True, timeout=10)
    except (subprocess.SubprocessError, OSError):
        return "docker daemon not running"
    probe = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    if probe.returncode != 0:
        return f"image {IMAGE} not built (docker build -f worker.Dockerfile -t {IMAGE} .)"
    return None


_SKIP = _docker_ready() if os.environ.get("BIGOH_SKIP_DOCKER") is None else "BIGOH_SKIP_DOCKER"
docker = pytest.mark.skipif(_SKIP is not None, reason=_SKIP or "")
