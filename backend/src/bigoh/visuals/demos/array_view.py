from manim import UP

from bigoh.visuals import theme
from bigoh.visuals.array import ArrayView
from bigoh.visuals.text import sans


class ArrayViewDemo(theme.BigOhScene):
    def construct(self) -> None:
        arr = ArrayView([3, 8, 1, 6, 4], label="nums")
        caption = sans("set · highlight · window · swap", size=theme.TEXT_CAPTION)
        caption.next_to(arr, UP, buff=1.0)
        self.add(arr, caption)

        self.play(arr.highlight(1))
        self.play(arr.set_cell(1, 12))
        self.play(arr.highlight(2, theme.BAD), arr.unhighlight(1))
        self.play(arr.window(1, 3))
        self.play(arr.swap(0, 4))
        self.play(arr.highlight([0, 4], theme.GOOD), arr.unhighlight(2))
        self.wait(0.5)
