"""Run solutions on test inputs. Sandbox side: standard library only.

The verify stage copies this one file into the job directory and runs
`python -I -B harness.py job.json out/results.json`. It never decides pass or
fail: it reports what every approach returned on every input, and the host
compares. Everything in the output is untrusted until the host validates it.

job.json:
  param_types {name: LeetCode type}, return_type
  approaches [{approach, entry, code}]
  fixed [{args, source}]            LeetCode examples and the lesson's example
  generator, checker (source or null), seed, sizes [n, ...]
  time_limit_s                      per call; after a timeout, an approach skips every
                                    later case at least that large (fixed cases: all)
  timing null | {approach, sizes, time_limit_s}   for the complexity check
"""

# This file handles arbitrary values returned by untrusted code.
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false

from __future__ import annotations

import copy
import json
import math
import random
import signal
import sys
import time
from typing import Any

# What LeetCode's Python environment has in scope; solutions rely on it.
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


class ListNode:
    def __init__(self, val: Any = 0, next: Any = None) -> None:
        self.val = val
        self.next = next


class TreeNode:
    def __init__(self, val: Any = 0, left: Any = None, right: Any = None) -> None:
        self.val = val
        self.left = left
        self.right = right


class _TimeLimit(Exception):
    pass


def _alarm(signum: int, frame: Any) -> None:
    raise _TimeLimit


# ---------------------------------------------------------------- conversions


def to_list_node(values: list[Any]) -> ListNode | None:
    head: ListNode | None = None
    for v in reversed(values):
        head = ListNode(v, head)
    return head


def from_list_node(node: Any) -> list[Any]:
    out: list[Any] = []
    seen = 0
    while node is not None:
        out.append(node.val)
        node = node.next
        seen += 1
        if seen > 100_000:
            raise ValueError("linked list has a cycle or is too long")
    return out


def to_tree(values: list[Any]) -> TreeNode | None:
    """LeetCode level order with nulls: [1,null,2,3]."""
    if not values or values[0] is None:
        return None
    root = TreeNode(values[0])
    queue = [root]
    i = 1
    head = 0
    while i < len(values):
        node = queue[head]
        head += 1
        for side in ("left", "right"):
            if i < len(values) and values[i] is not None:
                child = TreeNode(values[i])
                setattr(node, side, child)
                queue.append(child)
            i += 1
    return root


def from_tree(root: Any) -> list[Any]:
    out: list[Any] = []
    queue = [root]
    head = 0
    while head < len(queue):
        node = queue[head]
        head += 1
        if node is None:
            out.append(None)
            continue
        out.append(node.val)
        queue.append(node.left)
        queue.append(node.right)
        if len(out) > 200_000:
            raise ValueError("tree is too large or cyclic")
    while out and out[-1] is None:
        out.pop()
    return out


def to_arg(value: Any, kind: str) -> Any:
    if kind == "ListNode":
        return to_list_node(value)
    if kind == "TreeNode":
        return to_tree(value)
    if kind == "ListNode[]":
        return [to_list_node(v) for v in value]
    if kind == "TreeNode[]":
        return [to_tree(v) for v in value]
    return copy.deepcopy(value)


def from_result(value: Any, kind: str) -> Any:
    if kind == "ListNode":
        return from_list_node(value)
    if kind == "TreeNode":
        return from_tree(value)
    if kind in ("ListNode[]", "TreeNode[]"):
        conv = from_list_node if kind == "ListNode[]" else from_tree
        return [conv(v) for v in value]
    return encode(value)


def encode(value: Any, depth: int = 0) -> Any:
    """JSON-safe: tuples and sets become lists, non-finite floats a marker."""
    if depth > 50:
        return {"__repr__": "<too deep>"}
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__float__": repr(value)}
    if isinstance(value, (list, tuple)):
        return [encode(v, depth + 1) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted((encode(v, depth + 1) for v in value), key=repr)
    if isinstance(value, dict):
        return {str(k): encode(v, depth + 1) for k, v in value.items()}
    return {"__repr__": repr(value)[:80]}


# ---------------------------------------------------------------- running


def load_namespace(code: str, filename: str) -> dict[str, Any]:
    ns: dict[str, Any] = {"ListNode": ListNode, "TreeNode": TreeNode, "__name__": filename}
    exec(PRELUDE, ns)
    exec(compile(code, filename, "exec"), ns)
    return ns


def call_once(
    method: Any, args: dict[str, Any], job: dict[str, Any], limit: float
) -> dict[str, Any]:
    types = job["param_types"]
    converted = {k: to_arg(v, types.get(k, "")) for k, v in args.items()}
    signal.setitimer(signal.ITIMER_REAL, limit)
    start = time.perf_counter()
    try:
        result = method(**converted)
        seconds = time.perf_counter() - start
    except _TimeLimit:
        return {"status": "timeout"}
    except RecursionError:
        return {"status": "error", "error": "RecursionError: maximum recursion depth exceeded"}
    except Exception as e:
        return {"status": "error", "error": f"{type(e).__name__}: {e}"[:300]}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    ret = job["return_type"]
    try:
        if ret == "void":  # in-place problems: the answer is the mutated first argument
            first = next(iter(converted))
            output = from_result(converted[first], types[first])
        else:
            output = from_result(result, ret)
    except Exception as e:
        return {"status": "error", "error": f"unconvertible result: {type(e).__name__}: {e}"}
    return {"status": "ok", "output": output, "seconds": round(seconds, 6)}


def generate_cases(job: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    try:
        ns = load_namespace(job["generator"], "<generator>")
        gen = ns["generate"]
        cases: list[dict[str, Any]] = []
        for i, n in enumerate(job["sizes"]):
            args = gen(random.Random(job["seed"] * 100_003 + i), n)
            if not isinstance(args, dict):
                return cases, f"generate() returned {type(args).__name__}, not dict"
            cases.append({"args": encode(args), "source": "generated", "n": n})
        return cases, None
    except Exception as e:
        return [], f"generator failed: {type(e).__name__}: {e}"[:300]


def run_job(job: dict[str, Any]) -> dict[str, Any]:
    signal.signal(signal.SIGALRM, _alarm)
    sys.setrecursionlimit(10_000)
    generated, generator_error = generate_cases(job)
    cases: list[dict[str, Any]] = [{**c, "n": None} for c in job["fixed"]] + generated

    checker = None
    checker_error = None
    if job.get("checker"):
        try:
            checker = load_namespace(job["checker"], "<checker>")["check"]
        except Exception as e:
            checker_error = f"checker failed to load: {type(e).__name__}: {e}"[:300]

    results: list[list[dict[str, Any]]] = []
    for a in job["approaches"]:
        try:
            method = getattr(load_namespace(a["code"], "<solution>")["Solution"](), a["entry"])
        except Exception as e:
            err = {"status": "error", "error": f"code failed to load: {type(e).__name__}: {e}"}
            results.append([dict(err) for _ in cases])
            continue
        row: list[dict[str, Any]] = []
        timed_out_at: float | None = None  # skip what can only be slower: keeps the budget
        for case in cases:
            size = case["n"] if case["n"] is not None else -1
            if timed_out_at is not None and size >= timed_out_at:
                row.append({"status": "skipped"})
                continue
            r = call_once(method, case["args"], job, job["time_limit_s"])
            if r["status"] == "timeout":
                timed_out_at = size if case["n"] is not None else -1
            if checker is not None and r["status"] == "ok":
                try:
                    r["valid"] = bool(checker(copy.deepcopy(case["args"]), r["output"]))
                except Exception as e:
                    r["valid"] = False
                    r["checker_error"] = f"{type(e).__name__}: {e}"[:300]
            row.append(r)
        results.append(row)

    out: dict[str, Any] = {
        "cases": cases,
        "results": results,
        "generator_error": generator_error,
        "checker_error": checker_error,
        "timing": None,
    }
    if job.get("timing"):
        out["timing"] = time_approach(job, job["timing"])
    return out


def time_approach(job: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    a = next(a for a in job["approaches"] if a["approach"] == spec["approach"])
    method = getattr(load_namespace(a["code"], "<solution>")["Solution"](), a["entry"])
    gen = load_namespace(job["generator"], "<generator>")["generate"]
    rows: list[dict[str, Any]] = []
    for i, n in enumerate(spec["sizes"]):
        try:
            args: dict[str, Any] = gen(random.Random(10_007 + i), n)
        except Exception as e:
            rows.append({"n": n, "status": "error", "error": f"generator: {e}"[:200]})
            break
        best: float | None = None
        status = "ok"
        for _ in range(3 if n <= 10_000 else 1):  # best of 3 where it's cheap
            r = call_once(method, args, job, spec["time_limit_s"])
            if r["status"] != "ok":
                status = r["status"]
                break
            best = r["seconds"] if best is None else min(best, r["seconds"])
        rows.append({"n": n, "size": input_size(args), "status": status, "seconds": best})
        if status != "ok":
            break
    return rows


def input_size(args: dict[str, Any]) -> int:
    """The input's real size: its largest list or string (a grid counts its cells).

    Generators keep to the problem's limits, so they may cap n: the timing fit uses
    this, not n."""
    size = 0
    for v in args.values():
        if isinstance(v, (list, str, dict)):
            cells = (
                sum(len(x) for x in v if isinstance(x, (list, str))) if isinstance(v, list) else 0
            )
            size = max(size, len(v), cells)
    return size


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: harness.py JOB_JSON OUT_JSON", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        job = json.load(f)
    out = run_job(job)
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
