"""The Lesson schema: the contract between planner, verifier, tracer, composer and frontend.

Lessons come from an LLM, so every model forbids unknown fields and validates
everything that can be checked without running code. Changing anything here
means bumping LESSON_SCHEMA_VERSION.
"""

from __future__ import annotations

import ast
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bigoh.lesson.code import SolutionCodeError, analyze_solution
from bigoh.lesson.versions import LESSON_SCHEMA_VERSION

MAX_EXAMPLE_LEN = 8
MAX_CAPTION_WORDS = 8
MAX_NARRATION_SENTENCES = 2
MAX_SUMMARY_WORDS = 60

ViewKind = Literal[
    "array", "pointer", "hashmap", "set", "stack", "queue", "heap",
    "linked_list", "tree", "graph", "grid", "string", "scalar",
]  # fmt: skip

_SENTENCE_END = re.compile(r"[.!?]+(?:\s+|$)")
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _word_count(s: str) -> int:
    return len(s.split())


def _sentence_count(s: str) -> int:
    parts = [p for p in _SENTENCE_END.split(s.strip()) if p.strip()]
    return len(parts)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Complexity(_Model):
    big_o: str = Field(description='Big-O expression, e.g. "O(n^2)". Rendered as math.')
    why: str = Field(description='One sentence, e.g. "two nested loops over n elements".')

    @field_validator("big_o")
    @classmethod
    def _looks_like_big_o(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("O(") and v.endswith(")")):
            raise ValueError(f'big_o must look like "O(...)", got {v!r}')
        return v


class Binding(_Model):
    """How to draw one variable of the solution."""

    var: str = Field(description='Local variable or parameter name, e.g. "nums", "i", "seen".')
    view: ViewKind
    of: str | None = Field(
        default=None,
        description="Pointers only: the bound array or string variable this index points into.",
    )
    label: str | None = None

    @field_validator("var", "of")
    @classmethod
    def _identifier(cls, v: str | None) -> str | None:
        if v is not None and not _IDENTIFIER.match(v):
            raise ValueError(f"{v!r} is not a valid Python identifier")
        return v

    @model_validator(mode="after")
    def _of_only_for_pointers(self) -> Binding:
        if self.view == "pointer" and self.of is None:
            raise ValueError(f"pointer binding {self.var!r} needs `of`")
        if self.view != "pointer" and self.of is not None:
            raise ValueError(f"only pointer bindings take `of` ({self.var!r} is {self.view})")
        return self


class LineHit(_Model):
    """One execution of one source line: "the 3rd time line 5 runs".

    Hits are counted over the raw `line` events of the traced call (every frame,
    including recursive calls), before the recorder merges unchanged steps. After
    tracing, the aligner resolves a LineHit to the merged trace step that
    contains that event.
    """

    line: int = Field(ge=1, description="1-based line number in this approach's code.")
    hit: int | Literal["last"] = Field(
        default=1,
        description='Which execution of the line: 1 for the first time it runs, or "last".',
    )

    @field_validator("hit")
    @classmethod
    def _positive(cls, v: int | Literal["last"]) -> int | Literal["last"]:
        if isinstance(v, int) and v < 1:
            raise ValueError("hit counts from 1")
        return v


class StepSpan(_Model):
    """The stretch of execution a beat animates, from `start` to `end` inclusive."""

    start: LineHit
    end: LineHit


class Beat(_Model):
    narration: str = Field(description="At most 2 spoken sentences.")
    caption: str | None = Field(default=None, description="At most 8 words on screen.")
    span: StepSpan | None = Field(
        default=None,
        description="The execution this beat animates. None for a beat with no trace "
        "(an idea or a conclusion).",
    )
    speed: Literal["normal", "fast"] = "normal"

    @field_validator("narration")
    @classmethod
    def _short_narration(cls, v: str) -> str:
        n = _sentence_count(v)
        if n == 0:
            raise ValueError("narration is empty")
        if n > MAX_NARRATION_SENTENCES:
            raise ValueError(f"narration has {n} sentences; at most {MAX_NARRATION_SENTENCES}")
        return v

    @field_validator("caption")
    @classmethod
    def _short_caption(cls, v: str | None) -> str | None:
        if v is not None and _word_count(v) > MAX_CAPTION_WORDS:
            raise ValueError(f"caption {v!r} is longer than {MAX_CAPTION_WORDS} words")
        return v


class Approach(_Model):
    name: str = Field(description='e.g. "Brute force", "One-pass hash map".')
    idea: str = Field(description="The intuition in 1 or 2 sentences.")
    bottleneck: str | None = Field(
        description="The exact repeated work the next approach removes. None on the last approach."
    )
    time: Complexity
    space: Complexity
    code: str = Field(description="Python using LeetCode's `class Solution` signature.")
    bindings: list[Binding] = Field(min_length=1)
    beats: list[Beat] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent_with_code(self) -> Approach:
        try:
            info = analyze_solution(self.code)
        except SolutionCodeError as e:
            raise ValueError(f"approach {self.name!r}: {e}") from e

        by_var = {b.var: b for b in self.bindings}
        if len(by_var) != len(self.bindings):
            raise ValueError(f"approach {self.name!r}: a variable is bound more than once")
        for b in self.bindings:
            if b.var not in info.names:
                raise ValueError(f"approach {self.name!r}: bound variable {b.var!r} is not in code")
            if b.of is not None:
                target = by_var.get(b.of)
                if target is None or target.view not in ("array", "string"):
                    raise ValueError(
                        f"approach {self.name!r}: pointer {b.var!r} must point into a bound "
                        f"array or string, not {b.of!r}"
                    )

        for i, beat in enumerate(self.beats, 1):
            if beat.span is None:
                continue
            for end in (beat.span.start, beat.span.end):
                if end.line not in info.statement_lines:
                    raise ValueError(
                        f"approach {self.name!r}, beat {i}: line {end.line} does not start a "
                        f"statement inside a Solution method, so it never runs on its own"
                    )
        return self


def _top_level_function(code: str, name: str, params: tuple[str, ...], what: str) -> None:
    """Statically check that `code` parses and defines def name(*params) at top level."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ValueError(f"{what} does not parse: {e.msg} (line {e.lineno})") from e
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            got = tuple(a.arg for a in node.args.args)
            if got != params:
                raise ValueError(f"{what}: {name} must take {params}, not {got}")
            return
    raise ValueError(f"{what} must define a top-level function {name}{params}")


class TestSpec(_Model):
    """How the verifier tests an approach beyond LeetCode's own examples.

    The generator runs only inside the sandbox. It must produce inputs that satisfy
    the problem's guarantees (e.g. Two Sum: exactly one answer), because random
    inputs that break them make correct solutions disagree.
    """

    __test__ = False  # not a pytest test class

    generator: str = Field(
        description="Python source defining generate(rng, n) -> dict: one valid input whose "
        "main dimension is about n (rng is a random.Random). Keys are the Solution "
        "method's parameter names, values in LeetCode's encoding. Standard library only."
    )
    compare: Literal["exact", "unordered", "float", "checker"] = Field(
        default="exact",
        description="exact: outputs must be equal. unordered: the output is a list whose "
        "order doesn't matter. float: numbers within 1e-5. checker: several answers are "
        "valid ('return any'); check() decides.",
    )
    checker: str | None = Field(
        default=None,
        description="Only with compare='checker': Python source defining "
        "check(args, output) -> bool, true when output is a valid answer for args.",
    )

    @model_validator(mode="after")
    def _static_checks(self) -> TestSpec:
        _top_level_function(self.generator, "generate", ("rng", "n"), "tests.generator")
        if self.compare == "checker":
            if self.checker is None:
                raise ValueError("compare='checker' needs a checker")
            _top_level_function(self.checker, "check", ("args", "output"), "tests.checker")
        elif self.checker is not None:
            raise ValueError("a checker is only used with compare='checker'")
        return self


class Lesson(_Model):
    schema_version: int
    problem_id: int = Field(ge=1)
    summary: str = Field(description="In our own words, at most 60 words. Never LeetCode's text.")
    example: dict[str, Any] = Field(
        description="Small animation input (every list or string has at most 8 items). Keys "
        "are exactly the Solution method's parameter names, values in LeetCode's encoding."
    )
    approaches: list[Approach] = Field(
        min_length=2, max_length=3, description="Ordered from worst to best complexity."
    )
    takeaway: str = Field(description='The reusable pattern, e.g. "complement lookup".')
    tests: TestSpec
    custom_scene: bool = Field(
        default=False,
        description="Escape hatch for visuals no primitive covers. Not supported before M5.",
    )
    degraded: bool = False

    @field_validator("schema_version")
    @classmethod
    def _current_schema(cls, v: int) -> int:
        if v != LESSON_SCHEMA_VERSION:
            raise ValueError(f"schema_version {v} is not the current {LESSON_SCHEMA_VERSION}")
        return v

    @field_validator("summary")
    @classmethod
    def _short_summary(cls, v: str) -> str:
        if _word_count(v) > MAX_SUMMARY_WORDS:
            raise ValueError(f"summary is longer than {MAX_SUMMARY_WORDS} words")
        return v

    @field_validator("example")
    @classmethod
    def _small_example(cls, v: dict[str, Any]) -> dict[str, Any]:
        if not v:
            raise ValueError("example is empty")

        def check(x: Any, path: str) -> None:
            if isinstance(x, (list, str)) and len(x) > MAX_EXAMPLE_LEN:  # pyright: ignore[reportUnknownArgumentType]
                raise ValueError(f"example {path} has {len(x)} items; at most {MAX_EXAMPLE_LEN}")  # pyright: ignore[reportUnknownArgumentType]
            if isinstance(x, list):
                for i, item in enumerate(x):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
                    check(item, f"{path}[{i}]")

        for key, value in v.items():
            check(value, key)
        return v

    @model_validator(mode="after")
    def _cross_checks(self) -> Lesson:
        *earlier, last = self.approaches
        for a in earlier:
            if not a.bottleneck:
                raise ValueError(f"approach {a.name!r} needs a bottleneck (only the last has none)")
        if last.bottleneck is not None:
            raise ValueError(f"the last approach {last.name!r} must have bottleneck=None")

        params = tuple(sorted(self.example))
        for a in self.approaches:
            methods = analyze_solution(a.code).methods
            if not any(tuple(sorted(p)) == params for p in methods.values()):
                raise ValueError(
                    f"approach {a.name!r}: no Solution method takes exactly the example's "
                    f"parameters {list(params)}"
                )
        return self
