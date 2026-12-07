"""Job renders go through the sandbox: render_lesson and its container-side driver."""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from bigoh.compose.stub import scene_source
from bigoh.render import RenderError, render_lesson
from bigoh.sandbox import DockerRunner, SandboxResult
from bigoh.sandbox.render_entry import main as render_entry
from tests.sandbox_support import IMAGE, docker

FIXTURES = Path(__file__).parent / "fixtures"


class RecordingRunner:
    def __init__(self, result: SandboxResult) -> None:
        self.result = result
        self.calls: list[tuple[str, list[str], dict[str, bytes | str], float]] = []

    def run(
        self, image: str, cmd: Sequence[str], files: Mapping[str, bytes | str], timeout_s: float
    ) -> SandboxResult:
        self.calls.append((image, list(cmd), dict(files), timeout_s))
        return self.result


def _render(runner: RecordingRunner, tmp_path: Path, **kw: object) -> Path:
    return render_lesson(
        problem_id=121,
        lesson_json="{lesson}",
        traces_json="{traces}",
        problem_json="{problem}",
        out_dir=tmp_path / "job",
        runner=runner,
        image="img",
        **kw,  # pyright: ignore[reportArgumentType]
    )


def test_scene_source_uses_relative_paths() -> None:
    src = scene_source(1, lesson="lesson.json", traces="traces.json")
    ast.parse(src)
    assert "class Lesson0001(LessonScene):" in src
    assert "lesson_path = 'lesson.json'" in src
    assert "problem_path" not in src


def test_render_lesson_ships_inputs_and_keeps_only_outputs(tmp_path: Path) -> None:
    runner = RecordingRunner(
        SandboxResult(
            "",
            "",
            0,
            {
                "video.mp4": b"MP4",
                "sections/index.json": b"[]",
                "sections/Lesson0121_0000_Title.mp4": b"S0",
                "stray.sh": b"rm -rf /",
            },
        )
    )
    path = _render(runner, tmp_path, quality="high")
    assert path == tmp_path / "job" / "video.mp4" and path.read_bytes() == b"MP4"
    assert (tmp_path / "job" / "sections" / "index.json").read_bytes() == b"[]"
    assert not (tmp_path / "job" / "stray.sh").exists()

    image, cmd, files, timeout = runner.calls[0]
    assert image == "img" and timeout == 600
    assert cmd == [
        "python", "-I", "-m", "bigoh.sandbox.render_entry",
        "scene.py", "Lesson0121", "high", "--sections",
    ]  # fmt: skip
    assert set(files) == {"scene.py", "lesson.json", "traces.json", "problem.json"}
    assert "problem_path = 'problem.json'" in str(files["scene.py"])


def test_render_lesson_last_frame(tmp_path: Path) -> None:
    runner = RecordingRunner(SandboxResult("", "", 0, {"frame.png": b"PNG"}))
    assert _render(runner, tmp_path, last_frame=True).name == "frame.png"
    assert "--last-frame" in runner.calls[0][1] and "--sections" not in runner.calls[0][1]


@pytest.mark.parametrize(
    ("result", "match"),
    [
        (SandboxResult("", "", 124, {}, timed_out=True), "timed out"),
        (SandboxResult("", "LayoutError: overlap", 1, {}), "LayoutError: overlap"),
        (SandboxResult("", "", 0, {}), "no video.mp4"),
    ],
)
def test_render_lesson_errors(result: SandboxResult, match: str, tmp_path: Path) -> None:
    with pytest.raises(RenderError, match=match):
        _render(RecordingRunner(result), tmp_path)


@pytest.mark.parametrize(
    "argv",
    [
        ["scene.py", "S"],
        ["scene.py", "S", "ultra"],
        ["scene.py", "S", "low", "--bogus"],
    ],
)
def test_render_entry_rejects_bad_arguments(argv: list[str]) -> None:
    assert render_entry(["render_entry", *argv]) == 2


@pytest.mark.docker
@docker
def test_fixture_last_frame_renders_in_container(tmp_path: Path) -> None:
    out = render_lesson(
        problem_id=1,
        lesson_json=(FIXTURES / "lessons" / "0001.json").read_text(),
        traces_json=(FIXTURES / "traces" / "0001.json").read_text(),
        problem_json=(FIXTURES / "problems" / "0001.json").read_text(),
        out_dir=tmp_path,
        runner=DockerRunner(),
        image=IMAGE,
        last_frame=True,
    )
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
