"""`bigoh` command line. Every stage will get a JSON-in, JSON-out command here."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from bigoh.compose.stub import scene_class_name, write_scene
from bigoh.lesson import Lesson
from bigoh.render import Quality, RenderError, render_demo, render_scene
from bigoh.visuals.demos import DEMOS

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Big Oh! pipeline tools."""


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
) -> None:
    """Compose a lesson and its traces into scene.py and render it. No LLM, no network."""
    if quality not in ("low", "medium", "high"):
        raise typer.BadParameter("quality must be low, medium or high")
    q: Quality = quality  # pyright: ignore[reportAssignmentType]
    parsed = Lesson.model_validate_json(lesson.read_text())
    traces = traces or _sibling(lesson, "traces")
    assert traces is not None  # _sibling raises when a required file is missing
    problem = problem or _sibling(lesson, "problems", required=False)
    job = out / f"{parsed.problem_id:04d}"
    scene = write_scene(
        job, problem_id=parsed.problem_id, lesson=lesson, traces=traces, problem=problem
    )
    try:
        path = render_scene(
            scene,
            scene_class_name(parsed.problem_id),
            job / "media",
            quality=q,
            last_frame=last_frame,
            sections=not last_frame,
        )
    except RenderError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(path)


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
