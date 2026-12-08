"""`bigoh` command line. Every stage will get a JSON-in, JSON-out command here."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from bigoh.compose.stub import scene_class_name, write_scene
from bigoh.config import settings
from bigoh.jobs.eval import format_report, read_problem_list, run_eval, save_rows
from bigoh.jobs.pipeline import Models, Pipeline, PipelineError
from bigoh.leetcode import LeetCodeClient, LeetCodeError, PremiumProblemError, Problem
from bigoh.lesson import Lesson
from bigoh.llm.client import LLM, AnthropicLLM, LLMError, RecordingLLM, total_cost
from bigoh.llm.planner import plan_lesson
from bigoh.render import QUALITIES, Quality, RenderError, render_demo, render_lesson, render_scene
from bigoh.sandbox import SandboxError, get_runner
from bigoh.trace.stage import TraceError, trace_lesson
from bigoh.verify.stage import VerifyError, verify_lesson
from bigoh.visuals.demos import DEMOS

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Big Oh! pipeline tools."""
    for noisy in ("httpx", "httpx2", "httpcore", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


@app.command()
def fetch(
    number: Annotated[int, typer.Argument(help="LeetCode problem number")],
    out: Annotated[Path | None, typer.Option(help="problem.json path")] = None,
    refresh: Annotated[bool, typer.Option(help="Ignore the cached details")] = False,
) -> None:
    """Fetch a problem's metadata and (private) statement → .bigoh/NNNN/problem.json."""
    client = LeetCodeClient(settings().cache_dir / "leetcode")
    try:
        problem = client.fetch(number, refresh=refresh)
    except PremiumProblemError as e:
        typer.echo(f"{e}. Paste the problem instead (coming with the web app).", err=True)
        raise typer.Exit(2) from e
    except LeetCodeError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    if problem.design:
        typer.echo(f"#{number} is a design problem; those arrive in M5.", err=True)
    out = out or settings().work_dir / f"{number:04d}" / "problem.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(problem.model_dump_json(indent=1) + "\n")
    typer.echo(out)


def _llm(record: Path | None, prefix: str) -> LLM:
    llm: LLM = AnthropicLLM()
    return RecordingLLM(llm, record, prefix) if record is not None else llm


@app.command()
def plan(
    problem: Annotated[Path, typer.Argument(help="problem.json (from bigoh fetch)")],
    out: Annotated[
        Path | None, typer.Option(help="lesson.json (default: beside the problem)")
    ] = None,
    record: Annotated[
        Path | None, typer.Option(help="Also save Claude's responses here as test fixtures")
    ] = None,
) -> None:
    """Ask Claude for a lesson (one call, one retry if invalid) → lesson.json."""
    parsed = Problem.model_validate_json(problem.read_text())
    cfg = settings()
    try:
        result = plan_lesson(
            parsed,
            _llm(record, f"{parsed.id:04d}_plan"),
            cfg.llm_planner_model,
            effort=cfg.llm_planner_effort,
        )
    except LLMError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    out = out or problem.with_name("lesson.json")
    out.write_text(result.lesson.model_dump_json(indent=2) + "\n")
    cost = total_cost(result.usages)
    typer.echo(f"{len(result.usages)} call(s), ${cost:.3f}" if cost is not None else "", err=True)
    typer.echo(out)


@app.command()
def make(
    number: Annotated[int, typer.Argument(help="LeetCode problem number")],
    quality: Annotated[str, typer.Option("--quality", "-q")] = "low",
    replan: Annotated[bool, typer.Option(help="Call Claude even if lesson.json exists")] = False,
    no_render: Annotated[bool, typer.Option("--no-render", help="Stop after tracing")] = False,
    record: Annotated[
        Path | None, typer.Option(help="Also save Claude's responses here as test fixtures")
    ] = None,
) -> None:
    """Fetch → plan → verify (+repair) → trace → render, all untrusted code in the sandbox."""
    if quality not in QUALITIES:
        raise typer.BadParameter(f"quality must be one of {', '.join(QUALITIES)}")
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    cfg = settings()
    pipeline = _pipeline(record, f"{number:04d}")
    try:
        log = pipeline.make(number, quality=q, replan=replan, render=not no_render)
    except (
        PipelineError,
        LeetCodeError,
        LLMError,
        SandboxError,
        TraceError,
        VerifyError,
        RenderError,
    ) as e:
        typer.echo(f"failed: {e}", err=True)
        raise typer.Exit(1) from e
    cost = log.to_json()["cost_usd"]
    typer.echo(
        f"done in {sum(log.stages.values()):.0f}s"
        + (f", ${cost:.3f}" if cost is not None else "")
        + (" (degraded)" if log.degraded else ""),
        err=True,
    )
    typer.echo(log.video or cfg.work_dir / f"{number:04d}")


@app.command(name="eval")
def eval_(
    problems: Annotated[Path, typer.Option(help="Problem list")] = Path("../evals/problems.txt"),
    limit: Annotated[int | None, typer.Option(help="Only the first N problems")] = None,
    quality: Annotated[str, typer.Option("--quality", "-q")] = "low",
    no_render: Annotated[bool, typer.Option("--no-render")] = False,
) -> None:
    """Run the live pipeline over evals/problems.txt and print the report (calls Claude)."""
    if quality not in QUALITIES:
        raise typer.BadParameter(f"quality must be one of {', '.join(QUALITIES)}")
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    numbers = read_problem_list(problems)[:limit]
    cfg = settings()
    pipeline = _pipeline(None, "eval")
    rows = run_eval(numbers, pipeline, quality=q, render=not no_render)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    save_rows(rows, cfg.work_dir / "eval" / f"{stamp}.json")
    typer.echo(format_report(rows))


def _pipeline(record: Path | None, prefix: str) -> Pipeline:
    cfg = settings()
    return Pipeline(
        llm=_llm(record, prefix),
        runner=get_runner(),
        image=cfg.sandbox_image,
        leetcode=LeetCodeClient(cfg.cache_dir / "leetcode"),
        models=Models(
            cfg.llm_planner_model,
            cfg.llm_repair_model,
            cfg.llm_planner_effort,
            cfg.llm_repair_effort,
        ),
        work_dir=cfg.work_dir,
        say=lambda m: typer.echo(m, err=True),
    )


@app.command("import-lessons")
def import_lessons(
    root: Annotated[Path, typer.Argument(help="A work dir with NNNN/{problem,lesson,verify}.json")],
) -> None:
    """Load lessons that passed `bigoh verify` into the database, so web jobs reuse them."""
    from bigoh.db import session
    from bigoh.jobs.service import import_lesson

    added = skipped = 0
    for d in sorted(p for p in root.iterdir() if p.is_dir() and p.name.isdigit()):
        files = [d / "problem.json", d / "lesson.json", d / "verify.json"]
        if not all(f.exists() for f in files):
            continue
        if not json.loads(files[2].read_text()).get("passed"):
            typer.echo(f"#{int(d.name)}: not verified, skipped", err=True)
            skipped += 1
            continue
        try:
            problem = Problem.model_validate_json(files[0].read_text())
            lesson = Lesson.model_validate_json(files[1].read_text())
        except ValueError as e:
            typer.echo(f"#{int(d.name)}: invalid ({str(e).splitlines()[0]}), skipped", err=True)
            skipped += 1
            continue
        with session() as s:
            added += import_lesson(s, problem, lesson)
    typer.echo(f"imported {added} lesson(s), skipped {skipped}")


@app.command()
def openapi() -> None:
    """Print the API's OpenAPI schema (apps/web generates its types from it)."""
    from sqlalchemy.orm import sessionmaker

    from bigoh.api.app import create_app

    api = create_app(factory=sessionmaker(), enqueue=lambda _job_id: None)
    typer.echo(json.dumps(api.openapi(), indent=1))


@app.command("ensure-bucket")
def ensure_bucket() -> None:
    """Create the storage bucket if it's missing (S3-compatible storage only)."""
    from bigoh.storage import S3Storage, StorageError, get_storage

    store = get_storage()
    if not isinstance(store, S3Storage):
        typer.echo("no STORAGE_ENDPOINT set: files go to the local media directory")
        return
    try:
        created = store.ensure_bucket()
    except StorageError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(f"bucket {store.bucket}: {'created' if created else 'exists'}")


@app.command()
def demo(
    name: Annotated[str, typer.Argument(help=f"One of: {', '.join(DEMOS)}")],
    quality: Annotated[str, typer.Option("--quality", "-q")] = "low",
    last_frame: Annotated[bool, typer.Option("--last-frame", "-s")] = False,
    out: Annotated[Path, typer.Option(help="Media directory")] = Path(".bigoh/media/demos"),
) -> None:
    """Render a primitive's demo scene."""
    if quality not in ("low", "medium", "high"):
        raise typer.BadParameter("quality must be low, medium or high")
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    try:
        path = render_demo(name, out / name, quality=q, last_frame=last_frame)
    except (KeyError, RenderError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(path)


@app.command()
def render(
    lesson: Annotated[Path, typer.Argument(help="lesson.json")],
    traces: Annotated[
        Path | None, typer.Option(help="traces.json (default: next to the lesson)")
    ] = None,
    problem: Annotated[Path | None, typer.Option(help="problem.json, for the title card")] = None,
    quality: Annotated[str, typer.Option("--quality", "-q")] = "low",
    last_frame: Annotated[bool, typer.Option("--last-frame", "-s")] = False,
    out: Annotated[Path, typer.Option(help="Job directory")] = Path(".bigoh/render"),
    local: Annotated[
        bool,
        typer.Option(help="Render on this machine instead of the sandbox (reviewed fixtures only)"),
    ] = False,
    image: Annotated[str | None, typer.Option(help="Sandbox image")] = None,
) -> None:
    """Compose a lesson and its traces into scene.py and render it. No LLM, no network."""
    if quality not in QUALITIES:
        raise typer.BadParameter(f"quality must be one of {', '.join(QUALITIES)}")
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    parsed = Lesson.model_validate_json(lesson.read_text())
    traces = traces or _sibling(lesson, "traces")
    assert traces is not None  # _sibling raises when a required file is missing
    problem = problem or _sibling(lesson, "problems", required=False)
    job = out / f"{parsed.problem_id:04d}"
    try:
        if local:
            scene = write_scene(
                job, problem_id=parsed.problem_id, lesson=lesson, traces=traces, problem=problem
            )
            path = render_scene(
                scene,
                scene_class_name(parsed.problem_id),
                job / "media",
                quality=q,
                last_frame=last_frame,
                sections=not last_frame,
            )
        else:
            path = render_lesson(
                problem_id=parsed.problem_id,
                lesson_json=lesson.read_text(),
                traces_json=traces.read_text(),
                problem_json=problem.read_text() if problem is not None else None,
                out_dir=job,
                runner=get_runner(),
                image=image or settings().sandbox_image,
                quality=q,
                last_frame=last_frame,
            )
    except (RenderError, SandboxError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(path)


@app.command()
def verify(
    lesson: Annotated[Path, typer.Argument(help="lesson.json")],
    problem: Annotated[
        Path | None, typer.Option(help="problem.json (default: beside the lesson)")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="verify.json (default: beside the lesson)")
    ] = None,
    complexity: Annotated[bool, typer.Option(help="Also time the final approach")] = True,
    image: Annotated[str | None, typer.Option(help="Sandbox image")] = None,
) -> None:
    """Run every approach on examples and generated inputs in the sandbox → verify.json."""
    parsed = Lesson.model_validate_json(lesson.read_text())
    problem = problem or _sibling(lesson, "problems", required=False)
    prob = Problem.model_validate_json(problem.read_text()) if problem else None
    try:
        report = verify_lesson(
            parsed, prob, get_runner(), image or settings().sandbox_image, complexity=complexity
        )
    except (SandboxError, VerifyError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    out = out or _job_file(lesson, parsed, "verify.json")
    out.write_text(report.model_dump_json(indent=1) + "\n")
    for a in report.approaches:
        state = "ok" if a.passed else f"FAILED ({a.failure_count})"
        typer.echo(
            f"{a.name}: {state}" + (f", {a.slow_skips} slow" if a.slow_skips else ""), err=True
        )
    for w in report.warnings:
        typer.echo(f"warning: {w}", err=True)
    typer.echo(out)
    if not report.passed:
        raise typer.Exit(3)


@app.command()
def trace(
    lesson: Annotated[Path, typer.Argument(help="lesson.json")],
    out: Annotated[
        Path | None, typer.Option(help="traces.json (default: beside the lesson)")
    ] = None,
    image: Annotated[str | None, typer.Option(help="Sandbox image")] = None,
) -> None:
    """Run every approach on the lesson's example inside the sandbox and record traces."""
    parsed = Lesson.model_validate_json(lesson.read_text())
    out = out or _job_file(lesson, parsed, "traces.json")
    try:
        traces = trace_lesson(parsed, get_runner(), image or settings().sandbox_image)
    except (SandboxError, TraceError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(traces.model_dump_json() + "\n")
    for t in traces.traces:
        status = t.error or ("truncated" if t.truncated else f"result {t.result!r}")
        typer.echo(f"approach {t.approach} ({t.entry}): {len(t.steps)} steps, {status}", err=True)
    typer.echo(out)


def _job_file(lesson_path: Path, lesson: Lesson, name: str) -> Path:
    """Beside a job's lesson.json; for any other lesson file (fixtures), in .bigoh/NNNN/."""
    if lesson_path.name == "lesson.json":
        return lesson_path.with_name(name)
    path = settings().work_dir / f"{lesson.problem_id:04d}" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _sibling(lesson: Path, kind: str, *, required: bool = True) -> Path | None:
    """traces.json beside lesson.json (job dirs), or fixtures/<kind>/<same name> (fixtures)."""
    beside = lesson.with_name(f"{kind}.json" if kind == "traces" else "problem.json")
    fixture = lesson.parent.parent / kind / lesson.name
    for candidate in (beside, fixture):
        if candidate.exists():
            return candidate
    if required:
        raise typer.BadParameter(f"no {kind} file found for {lesson}; pass --{kind}")
    return None
