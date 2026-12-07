"""Each primitive's demo scene, rendered at -ql -s, matches its golden frame.

Renders on one machine are pixel-identical, so the threshold is tight: moving a
pointer by one cell changes ~260 pixels at -ql. Fonts are bundled, but other
Cairo/Pango versions can still shift anti-aliasing; goldens should be
(re)generated in the worker image once it exists (M2).
"""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from bigoh.demo_render import render_demo
from bigoh.visuals.demos import DEMOS

GOLDEN = Path(__file__).parent / "golden"
CHANNEL_TOLERANCE = 40  # 0-255; per-pixel difference that counts as "changed"
MAX_CHANGED_PIXELS = 50


def changed_pixels(a: Path, b: Path) -> int:
    x = np.asarray(Image.open(a).convert("RGB"), dtype=np.int16)
    y = np.asarray(Image.open(b).convert("RGB"), dtype=np.int16)
    if x.shape != y.shape:
        return x.size
    return int((np.abs(x - y).max(axis=2) > CHANNEL_TOLERANCE).sum())


@pytest.mark.parametrize("name", sorted(DEMOS))
def test_demo_matches_golden(name: str, tmp_path: Path, update_golden: bool) -> None:
    frame = render_demo(name, tmp_path, quality="low", last_frame=True)
    golden = GOLDEN / f"{name}.png"
    if update_golden:
        shutil.copyfile(frame, golden)
        pytest.skip(f"updated {golden.name}")
    assert golden.exists(), f"no golden frame for {name}; run pytest --update-golden"
    changed = changed_pixels(frame, golden)
    assert changed <= MAX_CHANGED_PIXELS, (
        f"{name} differs from its golden frame in {changed} pixels "
        f"(render: {frame}); if the change is intended, run pytest --update-golden"
    )
