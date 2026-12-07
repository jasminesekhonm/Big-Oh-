"""Record what a solution's bound variables do while it runs.

This module is meant to run inside the sandbox (M2), so it uses only the
standard library and returns plain JSON-ready dicts. Never call record() on
LLM-written code outside the sandbox.

Model: every sys.settrace event (call / line / return) in a frame of the
solution's code is a raw event with a snapshot of the bound variables visible
in that frame. A snapshot is the state *before* the event's line runs.
Consecutive line events whose snapshots are equal are merged into one step that
keeps the *last* line: the line whose execution causes the next change.
Call and return events always stay separate steps (recursion structure).

Sandbox entry point: the trace stage copies this one file into the job
directory and runs `python -I -B recorder.py job.json out/traces.json`.
job.json is {"example": {...}, "approaches": [{"approach", "entry", "code",
"bind_vars"}, ...]}; the output is {"traces": [<record() dict + approach,
entry>, ...]}. Everything in it is untrusted until the host validates it.
"""

from __future__ import annotations

import copy
import json
import math
import sys
from collections.abc import Iterable
from types import FrameType
from typing import Any

FILENAME = "<solution>"

# What LeetCode's Python environment has in scope. Kept identical to
# verify/harness.py's PRELUDE (test_trace checks); both files must stay standalone.
PRELUDE = """
from typing import *
import collections, heapq, math, bisect, itertools, functools, string, re, operator
from collections import *
from heapq import *
from functools import *
from itertools import *
from math import *
from bisect import *
"""
MAX_EVENTS = 5000
MAX_ITEMS = 2000  # per variable, after encoding; bigger values become a marker
MAX_DEPTH = 64  # recursion depth to record


class _Stop(Exception):
    pass


def encode(value: Any, budget: list[int] | None = None) -> Any:
    """A JSON-ready, deterministic encoding of a Python value.

    dict → {"__map__": [[k, v], ...]} in insertion order (JSON object keys would
    turn ints into strings); set → {"__set__": [...]} sorted, because set
    iteration order of strings changes between processes; non-finite floats →
    {"__float__": "inf"}; anything else unknown → {"__repr__": "..."}.
    """
    budget = budget if budget is not None else [MAX_ITEMS]
    budget[0] -= 1
    if budget[0] < 0:
        raise OverflowError
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__float__": repr(value)}
    if isinstance(value, (list, tuple)):
        return [encode(v, budget) for v in value]  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, dict):
        return {"__map__": [[encode(k, budget), encode(v, budget)] for k, v in value.items()]}  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, (set, frozenset)):
        items = [encode(v, budget) for v in value]  # pyright: ignore[reportUnknownVariableType]
        return {"__set__": sorted(items, key=lambda x: (type(x).__name__, repr(x)))}
    return {"__repr__": repr(value)[:80]}


def _snapshot(frame: FrameType, names: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    local = frame.f_locals
    for name in names:
        if name in local:
            try:
                out[name] = encode(copy.deepcopy(local[name]))
            except OverflowError:
                out[name] = {"__too_big__": True}
            except Exception as e:  # uncopyable value
                out[name] = {"__repr__": f"<{type(e).__name__}>"}
    return out


def record(
    code: str,
    entry: str,
    example: dict[str, Any],
    bind_vars: list[str],
    *,
    max_events: int = MAX_EVENTS,
) -> dict[str, Any]:
    """Run Solution().<entry>(**example) and return the trace as a plain dict."""
    namespace: dict[str, Any] = {"__name__": FILENAME}
    exec(PRELUDE, namespace)
    exec(compile(code, FILENAME, "exec"), namespace)
    method = getattr(namespace["Solution"](), entry)

    raw: list[dict[str, Any]] = []
    depth = [0]
    truncated = False

    def tracer(frame: FrameType, event: str, arg: Any) -> Any:
        if frame.f_code.co_filename != FILENAME:
            return None
        if event == "call":
            depth[0] += 1
        if event in ("call", "line", "return") and depth[0] <= MAX_DEPTH:
            if len(raw) >= max_events:
                raise _Stop
            entry_: dict[str, Any] = {
                "event": event,
                "line": frame.f_lineno,
                "depth": depth[0],
                "vars": _snapshot(frame, bind_vars),
            }
            if event == "return":
                try:
                    entry_["ret"] = encode(copy.deepcopy(arg))
                except Exception:
                    entry_["ret"] = {"__repr__": "<unencodable>"}
            raw.append(entry_)
        if event == "return":
            depth[0] -= 1
        return tracer

    result: Any = None
    error: str | None = None
    sys.settrace(tracer)
    try:
        result = method(**copy.deepcopy(example))
    except _Stop:
        truncated = True
    except Exception as e:  # the solution itself crashed: report, don't hide
        error = f"{type(e).__name__}: {e}"
    finally:
        sys.settrace(None)

    return {
        "result": encode(result) if error is None and not truncated else None,
        "truncated": truncated,
        "error": error,
        "raw_lines": [r["line"] if r["event"] == "line" else 0 for r in raw],
        "steps": merge(raw),
    }


def merge(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge runs of line events with identical snapshots (see module docstring)."""
    steps: list[dict[str, Any]] = []
    for i, r in enumerate(raw):
        prev = steps[-1] if steps else None
        if (
            prev is not None
            and r["event"] == "line"
            and prev["event"] == "line"
            and prev["depth"] == r["depth"]
            and prev["vars"] == r["vars"]
        ):
            prev["line"] = r["line"]
            prev["raw"][1] = i
            continue
        steps.append(
            {
                "i": len(steps),
                "event": r["event"],
                "line": r["line"],
                "depth": r["depth"],
                "vars": r["vars"],
                "raw": [i, i],
                **({"ret": r["ret"]} if "ret" in r else {}),
            }
        )
    return steps


def run_job(job: dict[str, Any]) -> dict[str, Any]:
    """Trace every approach of a job (see module docstring) in this process."""
    traces: list[dict[str, Any]] = []
    for a in job["approaches"]:
        raw = record(a["code"], a["entry"], job["example"], a["bind_vars"])
        traces.append({"approach": a["approach"], "entry": a["entry"], **raw})
    return {"traces": traces}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: recorder.py JOB_JSON OUT_JSON", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        job = json.load(f)
    out = run_job(job)
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
