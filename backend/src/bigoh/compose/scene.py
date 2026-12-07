"""LessonScene: a whole video from a Lesson and its traces. Deterministic, no LLM, no network.

Sections follow CLAUDE.md's video structure, each one a Manim section (chapter).
A generated scene.py only subclasses this and points it at its input files.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, ClassVar

from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UL,
    UP,
    Animation,
    FadeIn,
    FadeOut,
    Mobject,
    VGroup,
    VMobject,
    config,
)

from bigoh.compose.code_display import compact_signatures
from bigoh.compose.layout import Region, display, make_view, natural_width
from bigoh.compose.layout_check import check_frame
from bigoh.compose.stage import Stage
from bigoh.leetcode.models import Problem
from bigoh.lesson import Beat, Binding, Lesson
from bigoh.trace.align import resolve_span
from bigoh.trace.models import Trace, TraceSet
from bigoh.visuals import theme
from bigoh.visuals.array import ArrayView
from bigoh.visuals.code_panel import CodePanel
from bigoh.visuals.complexity import ApproachComplexity, ComplexityCard, big_o_mobject
from bigoh.visuals.counter import OpCounter
from bigoh.visuals.text import fit, mono, sans

WORDS_PER_SECOND = 2.5  # narration pace until TTS durations drive timing (M5)
FAST_TRANSITIONS = 10  # a fast-forward beat shows at most this many states
MIN_CODE_WIDTH = 6.2
MAX_CODE_WIDTH = 8.4
MIN_DATA_WIDTH = 4.0
PANEL_GAP = 0.5


class LayoutError(RuntimeError):
    pass


def speaking_time(text: str) -> float:
    return len(text.split()) / WORDS_PER_SECOND


SAFE_WIDTH = 14.2 - 2 * theme.SAFE_MARGIN - 0.2
"""Widest any free text (LLM-written) may be: the frame minus both safe margins."""


def wrap(text: str, width: int = 44) -> str:
    lines: list[str] = []
    line = ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return "\n".join(lines)


class LessonScene(theme.BigOhScene):
    lesson_path: ClassVar[str] = ""
    traces_path: ClassVar[str] = ""
    problem_path: ClassVar[str] = ""  # optional
    strict_layout: ClassVar[bool] = True  # raise on a layout violation instead of collecting it

    layout_problems: list[str]

    def construct(self) -> None:
        self.lesson = Lesson.model_validate_json(Path(self.lesson_path).read_text())
        traces = TraceSet.model_validate_json(Path(self.traces_path).read_text())
        if traces.problem_id != self.lesson.problem_id or len(traces.traces) != len(
            self.lesson.approaches
        ):
            raise ValueError("traces.json does not belong to this lesson")
        self.traces: list[Trace] = traces.traces
        self.problem = (
            Problem.model_validate_json(Path(self.problem_path).read_text())
            if self.problem_path
            else None
        )
        self.layout_problems = []

        self.title_card()
        self.problem_in_pictures()
        for k in range(len(self.lesson.approaches)):
            self.approach_section(k)
            if self.lesson.approaches[k].bottleneck:
                self.bottleneck_section(k)
        self.showdown()
        self.code_walkthrough()
        self.takeaway()

    # ── helpers ──────────────────────────────────────────────────────────────
    def chapter(self, name: str) -> None:
        self.next_section(name)

    def clear_screen(self) -> None:
        if self.mobjects:
            self.play(*(FadeOut(m) for m in self.mobjects), run_time=theme.T_FAST)

    def hold(self, narration: str, spent: float = 0.0) -> None:
        """Wait until the narration would be finished, after `spent` seconds of animation."""
        self.wait(max(0.4, speaking_time(narration) - spent))

    def still(self) -> None:
        """A frame that must make sense as a still image: check the layout."""
        problems = check_frame(self.mobjects)
        if problems and self.strict_layout:
            raise LayoutError("; ".join(problems))
        self.layout_problems += problems

    def caption(self, text: str | None) -> Mobject | None:
        if not text:
            return None
        cap = fit(sans(text, size=theme.TEXT_CAPTION, color=theme.INK), SAFE_WIDTH)
        cap.to_edge(DOWN, buff=theme.SAFE_MARGIN + 0.05)
        return cap

    def heading(self, text: str, color: theme.ManimColor = theme.INK) -> Mobject:
        h = fit(sans(text, size=34, color=color, bold=True), SAFE_WIDTH - 0.2)
        return h.to_corner(UL, buff=theme.SAFE_MARGIN + 0.1)

    # ── sections ─────────────────────────────────────────────────────────────
    def title_card(self) -> None:
        self.chapter("Title")
        p = self.problem
        number = mono(f"#{self.lesson.problem_id}", size=40, color=theme.MUTED)
        title = sans(p.title if p else f"Problem {self.lesson.problem_id}", size=theme.TEXT_TITLE)
        if title.width > 12:
            title.scale_to_fit_width(12)
        parts: list[VMobject] = [number, title]
        if p:
            meta = " · ".join([p.difficulty, *p.tags[:3]])
            parts.append(sans(meta, size=theme.TEXT_LABEL, color=theme.MUTED))
        card = VGroup(*parts).arrange(DOWN, buff=0.35)
        self.play(FadeIn(card, shift=UP * 0.2))
        self.still()
        self.wait(2.0)
        self.clear_screen()

    def problem_in_pictures(self) -> None:
        self.chapter("The problem")
        rows: list[VMobject] = []
        for name, value in self.lesson.example.items():
            view_kind = "array" if isinstance(value, list) else "scalar"
            rows.append(make_view(Binding(var=name, view=view_kind), value))
        result = self.traces[-1].result
        answer = make_answer(result)
        inputs = VGroup(*rows).arrange(DOWN, buff=0.6, aligned_edge=LEFT)
        label_in = sans("input", size=theme.TEXT_LABEL, color=theme.MUTED)
        label_out = sans("answer", size=theme.TEXT_LABEL, color=theme.MUTED)
        block = VGroup(
            VGroup(label_in, inputs).arrange(DOWN, buff=0.35, aligned_edge=LEFT),
            VGroup(label_out, answer).arrange(DOWN, buff=0.35, aligned_edge=LEFT),
        ).arrange(RIGHT, buff=1.4, aligned_edge=UP)
        if block.width > 12.5:
            block.scale_to_fit_width(12.5)
        block.move_to(UP * 0.2)
        self.play(FadeIn(block[0], shift=UP * 0.2))
        self.play(FadeIn(block[1], shift=LEFT * 0.2))
        self.still()
        self.hold(self.lesson.summary, spent=1.0)
        self.clear_screen()

    def approach_section(self, k: int) -> None:
        a = self.lesson.approaches[k]
        trace = self.traces[k]
        self.chapter(f"{k + 1}. {a.name}")
        head = self.heading(f"{k + 1} · {a.name}")
        # The code panel gets whatever width the data doesn't need.
        snapshots = [s.vars for s in trace.steps]
        data_w = max(natural_width(a.bindings, snapshots), MIN_DATA_WIDTH)
        usable = config.frame_width - 2 * theme.SAFE_MARGIN - PANEL_GAP
        code_w = min(MAX_CODE_WIDTH, max(MIN_CODE_WIDTH, usable - data_w))
        code = CodePanel(compact_signatures(a.code), max_width=code_w, max_height=5.3)
        code.to_edge(RIGHT, buff=theme.SAFE_MARGIN).set_y(0.05)
        region = Region(
            left=-7.11 + theme.SAFE_MARGIN,
            right=code.get_left()[0] - PANEL_GAP,
            top=head.get_bottom()[1] - 0.45,
            bottom=-2.75,
        )
        stage = Stage(a, snapshots, region)
        self.play(FadeIn(head), FadeIn(code))
        first = stage.transition(trace.steps[0].vars)
        if first:
            self.play(*first)
        self.still()
        self.hold(a.idea, spent=1.0)

        self.counter: OpCounter | None = None
        for beat in a.beats:
            self.play_beat(beat, stage, code, trace)

        # Its complexity, before moving on.
        badge = VGroup(
            sans("time", size=theme.TEXT_LABEL, color=theme.MUTED),
            big_o_mobject(a.time.big_o, size=34),
            sans("space", size=theme.TEXT_LABEL, color=theme.MUTED),
            big_o_mobject(a.space.big_o, size=34),
        ).arrange(RIGHT, buff=0.3)
        badge.to_edge(DOWN, buff=theme.SAFE_MARGIN + 0.05)
        self.play(*stage.clear_reads(), code.unfocus(), FadeIn(badge, shift=UP * 0.15))
        self.still()
        self.hold(f"{a.time.why}. {a.space.why}.", spent=0.5)
        self.clear_screen()

    def play_beat(self, beat: Beat, stage: Stage, code: CodePanel, trace: Trace) -> None:
        start_time = self.time
        cap = self.caption(beat.caption)
        if cap is not None:
            self.play(FadeIn(cap, shift=UP * 0.1), run_time=theme.T_FAST)
        if beat.span is not None:
            first, last = resolve_span(beat.span, trace)
            self.catch_up(stage, trace, first)
            if beat.speed == "normal":
                self.run_normal(stage, code, trace, first, last)
            else:
                self.run_fast(stage, code, trace, first, last)
        self.still()
        self.hold(beat.narration, spent=self.time - start_time)
        if cap is not None:
            self.play(FadeOut(cap), run_time=theme.T_FAST)

    def catch_up(self, stage: Stage, trace: Trace, step: int) -> None:
        """Jump to a beat's first step if earlier steps weren't animated."""
        target = trace.steps[step].vars
        if stage.vars != target:
            anims = stage.transition(target)
            if anims:
                self.play(*anims, run_time=theme.T_FAST)

    def run_normal(
        self, stage: Stage, code: CodePanel, trace: Trace, first: int, last: int
    ) -> None:
        """Every line of every step: focus it, show what it reads, then its effect."""
        for k in range(first, last + 1):
            step = trace.steps[k]
            lines = [ln for ln in trace.raw_lines[step.raw[0] : step.raw[1] + 1] if ln]
            for ln in lines or [step.line]:
                self.play(code.focus(ln), *stage.line(ln), run_time=theme.T_NORMAL)
            if k + 1 < len(trace.steps):
                anims = stage.transition(trace.steps[k + 1].vars)
                if anims:
                    self.play(*anims)

    def run_fast(self, stage: Stage, code: CodePanel, trace: Trace, first: int, last: int) -> None:
        """At most FAST_TRANSITIONS states, with an OpCounter of lines executed."""
        end = min(last + 1, len(trace.steps) - 1)
        stride = max(1, math.ceil((end - first) / FAST_TRANSITIONS))
        if self.counter is None:
            self.counter = OpCounter("lines run")
            # Place it so its *largest* value still fits: the number grows rightward.
            widest = OpCounter("lines run", sum(1 for ln in trace.raw_lines if ln))
            widest.to_edge(RIGHT, buff=theme.SAFE_MARGIN).match_y(self.mobjects[0])
            self.counter.align_to(widest, LEFT).match_y(widest)
            self.play(FadeIn(self.counter), *stage.clear_reads(), run_time=theme.T_FAST)
        for k in range(first, end, stride):
            target = min(k + stride, end)
            executed = sum(1 for ln in trace.raw_lines[: trace.steps[target].raw[0]] if ln)
            anims: list[Animation] = [
                code.focus(trace.steps[target].line),
                *stage.transition(trace.steps[target].vars),
                self.counter.tick(executed, run_time=theme.T_FAST),
            ]
            self.play(*anims, run_time=theme.T_FAST)

    def bottleneck_section(self, k: int) -> None:
        a = self.lesson.approaches[k]
        assert a.bottleneck is not None
        self.chapter("The bottleneck")
        head = self.heading("The bottleneck", theme.ACCENT)
        cost = big_o_mobject(a.time.big_o, size=96, color=theme.BAD)
        why = fit(
            sans(wrap(a.time.why, 52), size=theme.TEXT_CAPTION, color=theme.MUTED), SAFE_WIDTH
        )
        VGroup(cost, why).arrange(DOWN, buff=0.4).move_to(UP * 0.2)
        self.play(FadeIn(head), FadeIn(cost, scale=0.9))
        self.play(FadeIn(why, shift=UP * 0.1))
        self.still()
        self.hold(a.bottleneck, spent=1.0)
        self.clear_screen()

    def showdown(self) -> None:
        self.chapter("Complexity showdown")
        head = self.heading("Complexity showdown")
        card = ComplexityCard(
            [
                ApproachComplexity(a.name, a.time.big_o, a.space.big_o)
                for a in self.lesson.approaches
            ]
        )
        if card.width > 12.6:
            card.scale_to_fit_width(12.6)
        card.move_to(DOWN * 0.3)
        self.play(FadeIn(head), FadeIn(card))
        for i in range(len(self.lesson.approaches)):
            self.play(card.present(i))
        self.play(card.crown(len(self.lesson.approaches) - 1))
        self.still()
        self.wait(2.0)
        self.clear_screen()

    def code_walkthrough(self) -> None:
        best = self.lesson.approaches[-1]
        self.chapter("The code")
        head = self.heading(best.name)
        code = CodePanel(best.code, max_width=11.5, max_height=5.6, hidden=True).move_to(DOWN * 0.3)
        self.play(FadeIn(head), FadeIn(code))
        for chunk in code_chunks(best.code):
            self.play(code.reveal(chunk), run_time=theme.T_NORMAL)
            self.wait(1.2)
        self.still()
        self.wait(1.0)
        self.clear_screen()

    def takeaway(self) -> None:
        self.chapter("Takeaway")
        head = self.heading("Takeaway", theme.ACCENT)
        text = fit(sans(wrap(self.lesson.takeaway), size=36, color=theme.INK), SAFE_WIDTH)
        text.move_to(UP * 0.1)
        self.play(FadeIn(head), FadeIn(text, shift=UP * 0.15))
        self.still()
        self.hold(self.lesson.takeaway, spent=1.0)
        self.play(*(FadeOut(m) for m in self.mobjects))


def make_answer(result: Any) -> VMobject:
    """The expected output: what the optimal approach actually returned."""
    if isinstance(result, list):
        answer = ArrayView([display(v) for v in result], show_indices=False)  # pyright: ignore[reportUnknownVariableType]
        answer.cells.set_stroke(theme.GOOD)
        return answer
    return mono(str(display(result)), size=40, color=theme.GOOD)


def code_chunks(code: str, size: int = 3) -> list[list[int]]:
    """1-based line groups for the walkthrough: split at blank lines, at most `size` lines."""
    chunks: list[list[int]] = []
    current: list[int] = []
    for n, line in enumerate(code.rstrip("\n").split("\n"), 1):
        current.append(n)
        if not line.strip() or len(current) == size:
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    return chunks
