"""`bigoh` command line. Every stage will get a JSON-in, JSON-out command here."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from bigoh.demo_render import Quality, RenderError, render_demo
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
