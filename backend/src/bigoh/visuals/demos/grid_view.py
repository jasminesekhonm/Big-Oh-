from manim import DOWN, UP

from bigoh.visuals import theme
from bigoh.visuals.grid import GridView
from bigoh.visuals.text import sans


class GridViewDemo(theme.BigOhScene):
    """Unique paths on a 3x4 grid: each cell = the cell above + the cell to the left."""

    def construct(self) -> None:
        rows, cols = 3, 4
        dp = GridView(
            [[None] * cols for _ in range(rows)],
            label="dp",
            row_labels=[str(r) for r in range(rows)],
            col_labels=[str(c) for c in range(cols)],
        )
        dp.move_to(DOWN * 0.4)
        caption = sans("Each cell depends on its neighbours", size=theme.TEXT_CAPTION)
        caption.next_to(dp, UP, buff=0.6)
        self.add(dp, caption)

        for c in range(cols):
            self.play(dp.fill(0, c, 1), run_time=theme.T_FAST)
        for r in range(1, rows):
            self.play(dp.fill(r, 0, 1), run_time=theme.T_FAST)
            for c in range(1, cols):
                above, left = dp.value(r - 1, c), dp.value(r, c - 1)
                assert isinstance(above, int) and isinstance(left, int)
                v = above + left
                self.play(dp.fill(r, c, v, from_cells=[(r - 1, c), (r, c - 1)]))
        self.play(dp.highlight((rows - 1, cols - 1), theme.GOOD))
        self.wait(0.5)
