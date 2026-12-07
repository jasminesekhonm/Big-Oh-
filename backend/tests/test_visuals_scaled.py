"""Primitives the composer shrank to fit (layout.place) must keep their geometry.

Compare against the drawn cells themselves, never against cell_center(): a wrong
pitch there moves pointers and their reference point together, and hides the bug.
"""

import pytest
from manim import Animation

from bigoh.visuals.array import ArrayView
from bigoh.visuals.grid import GridView
from bigoh.visuals.pointer import PointerView


def finish(anim: Animation) -> None:
    anim.begin()
    anim.interpolate(1)
    anim.finish()


@pytest.mark.parametrize("lane", [0, 1, 2, 3])
def test_pointer_tracks_cells_of_a_scaled_array(lane: int) -> None:
    array = ArrayView([-4, -1, -1, 0, 1, 2]).scale(0.7)
    pointer = PointerView(array, 5, label="right", lane=lane)  # pyright: ignore[reportArgumentType]
    assert pointer.arrow.get_end()[0] == pytest.approx(array.cells[5].get_center()[0])
    finish(pointer.point_to(2))
    assert pointer.arrow.get_end()[0] == pytest.approx(array.cells[2].get_center()[0])


def test_new_values_in_a_scaled_array_match_the_others() -> None:
    array = ArrayView([10, 20, 30]).scale(0.6)
    before = array.values[0].height
    finish(array.set_cell(0, 40))
    assert array.values[0].height == pytest.approx(before, rel=0.05)


def test_new_values_in_a_scaled_grid_fit_their_cell() -> None:
    grid = GridView([[1, 2], [3, None]]).scale(0.6)
    finish(grid.fill(1, 1, 123456))
    assert grid.values[3].width <= grid.cells[3].width


def test_scalar_keeps_its_scale_when_the_value_changes() -> None:
    from bigoh.visuals.scalar import ScalarView

    s = ScalarView("row i", 1).scale(0.6)
    box_h = s.box.height
    finish(s.set_value(12345))
    assert s.box.height == pytest.approx(box_h)
    assert s.value_text.height <= box_h


@pytest.mark.parametrize("kind", ["map", "set"])
def test_new_rows_in_a_scaled_table_line_up_with_the_old(kind: str) -> None:
    from bigoh.visuals.hashmap import HashMapView, SetView

    t = HashMapView({"a": 1, "b": 2}) if kind == "map" else SetView(["a", "b"])
    t.scale(0.6)
    pitch = t.rows[1].get_center()[1] - t.rows[0].get_center()[1]
    finish(t.put("c", 3) if isinstance(t, HashMapView) else t.put("c"))
    assert t.rows[2].height == pytest.approx(t.rows[0].height)
    assert t.rows[2].get_center()[1] - t.rows[1].get_center()[1] == pytest.approx(pitch)
    finish(t.lookup("zz", hit=False))
    assert t.probe.height == pytest.approx(t.rows[0].height)
