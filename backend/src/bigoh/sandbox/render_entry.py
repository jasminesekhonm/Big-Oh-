"""Container side of a sandboxed render: run Manim, keep only the final outputs.

    python -m bigoh.sandbox.render_entry SCENE_FILE SCENE_CLASS QUALITY [--last-frame] [--sections]

Manim's media dir (partial movies, cached SVGs) stays in /work/media, which is
never sent back; only these land in /work/out:
    video.mp4 (or frame.png with --last-frame), sections/*.mp4 + sections/index.json
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from bigoh.render import QUALITIES, Quality, RenderError, render_scene

MEDIA = Path("media")
OUT = Path("out")


def main(argv: list[str]) -> int:
    flags = {a for a in argv[1:] if a.startswith("--")}
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 3 or args[2] not in QUALITIES or flags - {"--last-frame", "--sections"}:
        print(__doc__, file=sys.stderr)
        return 2
    file, scene, quality = args
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    last_frame = "--last-frame" in flags
    try:
        path = render_scene(
            Path(file),
            scene,
            MEDIA,
            quality=q,
            last_frame=last_frame,
            sections="--sections" in flags,
        )
    except RenderError as e:
        print(e, file=sys.stderr)
        return 1
    OUT.mkdir(exist_ok=True)
    shutil.copyfile(path, OUT / ("frame.png" if last_frame else "video.mp4"))
    sections = path.parent / "sections"
    if not last_frame and sections.is_dir():
        (OUT / "sections").mkdir(exist_ok=True)
        for f in sorted(sections.iterdir()):
            name = "index.json" if f.suffix == ".json" else f.name
            shutil.copyfile(f, OUT / "sections" / name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
