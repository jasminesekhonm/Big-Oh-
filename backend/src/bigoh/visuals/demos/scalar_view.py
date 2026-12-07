from manim import DOWN, LEFT, UP, VGroup

from bigoh.visuals import theme
from bigoh.visuals.scalar import ScalarView
from bigoh.visuals.text import sans


class ScalarViewDemo(theme.BigOhScene):
    def construct(self) -> None:
        lowest = ScalarView("cheapest so far", 5)
        best = ScalarView("best profit", 0)
        need = ScalarView("need", None, mono_label=True)
        group = VGroup(lowest, best, need).arrange(DOWN, buff=0.4, aligned_edge=LEFT)
        caption = sans("Scalars change in place", size=theme.TEXT_CAPTION)
        caption.next_to(group, UP, buff=0.8)
        self.add(group, caption)

        self.play(lowest.set_value(2))
        self.play(best.set_value(4), best.highlight(theme.GOOD))
        self.play(need.set_value(1_000_000))
        self.play(lowest.set_value(1))
        self.wait(0.5)
