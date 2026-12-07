"""Render primitive demo scenes. Demo scenes are our own reviewed code, so they
render locally; LLM-written scenes only ever render in the sandbox."""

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
    scene = DEMOS[name][1]
    cmd = [
        sys.executable, "-m", "manim", "render", _QUALITY_FLAG[quality],
        "--media_dir", str(media_dir), "--disable_caching", "--progress_bar", "none",
        "-v", "WARNING",
    ]  # fmt: skip
    if last_frame:
        cmd.append("-s")
    cmd += [str(demo_file(name)), scene]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RenderError(f"rendering {scene} failed:\n{proc.stdout}\n{proc.stderr}")

    pattern = f"images/**/{scene}*.png" if last_frame else f"videos/**/{scene}.mp4"
    outputs = sorted(media_dir.glob(pattern))
    if not outputs:
        raise RenderError(f"{scene} rendered but no output matched {pattern} in {media_dir}")
    return outputs[-1]
