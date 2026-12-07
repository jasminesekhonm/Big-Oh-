"""Sandbox runner and the trace stage that runs through it.

Unit tests use a fake `docker` executable, so they need no daemon. Tests marked
`docker` run real containers and skip when the daemon or the image is missing:
    docker build -f worker.Dockerfile -t bigoh-worker .
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from bigoh.lesson import Lesson
from bigoh.sandbox import TIMEOUT_TRACE_S, DockerRunner, SandboxError, SandboxResult
from bigoh.sandbox.base import check_relpath
from bigoh.sandbox.docker import SANDBOX_FLAGS
from bigoh.trace.models import TraceSet
from bigoh.trace.stage import TraceError, build_job, parse_output, trace_lesson

FIXTURES = Path(__file__).parent / "fixtures"
LESSONS = sorted((FIXTURES / "lessons").glob("*.json"))
IMAGE = os.environ.get("BIGOH_TEST_IMAGE", "bigoh-worker:latest")

FAKE_DOCKER = r'''#!{python}
"""Fake docker CLI: logs argv; `run` acts out a container per the mode file.

Configured by files beside it: the runner passes the docker CLI no host env."""
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
log = os.path.join(here, "log.jsonl")
with open(os.path.join(here, "env.json"), "w") as f:
    json.dump(dict(os.environ), f)
with open(log, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if sys.argv[1] == "kill":
    sys.exit(0)
argv = sys.argv[1:]
src = next(a for a in argv if a.startswith("type=bind,")).split("source=")[1].split(",")[0]
mode = open(os.path.join(here, "mode")).read().strip()
if mode == "ok":
    inp = open(os.path.join(src, "in.txt")).read()
    os.makedirs(os.path.join(src, "out", "sub"), exist_ok=True)
    open(os.path.join(src, "out", "sub", "r.txt"), "w").write(inp.upper())
    os.symlink("/etc/passwd", os.path.join(src, "out", "link"))
    print("hello"); print("warn", file=sys.stderr); sys.exit(3)
if mode == "sleep":
    time.sleep(30)
if mode == "daemon_down":
    print("Cannot connect to the Docker daemon", file=sys.stderr); sys.exit(125)
'''


@pytest.fixture
def fake_docker(tmp_path: Path) -> tuple[DockerRunner, Path]:
    exe = tmp_path / "docker"
    exe.write_text(FAKE_DOCKER.replace("{python}", sys.executable))
    exe.chmod(0o755)
    return DockerRunner(docker=str(exe), workdir_root=tmp_path / "jobs"), tmp_path


def mode(fake: Path, m: str) -> None:
    (fake / "mode").write_text(m)


def calls(fake: Path) -> list[list[str]]:
    return [json.loads(line) for line in (fake / "log.jsonl").read_text().splitlines()]


def test_docker_command_has_every_isolation_flag(tmp_path: Path) -> None:
    argv = DockerRunner().command("img:1", ["python", "-I", "x.py"], tmp_path, "bigoh-abc")
    joined = " ".join(argv)
    for flag in (
        "--network none",
        "--cpus 2",
        "--memory 2g",
        "--pids-limit 256",
        "--read-only",
        "--tmpfs /tmp:size=512m",
        "--user 1000:1000",
    ):
        assert flag in joined
    assert f"source={tmp_path.resolve()},target=/work" in joined
    assert not any(a in ("-e", "--env", "--env-file", "-v", "--volume") for a in argv)
    assert "--privileged" not in argv
    # image, then the command's arguments, with the entrypoint replaced
    assert argv[argv.index("--entrypoint") + 1] == "python"
    assert argv[argv.index("img:1") :] == ["img:1", "-I", "x.py"]
    assert set(SANDBOX_FLAGS) <= set(argv)


def test_run_writes_inputs_and_collects_outputs(fake_docker: tuple[DockerRunner, Path]) -> None:
    runner, log = fake_docker
    mode(log, "ok")
    res = runner.run("img", ["python", "x.py"], {"in.txt": "abc"}, timeout_s=10)
    assert res == SandboxResult("hello\n", "warn\n", 3, {"sub/r.txt": b"ABC"})
    assert not res.ok
    assert [c[0] for c in calls(log)] == ["run"]
    assert not any((runner.workdir_root or Path()).iterdir()), "job dir must be deleted"


def test_run_passes_no_host_secrets(
    fake_docker: tuple[DockerRunner, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, fake = fake_docker
    mode(fake, "ok")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    runner.run("img", ["python", "x.py"], {"in.txt": "abc"}, timeout_s=10)
    assert "sk-secret" not in (fake / "log.jsonl").read_text()
    assert "ANTHROPIC_API_KEY" not in json.loads((fake / "env.json").read_text())


def test_timeout_kills_the_container(fake_docker: tuple[DockerRunner, Path]) -> None:
    runner, log = fake_docker
    mode(log, "sleep")
    res = runner.run("img", ["python", "x.py"], {}, timeout_s=0.5)
    assert res.timed_out and res.exit_code == 124 and not res.ok
    run, kill = calls(log)
    assert kill == ["kill", run[run.index("--name") + 1]]


def test_docker_failure_is_a_sandbox_error(fake_docker: tuple[DockerRunner, Path]) -> None:
    runner, fake = fake_docker
    mode(fake, "daemon_down")
    with pytest.raises(SandboxError, match="Docker daemon"):
        runner.run("img", ["python"], {}, timeout_s=10)
    with pytest.raises(SandboxError, match="not found"):
        DockerRunner(docker="/nonexistent/docker").run("img", ["python"], {}, 10)


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "a/../../x", "out/x", ""])
def test_input_paths_cannot_escape(path: str) -> None:
    with pytest.raises(SandboxError):
        check_relpath(path)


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


@pytest.mark.parametrize("path", LESSONS, ids=lambda p: p.stem)
def test_trace_stage_matches_fixture_traces(path: Path, tmp_path: Path) -> None:
    lesson = Lesson.model_validate_json(path.read_text())
    got = trace_lesson(lesson, LocalProcessRunner(tmp_path), "unused")
    want = TraceSet.model_validate_json((FIXTURES / "traces" / path.name).read_text())
    assert got == want


def test_trace_stage_rejects_bad_output() -> None:
    lesson = Lesson.model_validate_json(LESSONS[0].read_text())
    with pytest.raises(TraceError, match="invalid"):
        parse_output(lesson, {"traces": [{"approach": 0, "steps": "forged"}]})
    with pytest.raises(TraceError, match="approaches"):
        good = build_job(lesson)  # well-formed but for the wrong approach set
        parse_output(
            lesson,
            {
                "traces": [
                    {
                        "approach": 1,
                        "entry": good["approaches"][0]["entry"],
                        "result": None,
                        "truncated": False,
                        "error": None,
                        "raw_lines": [],
                        "steps": [],
                    }
                ]
            },
        )


class StubRunner:
    def __init__(self, result: SandboxResult) -> None:
        self.result = result

    def run(
        self, image: str, cmd: Sequence[str], files: Mapping[str, bytes | str], timeout_s: float
    ) -> SandboxResult:
        return self.result


@pytest.mark.parametrize(
    ("result", "match"),
    [
        (SandboxResult("", "", 124, {}, timed_out=True), "timed out"),
        (SandboxResult("", "MemoryError", 1, {}), "exited 1: MemoryError"),
        (SandboxResult("", "", 0, {}), "no output"),
        (SandboxResult("", "", 0, {"traces.json": b"{nope"}), "not JSON"),
    ],
)
def test_trace_stage_reports_sandbox_failures(result: SandboxResult, match: str) -> None:
    lesson = Lesson.model_validate_json(LESSONS[0].read_text())
    with pytest.raises(TraceError, match=match):
        trace_lesson(lesson, StubRunner(result), "img")


# ---------------------------------------------------------------- real containers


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

PROBE = r"""
import json, os, socket, sys
r = {"uid": os.getuid(), "env": sorted(os.environ)}
try:
    socket.create_connection(("1.1.1.1", 53), timeout=2); r["net"] = True
except OSError:
    r["net"] = False
try:
    open("/usr/evil", "w"); r["root_writable"] = True
except OSError:
    r["root_writable"] = False
open("/tmp/ok", "w").write("x")
json.dump(r, open("out/probe.json", "w"))
"""


@pytest.mark.docker
@docker
def test_container_is_isolated() -> None:
    res = DockerRunner().run(IMAGE, ["python", "-I", "probe.py"], {"probe.py": PROBE}, 30)
    assert res.ok, res.stderr
    probe = json.loads(res.out_files["probe.json"])
    assert probe["uid"] == 1000
    assert probe["net"] is False
    assert probe["root_writable"] is False
    assert not {"ANTHROPIC_API_KEY", "DATABASE_URL", "STORAGE_SECRET_ACCESS_KEY"} & set(
        probe["env"]
    )


@pytest.mark.docker
@docker
def test_container_timeout() -> None:
    res = DockerRunner().run(IMAGE, ["python", "-c", "while True: pass"], {}, timeout_s=3)
    assert res.timed_out


@pytest.mark.docker
@docker
@pytest.mark.parametrize("path", LESSONS, ids=lambda p: p.stem)
def test_trace_in_container_matches_fixtures(path: Path) -> None:
    lesson = Lesson.model_validate_json(path.read_text())
    # Container start-up counts against the budget; allow for a cold daemon.
    got = trace_lesson(lesson, DockerRunner(), IMAGE, timeout_s=TIMEOUT_TRACE_S * 3)
    want = TraceSet.model_validate_json((FIXTURES / "traces" / path.name).read_text())
    assert got == want
