from manim import UP

from bigoh.visuals import theme
from bigoh.visuals.array import ArrayView
from bigoh.visuals.pointer import PointerView
from bigoh.visuals.text import sans


class PointerViewDemo(theme.BigOhScene):
    def construct(self) -> None:
        arr = ArrayView([3, 8, 1, 6, 4], label="nums")
        i = PointerView(arr, 0, label="i")
        j = PointerView(arr, 1, label="j", color=theme.ACCENT, lane=1)
        caption = sans("Two pointers, one above and one below", size=theme.TEXT_CAPTION)
        caption.next_to(arr, UP, buff=1.6)
        self.add(arr, i, j, caption)

        self.play(j.point_to(2))
        self.play(j.point_to(4))
        self.play(i.point_to(3), arr.highlight(3))
        self.play(j.point_to(3))  # same index as i: both stay readable
        self.play(j.point_to(5, color=theme.MUTED))  # one past the end
        self.wait(0.5)
