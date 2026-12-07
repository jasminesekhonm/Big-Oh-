"""The trace stage: Lesson → TraceSet, by running the recorder inside the sandbox.

The host builds a job from the lesson (static analysis only), ships recorder.py
plus job.json into the sandbox, and validates what comes back. The recorder's
output is untrusted: the solution code ran in the same process and could have
written anything, so it goes through the Pydantic models before use.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from bigoh.lesson import Lesson
from bigoh.lesson.code import entry_method
from bigoh.sandbox import TIMEOUT_TRACE_S, SandboxRunner
from bigoh.trace import recorder
from bigoh.trace.models import TraceSet

RECORDER_SOURCE = Path(recorder.__file__).read_text(encoding="utf-8")
SANDBOX_PYTHON = "python"
OUTPUT = "traces.json"


class TraceError(RuntimeError):
    pass


def build_job(lesson: Lesson) -> dict[str, Any]:
    """The recorder's job.json for a lesson (no code runs here)."""
    keys = list(lesson.example)
    return {
        "example": lesson.example,
        "approaches": [
            {
                "approach": n,
                "entry": entry_method(a.code, keys),
                "code": a.code,
                "bind_vars": [b.var for b in a.bindings],
            }
            for n, a in enumerate(lesson.approaches)
        ],
    }


def parse_output(lesson: Lesson, data: Any) -> TraceSet:
    """Validate the recorder's output against the lesson it was made for."""
    try:
        traces = TraceSet.model_validate({"problem_id": lesson.problem_id, **data})
    except (ValidationError, TypeError) as e:
        raise TraceError(f"recorder output is invalid: {e}") from e
    got = [t.approach for t in traces.traces]
    if got != list(range(len(lesson.approaches))):
        raise TraceError(f"recorder returned traces for approaches {got}")
    return traces


def trace_lesson(
    lesson: Lesson,
    runner: SandboxRunner,
    image: str,
    *,
    timeout_s: float = TIMEOUT_TRACE_S,
) -> TraceSet:
    job = build_job(lesson)
    result = runner.run(
        image,
        [SANDBOX_PYTHON, "-I", "-B", "recorder.py", "job.json", f"out/{OUTPUT}"],
        {"recorder.py": RECORDER_SOURCE, "job.json": json.dumps(job)},
        timeout_s,
    )
    if result.timed_out:
        raise TraceError(f"tracing timed out after {timeout_s:g}s")
    if result.exit_code != 0:
        raise TraceError(f"recorder exited {result.exit_code}: {result.stderr.strip()[-2000:]}")
    raw = result.out_files.get(OUTPUT)
    if raw is None:
        raise TraceError("recorder wrote no output")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise TraceError(f"recorder output is not JSON: {e}") from e
    return parse_output(lesson, data)
