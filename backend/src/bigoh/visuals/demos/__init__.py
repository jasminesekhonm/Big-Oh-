"""One demo scene per primitive. Each ends on a frame that reads as a still image,
which is what the golden-frame tests compare.

DEMOS maps a primitive name (as typed in `bigoh demo <Name>`) to its demo module
and Scene class.
"""

from pathlib import Path

DEMO_DIR = Path(__file__).parent

DEMOS: dict[str, tuple[str, str]] = {
    "ArrayView": ("array_view", "ArrayViewDemo"),
    "PointerView": ("pointer_view", "PointerViewDemo"),
    "ScalarView": ("scalar_view", "ScalarViewDemo"),
    "HashMapView": ("hashmap_view", "HashMapViewDemo"),
    "SetView": ("hashmap_view", "SetViewDemo"),
    "GridView": ("grid_view", "GridViewDemo"),
    "CodePanel": ("code_panel", "CodePanelDemo"),
    "ComplexityCard": ("complexity_card", "ComplexityCardDemo"),
    "OpCounter": ("complexity_card", "OpCounterDemo"),
}


def demo_file(name: str) -> Path:
    return DEMO_DIR / f"{DEMOS[name][0]}.py"
