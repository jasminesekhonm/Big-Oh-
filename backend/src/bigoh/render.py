"""Render Manim scenes in a subprocess.

Demo scenes and LessonScene are our own reviewed code driven by validated data,
so they render locally for now; M2 moves job renders into the sandbox.
LLM-written (escape-hatch) scenes must only ever render in the sandbox.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Literal

from bigoh.visuals.demos import DEMOS, demo_file

Quality = Literal["low", "medium", "high"]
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
