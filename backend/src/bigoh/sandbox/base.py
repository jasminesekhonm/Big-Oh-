"""The sandbox contract: run a command in an isolated image over a job directory.

Every runner (DockerRunner locally, a hosted runner in production) keeps the same
guarantees: no network, no host environment variables or secrets, a read-only
root filesystem, capped CPU / memory / processes, a non-root user, and only the
job directory mounted (at /work). Solution code and generated scenes run nowhere
else.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Protocol

WORKDIR = "/work"
OUT_DIR = "out"
"""Files the command writes under /work/out come back as SandboxResult.out_files."""

TIMEOUT_TESTS_S = 10.0
TIMEOUT_TRACE_S = 10.0
TIMEOUT_RENDER_S = 600.0

MAX_STREAM_BYTES = 1 << 20
"""stdout and stderr are each truncated to this many bytes."""

MAX_OUT_BYTES = 256 << 20
"""Total size of out_files; anything bigger is a SandboxError."""


class SandboxError(RuntimeError):
    """The sandbox itself failed (not the command inside it)."""


@dataclass(frozen=True)
class SandboxResult:
    stdout: str
    stderr: str
    exit_code: int
    out_files: dict[str, bytes] = field(default_factory=lambda: dict[str, bytes]())
    """Path relative to /work/out → content."""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class SandboxRunner(Protocol):
    def run(
        self,
        image: str,
        cmd: Sequence[str],
        files: Mapping[str, bytes | str],
        timeout_s: float,
    ) -> SandboxResult:
        """Run cmd in image with files placed under /work (cwd), and collect /work/out."""
        ...


def check_relpath(path: str) -> PurePosixPath:
    """A job-relative POSIX path that can't escape the job directory."""
    p = PurePosixPath(path)
    if p.is_absolute() or not p.parts or any(part in ("..", "") for part in p.parts):
        raise SandboxError(f"bad sandbox file path: {path!r}")
    if p.parts[0] == OUT_DIR:
        raise SandboxError(f"input files may not be placed under {OUT_DIR}/: {path!r}")
    return p
