from manim import DOWN, LEFT, UP

from bigoh.visuals import theme
from bigoh.visuals.complexity import ApproachComplexity, ComplexityCard
from bigoh.visuals.counter import OpCounter
from bigoh.visuals.text import sans


class ComplexityCardDemo(theme.BigOhScene):
    def construct(self) -> None:
        card = ComplexityCard(
            [
                ApproachComplexity("Brute force", "O(n^2)", "O(1)"),
                ApproachComplexity("Sort + two pointers", "O(n log n)", "O(n)"),
                ApproachComplexity("One-pass hash map", "O(n)", "O(n)"),
            ]
        )
        card.move_to(DOWN * 0.3)
        caption = sans("Complexity showdown", size=theme.TEXT_CAPTION).to_edge(UP, buff=0.6)
        self.add(card, caption)
        for i in range(3):
            self.play(card.present(i))
        self.play(card.crown(2))
        self.wait(0.5)


class OpCounterDemo(theme.BigOhScene):
    def construct(self) -> None:
        brute = OpCounter("pair checks")
        fast = OpCounter("lookups")
        brute.move_to(UP * 0.5)
        fast.next_to(brute, DOWN, buff=0.5, aligned_edge=LEFT)
        caption = sans("n = 1,000", size=theme.TEXT_CAPTION).to_edge(UP, buff=0.8)
        self.add(brute, fast, caption)
        self.play(brute.tick(499_500, run_time=2), fast.tick(1_000, run_time=2))
        self.wait(0.5)
