"""`bigoh eval`: the live pipeline over evals/problems.txt, one row per problem.

Run it before and after any prompt change and paste both summaries into the PR.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from bigoh.jobs.pipeline import Pipeline
from bigoh.render import Quality

WRONG_KINDS = ("wrong", "invalid", "error", "timeout")


@dataclass
class EvalRow:
    problem: int
    plan_valid: bool = False
    tests_pass: bool = False
    """LeetCode's examples and errors, on the first verify run (before any repair)."""
    differential_pass: bool = False
    """Approaches agreed on every input, on the first verify run."""
    verified: bool = False
    """Verification passed in the end (after repairs, possibly degraded)."""
    repairs: int = 0
    degraded: bool = False
    rendered: bool = False
    render_seconds: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    error: str | None = None


def read_problem_list(path: Path) -> list[int]:
    numbers: list[int] = []
    for line in path.read_text().splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            numbers.append(int(text))
    return numbers


def run_eval(
    numbers: list[int], pipeline: Pipeline, *, quality: Quality = "low", render: bool = True
) -> list[EvalRow]:
    rows: list[EvalRow] = []
    for n in numbers:
        pipeline.say(f"== #{n}")
        try:
            pipeline.make(n, quality=quality, replan=True, render=render)
        except Exception as e:  # one problem failing must not stop the eval
            pipeline.say(f"   failed: {e}")
        rows.append(row_from_job(n, pipeline.work_dir / f"{n:04d}" / "job.json"))
    return rows


def row_from_job(n: int, path: Path) -> EvalRow:
    if not path.exists():
        return EvalRow(problem=n, error="no job.json")
    job: dict[str, Any] = json.loads(path.read_text())
    rounds: list[dict[str, int]] = job.get("verify_rounds") or []
    first = rounds[0] if rounds else None
    stages: dict[str, float] = job.get("stages") or {}
    error = job.get("error")
    return EvalRow(
        problem=n,
        plan_valid="verify" in stages,
        tests_pass=first is not None and not any(first.get(k) for k in WRONG_KINDS),
        differential_pass=first is not None and not first.get("disagrees"),
        verified=bool(job.get("verified")),
        repairs=sum(1 for note in job.get("notes", []) if note.startswith("repaired ")),
        degraded=bool(job.get("degraded")),
        rendered=job.get("video") is not None,
        render_seconds=stages.get("render") if job.get("video") else None,
        input_tokens=job.get("tokens", {}).get("input", 0),
        output_tokens=job.get("tokens", {}).get("output", 0),
        cost_usd=job.get("cost_usd"),
        error=error,
    )


def format_report(rows: list[EvalRow]) -> str:
    def yn(b: bool) -> str:
        return "✓" if b else "✗"

    lines = [
        "| # | plan | tests | diff | verified | repairs | render | render s | tokens in/out "
        "| cost |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r.problem} | {yn(r.plan_valid)} | {yn(r.tests_pass)} | "
            f"{yn(r.differential_pass)} | {yn(r.verified)}{' (degraded)' if r.degraded else ''} | "
            f"{r.repairs} | {yn(r.rendered)} | "
            f"{f'{r.render_seconds:.0f}' if r.render_seconds is not None else '-'} | "
            f"{r.input_tokens}/{r.output_tokens} | "
            f"{f'${r.cost_usd:.3f}' if r.cost_usd is not None else '-'} |"
        )
    n = len(rows) or 1
    costs = [r.cost_usd for r in rows if r.cost_usd is not None]
    lines.append("")
    lines.append(
        f"plan valid {sum(r.plan_valid for r in rows)}/{len(rows)} · "
        f"tests pass {sum(r.tests_pass for r in rows)}/{len(rows)} · "
        f"differential {sum(r.differential_pass for r in rows)}/{len(rows)} · "
        f"verified {sum(r.verified for r in rows)}/{len(rows)} · "
        f"rendered {sum(r.rendered for r in rows)}/{len(rows)} · "
        f"cost ${sum(costs):.2f} (avg ${sum(costs) / n:.3f})"
    )
    return "\n".join(lines)


def save_rows(rows: list[EvalRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(r) for r in rows], indent=1) + "\n")
