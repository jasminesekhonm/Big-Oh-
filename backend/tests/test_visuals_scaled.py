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
