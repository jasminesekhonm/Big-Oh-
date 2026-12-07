"""Shared by tests that run real sandbox containers."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from bigoh.sandbox import SandboxResult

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


class LocalProcessRunner:
    """Test double that runs the command as a host subprocess in a temp job dir.

    Only for fixture lessons (hand-written, reviewed code). It exercises the exact
    files and command the trace stage sends into the sandbox.
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    def run(
        self,
        image: str,
        cmd: Sequence[str],
        files: Mapping[str, bytes | str],
        timeout_s: float,
    ) -> SandboxResult:
        job = self.root / "job"
        shutil.rmtree(job, ignore_errors=True)
        (job / "out").mkdir(parents=True)
        for rel, content in files.items():
            (job / rel).write_text(content if isinstance(content, str) else content.decode())
        argv = [sys.executable if cmd[0] == "python" else cmd[0], *cmd[1:]]
        proc = subprocess.run(argv, cwd=job, capture_output=True, text=True, timeout=timeout_s)
        out = {p.name: p.read_bytes() for p in (job / "out").iterdir()}
        return SandboxResult(proc.stdout, proc.stderr, proc.returncode, out)
