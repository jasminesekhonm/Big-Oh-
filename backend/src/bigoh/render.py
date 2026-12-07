"""Render Manim scenes.

render_scene runs Manim in a local subprocess: for demo scenes (our own code)
and inside the sandbox container. Job renders go through render_lesson, which
runs the same thing in the sandbox. LLM-written (escape-hatch) scenes must only
ever render in the sandbox.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Literal, get_args

from bigoh.visuals.demos import DEMOS, demo_file

if TYPE_CHECKING:
    from bigoh.sandbox import SandboxRunner

Quality = Literal["low", "medium", "high"]
QUALITIES: tuple[str, ...] = get_args(Quality)
_QUALITY_FLAG = {"low": "-ql", "medium": "-qm", "high": "-qh"}


class RenderError(RuntimeError):
    pass


def render_demo(
    name: str, media_dir: Path, *, quality: Quality = "low", last_frame: bool = False
) -> Path:
    """Render one demo; return the MP4 (or, with last_frame, the PNG of its final frame)."""
    if name not in DEMOS:
        raise KeyError(f"no demo for {name!r}; known: {', '.join(sorted(DEMOS))}")
    return render_scene(
        demo_file(name), DEMOS[name][1], media_dir, quality=quality, last_frame=last_frame
    )


def render_scene(
    file: Path,
    scene: str,
    media_dir: Path,
    *,
    quality: Quality = "low",
    last_frame: bool = False,
    sections: bool = False,
) -> Path:
    """Render one Scene class from `file`; return the MP4 (or the last frame's PNG).

    Each call should get its own media_dir so concurrent renders never share
    Manim's partial-movie cache.
    """
    cmd = [
        sys.executable, "-m", "manim", "render", _QUALITY_FLAG[quality],
        "--media_dir", str(media_dir), "--disable_caching", "--progress_bar", "none",
        "-v", "WARNING",
    ]  # fmt: skip
    if last_frame:
        cmd.append("-s")
    if sections:
        cmd.append("--save_sections")
    cmd += [str(file), scene]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RenderError(f"rendering {scene} failed:\n{proc.stdout}\n{proc.stderr}")

    pattern = f"images/**/{scene}*.png" if last_frame else f"videos/**/{scene}.mp4"
    outputs = sorted(media_dir.glob(pattern))
    if not outputs:
        raise RenderError(f"{scene} rendered but no output matched {pattern} in {media_dir}")
    return outputs[-1]


def render_lesson(
    *,
    problem_id: int,
    lesson_json: str,
    traces_json: str,
    problem_json: str | None,
    out_dir: Path,
    runner: SandboxRunner,
    image: str,
    quality: Quality = "low",
    last_frame: bool = False,
    sections: bool = True,
    timeout_s: float | None = None,
) -> Path:
    """Compose and render a lesson inside the sandbox.

    Writes out_dir/video.mp4 (or frame.png) and out_dir/sections/, and returns
    the video or frame. Inputs are passed as JSON text so nothing on the host
    is mounted into the container.
    """
    from bigoh.compose.stub import scene_class_name, scene_source
    from bigoh.sandbox import TIMEOUT_RENDER_S

    scene = scene_class_name(problem_id)
    files: dict[str, bytes | str] = {
        "scene.py": scene_source(
            problem_id,
            lesson="lesson.json",
            traces="traces.json",
            problem="problem.json" if problem_json is not None else None,
        ),
        "lesson.json": lesson_json,
        "traces.json": traces_json,
    }
    if problem_json is not None:
        files["problem.json"] = problem_json
    cmd = ["python", "-I", "-m", "bigoh.sandbox.render_entry", "scene.py", scene, quality]
    if last_frame:
        cmd.append("--last-frame")
    if sections and not last_frame:
        cmd.append("--sections")
    timeout = timeout_s if timeout_s is not None else TIMEOUT_RENDER_S
    result = runner.run(image, cmd, files, timeout)
    if result.timed_out:
        raise RenderError(f"rendering {scene} timed out after {timeout:g}s")
    if result.exit_code != 0:
        raise RenderError(f"rendering {scene} failed:\n{result.stderr.strip()[-4000:]}")
    want = "frame.png" if last_frame else "video.mp4"
    if want not in result.out_files:
        raise RenderError(f"{scene} rendered but the sandbox returned no {want}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for rel, data in result.out_files.items():
        if rel != want and not rel.startswith("sections/"):
            continue  # only the documented outputs leave the sandbox
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return out_dir / want
