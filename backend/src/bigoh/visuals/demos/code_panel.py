from manim import LEFT, RIGHT, UP

from bigoh.visuals import theme
from bigoh.visuals.code_panel import CodePanel
from bigoh.visuals.text import sans

TWO_SUM = """class Solution:
    def twoSum(self, nums: list[int], target: int) -> list[int]:
        seen = {}  # value -> index
        for i, x in enumerate(nums):
            need = target - x
            if need in seen:
                return [seen[need], i]
            seen[x] = i
        return []
"""


class CodePanelDemo(theme.BigOhScene):
    def construct(self) -> None:
        traced = CodePanel(TWO_SUM, max_width=6.3).to_edge(LEFT, buff=0.5).shift(UP * 0.3)
        walkthrough = CodePanel(TWO_SUM, max_width=6.3, hidden=True).to_edge(RIGHT, buff=0.5)
        walkthrough.shift(UP * 0.3)
        caption = sans("focus follows the trace · reveal in chunks", size=theme.TEXT_CAPTION)
        caption.to_edge(UP, buff=0.6)
        self.add(traced, walkthrough, caption)

        for line in (3, 4, 5, 6, 8, 4, 5, 6, 7):
            self.play(traced.focus(line))
        self.play(walkthrough.reveal([1, 2]))
        self.play(walkthrough.reveal([3, 4, 5]))
        self.play(walkthrough.reveal([6, 7]))
        self.wait(0.5)
