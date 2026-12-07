"""DockerRunner: the local sandbox, one throwaway container per run."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path

from bigoh.sandbox.base import (
    MAX_OUT_BYTES,
    MAX_STREAM_BYTES,
    OUT_DIR,
    WORKDIR,
    SandboxError,
    SandboxResult,
    check_relpath,
)

SANDBOX_FLAGS: tuple[str, ...] = (
    "--network", "none",
    "--cpus", "2",
    "--memory", "2g",
    "--memory-swap", "2g",  # no swap beyond the memory cap
    "--pids-limit", "256",
    "--read-only",
    "--tmpfs", "/tmp:size=512m",
    "--user", "1000:1000",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
)  # fmt: skip


class DockerRunner:
    """Runs each command in a fresh `docker run --rm` container.

    The job directory is a fresh temporary directory on the host, mounted at /work
    and deleted afterwards. No host environment variable is passed in: `docker run`
    only sets what the image declares, and we never add -e/--env.
    """

    def __init__(self, docker: str = "docker", workdir_root: Path | None = None) -> None:
        self.docker = docker
        self.workdir_root = workdir_root

    def command(self, image: str, cmd: Sequence[str], job_dir: Path, name: str) -> list[str]:
        return [
            self.docker, "run", "--rm", "--name", name,
            *SANDBOX_FLAGS,
            "--mount", f"type=bind,source={job_dir.resolve()},target={WORKDIR}",
            "--workdir", WORKDIR,
            "--entrypoint", cmd[0],
            image,
            *cmd[1:],
        ]  # fmt: skip

    def run(
        self,
        image: str,
        cmd: Sequence[str],
        files: Mapping[str, bytes | str],
        timeout_s: float,
    ) -> SandboxResult:
        if not cmd:
            raise SandboxError("empty command")
        if self.workdir_root is not None:
            self.workdir_root.mkdir(parents=True, exist_ok=True)
        job_dir = Path(tempfile.mkdtemp(prefix="bigoh-job-", dir=self.workdir_root))
        try:
            _write_inputs(job_dir, files)
            name = f"bigoh-{uuid.uuid4().hex[:12]}"
            argv = self.command(image, cmd, job_dir, name)
            try:
                proc = subprocess.run(
                    argv,
                    capture_output=True,
                    timeout=timeout_s,
                    env=_docker_client_env(),
                    check=False,
                )
            except subprocess.TimeoutExpired as e:
                self._kill(name)
                return SandboxResult(
                    stdout=_text(e.stdout),
                    stderr=_text(e.stderr) + f"\n[sandbox] timed out after {timeout_s:g}s",
                    exit_code=124,
                    out_files={},
                    timed_out=True,
                )
            except FileNotFoundError as e:
                raise SandboxError(f"docker CLI not found: {self.docker}") from e
            if proc.returncode == 125:  # docker itself failed (daemon down, bad image, ...)
                raise SandboxError(f"docker run failed: {_text(proc.stderr).strip()}")
            return SandboxResult(
                stdout=_text(proc.stdout),
                stderr=_text(proc.stderr),
                exit_code=proc.returncode,
                out_files=_collect_outputs(job_dir / OUT_DIR),
            )
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)

    def _kill(self, name: str) -> None:
        subprocess.run(
            [self.docker, "kill", name],
            capture_output=True,
            timeout=30,
            env=_docker_client_env(),
            check=False,
        )


def _write_inputs(job_dir: Path, files: Mapping[str, bytes | str]) -> None:
    # The container runs as 1000:1000, which on Linux is usually not the host user.
    job_dir.chmod(0o755)
    out = job_dir / OUT_DIR
    out.mkdir()
    out.chmod(0o777)
    for rel, content in files.items():
        path = job_dir / check_relpath(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode() if isinstance(content, str) else content
        path.write_bytes(data)
        path.chmod(0o644)


def _collect_outputs(out: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    total = 0
    if not out.is_dir():
        return files
    for path in sorted(out.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue  # never follow links the sandboxed code made
        total += path.stat().st_size
        if total > MAX_OUT_BYTES:
            raise SandboxError(f"sandbox output exceeds {MAX_OUT_BYTES} bytes")
        files[path.relative_to(out).as_posix()] = path.read_bytes()
    return files


def _docker_client_env() -> dict[str, str]:
    """Only what the docker CLI itself needs to find the daemon. None of it reaches
    the container: env vars go in only through -e/--env, which we never pass."""
    keep = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "TMPDIR")
    return {k: v for k, v in os.environ.items() if k in keep}


def _text(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        data = data.encode()
    return data[:MAX_STREAM_BYTES].decode("utf-8", errors="replace")
