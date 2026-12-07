"""Regenerate tests/fixtures/traces/*.json from the hand-written fixture lessons.

    uv run python tests/fixtures/make_traces.py

Runs the recorder in-process. That is acceptable ONLY because fixture lessons
are hand-written and reviewed; lesson code from the LLM is traced in the sandbox.
"""

from __future__ import annotations

import json
from pathlib import Path

from bigoh.lesson import Lesson
from bigoh.lesson.code import entry_method
from bigoh.trace.models import Trace, TraceSet
from bigoh.trace.recorder import record

HERE = Path(__file__).parent


def trace_lesson(lesson: Lesson) -> TraceSet:
    traces: list[Trace] = []
    for n, approach in enumerate(lesson.approaches):
        entry = entry_method(approach.code, list(lesson.example))
        raw = record(approach.code, entry, lesson.example, [b.var for b in approach.bindings])
        traces.append(Trace.model_validate({"approach": n, "entry": entry, **raw}))
    return TraceSet(problem_id=lesson.problem_id, traces=traces)


def main() -> None:
    for path in sorted((HERE / "lessons").glob("*.json")):
        lesson = Lesson.model_validate_json(path.read_text())
        out = HERE / "traces" / path.name
        data = trace_lesson(lesson).model_dump(mode="json")
        out.write_text(json.dumps(data, separators=(",", ":")) + "\n")
        steps = [len(t["steps"]) for t in data["traces"]]
        print(f"{out.relative_to(HERE)}: steps per approach {steps}")


if __name__ == "__main__":
    main()
