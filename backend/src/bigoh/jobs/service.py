"""Web jobs: submit (cache and de-duplicate), run (the pipeline in a per-job directory),
publish (storage + rows). Synchronous; the arq worker runs run_job in a thread.

The database is the lesson cache: a job's directory is seeded with the problem's newest
verified lesson, so a re-render or a new quality never calls Claude again.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from bigoh.db import JobRow, LessonRow, ProblemRow, RenderRow, Stage, session
from bigoh.jobs.pipeline import JobLog, Pipeline
from bigoh.leetcode.models import Problem
from bigoh.lesson.models import Lesson
from bigoh.lesson.versions import LESSON_SCHEMA_VERSION, PIPELINE_VERSION
from bigoh.storage import Storage

STAGE_OF = {
    "fetch": Stage.fetching,
    "plan": Stage.planning,
    "verify": Stage.verifying,
    "trace": Stage.tracing,
    "render": Stage.rendering,
}
STALE_AFTER = timedelta(minutes=45)
"""A job not updated for this long is presumed dead (its worker crashed): don't reuse it."""


class Enqueue(Protocol):
    def __call__(self, job_id: str, /) -> None: ...


# ── submit ───────────────────────────────────────────────────────────────────


def find_render(s: Session, problem_id: int, quality: str, narration: bool) -> RenderRow | None:
    return s.scalars(
        select(RenderRow).where(
            RenderRow.problem_id == problem_id,
            RenderRow.pipeline_version == PIPELINE_VERSION,
            RenderRow.lesson_schema_version == LESSON_SCHEMA_VERSION,
            RenderRow.quality == quality,
            RenderRow.narration == narration,
        )
    ).first()


def active_job(s: Session, problem_id: int, quality: str, narration: bool) -> JobRow | None:
    fresh = datetime.now(UTC) - STALE_AFTER
    for job in s.scalars(
        select(JobRow)
        .where(
            JobRow.problem_id == problem_id,
            JobRow.quality == quality,
            JobRow.narration == narration,
            JobRow.stage.not_in([Stage.done, Stage.failed]),
        )
        .order_by(JobRow.created_at.desc())
    ):
        if _aware(job.updated_at) >= fresh:
            return job
    return None


@dataclass
class Submitted:
    job: JobRow
    enqueue: bool
    """True when the caller must enqueue it (after committing)."""


def submit(s: Session, problem_id: int, quality: str, narration: bool) -> Submitted:
    """A finished render answers at once; a running job for the same key is shared."""
    render = find_render(s, problem_id, quality, narration)
    if render is not None:
        job = JobRow(
            problem_id=problem_id, quality=quality, narration=narration,
            stage=Stage.done, cached=True, render_id=render.id,
        )  # fmt: skip
        s.add(job)
        s.flush()  # assigns the id
        return Submitted(job, enqueue=False)
    running = active_job(s, problem_id, quality, narration)
    if running is not None:
        return Submitted(running, enqueue=False)
    job = JobRow(problem_id=problem_id, quality=quality, narration=narration, stage=Stage.queued)
    s.add(job)
    s.flush()
    return Submitted(job, enqueue=True)


def submit_regenerate(s: Session, problem_id: int, quality: str, replan: bool) -> JobRow:
    job = JobRow(
        problem_id=problem_id, quality=quality, narration=False, replan=replan, stage=Stage.queued
    )
    s.add(job)
    s.flush()
    return job


def import_lesson(s: Session, problem: Problem, lesson: Lesson) -> bool:
    """Store a lesson verified elsewhere (bigoh make, bigoh eval), so web jobs render it
    without calling Claude. False when the same lesson is already stored."""
    upsert_problem(s, problem)
    data = lesson.model_dump(mode="json")
    current = latest_lesson(s, problem.id)
    if current is not None and current.lesson == data:
        return False
    s.add(
        LessonRow(
            problem_id=problem.id,
            pipeline_version=PIPELINE_VERSION,
            lesson_schema_version=LESSON_SCHEMA_VERSION,
            lesson=data,
            verified=True,
            degraded=lesson.degraded,
        )
    )
    s.flush()
    return True


def upsert_problem(s: Session, problem: Problem) -> ProblemRow:
    """Public metadata only: the statement never reaches the database."""
    row = s.get(ProblemRow, problem.id)
    if row is None:
        row = ProblemRow(id=problem.id)
        s.add(row)
    row.slug, row.title = problem.slug, problem.title
    row.difficulty, row.tags = problem.difficulty, list(problem.tags)
    s.flush()  # no ORM relationships, so insert the problem before rows that reference it
    return row


# ── run ──────────────────────────────────────────────────────────────────────

MakePipeline = Callable[[Path, Callable[[str], None]], Pipeline]
"""(work_dir, on_stage) -> Pipeline."""


def latest_lesson(s: Session, problem_id: int) -> LessonRow | None:
    return s.scalars(
        select(LessonRow)
        .where(
            LessonRow.problem_id == problem_id,
            LessonRow.pipeline_version == PIPELINE_VERSION,
            LessonRow.lesson_schema_version == LESSON_SCHEMA_VERSION,
            LessonRow.verified.is_(True),
        )
        .order_by(LessonRow.created_at.desc())
    ).first()


def run_job(
    job_id: str,
    *,
    make_pipeline: MakePipeline,
    storage: Storage,
    jobs_dir: Path,
    factory: sessionmaker[Session] | None = None,
) -> None:
    with session(factory) as s:
        job = s.get(JobRow, job_id)
        if job is None or job.stage.finished:
            return
        problem_id, quality, replan = job.problem_id, job.quality, job.replan
        seed = None if replan else latest_lesson(s, problem_id)
        seed_lesson = seed.lesson if seed is not None else None

    work = jobs_dir / job_id
    problem_dir = work / f"{problem_id:04d}"
    problem_dir.mkdir(parents=True, exist_ok=True)
    if seed_lesson is not None:
        (problem_dir / "lesson.json").write_text(json.dumps(seed_lesson))

    def on_stage(name: str) -> None:
        if name in STAGE_OF:
            _set(factory, job_id, stage=STAGE_OF[name])

    pipeline = make_pipeline(work, on_stage)
    try:
        log = pipeline.make(problem_id, quality=quality, replan=replan)  # pyright: ignore[reportArgumentType]
        if not log.verified:
            raise RuntimeError("no approach could be verified; nothing was published")
        if log.video is None:
            raise RuntimeError("the pipeline returned no video")
        _set(factory, job_id, stage=Stage.publishing, **_log_fields(log.to_json()))
        render_id = publish(problem_dir, Path(log.video), log, quality, storage, factory)
    except Exception as e:
        fields = _log_fields(_read_json(problem_dir / "job.json") or {})
        with session(factory) as s:
            row = s.get(JobRow, job_id)
            at = row.stage if row is not None else None
        _set(factory, job_id, stage=Stage.failed, failed_stage=at, error=_public_error(e), **fields)
        return
    _set(factory, job_id, stage=Stage.done, render_id=render_id)
    _tidy(problem_dir)


def publish(
    problem_dir: Path,
    video: Path,
    log: JobLog,
    quality: str,
    storage: Storage,
    factory: sessionmaker[Session] | None = None,
) -> str:
    """Upload the video and chapters; upsert problem, lesson and render rows. → render id."""
    problem = Problem.model_validate_json((problem_dir / "problem.json").read_text()).public()
    lesson = Lesson.model_validate_json((problem_dir / "lesson.json").read_text())
    chapters = read_chapters(video.parent / "sections" / "index.json")
    duration = chapters[-1]["end"] if chapters else 0.0

    with session(factory) as s:
        upsert_problem(s, problem)
        lesson_row = LessonRow(
            problem_id=problem.id,
            pipeline_version=PIPELINE_VERSION,
            lesson_schema_version=LESSON_SCHEMA_VERSION,
            lesson=lesson.model_dump(mode="json"),
            verified=log.verified,
            degraded=lesson.degraded,
        )
        s.add(lesson_row)
        s.flush()

        render = find_render(s, problem.id, quality, False)
        if render is None:
            render = RenderRow(
                problem_id=problem.id,
                pipeline_version=PIPELINE_VERSION,
                lesson_schema_version=LESSON_SCHEMA_VERSION,
                quality=quality,
                narration=False,
                lesson_id=lesson_row.id,
                video_url="",
                duration_s=0.0,
            )
            s.add(render)
            s.flush()
        # A fresh object id per upload, so CDN caches never serve an old video.
        key = f"videos/{problem.id:04d}/{lesson_row.id}-{quality}"
        render.video_url = storage.put_file(f"{key}.mp4", video, "video/mp4")
        chapters_file = video.parent / "chapters.json"
        chapters_file.write_text(json.dumps(chapters))
        storage.put_file(f"{key}.chapters.json", chapters_file, "application/json")
        render.lesson_id = lesson_row.id
        render.chapters = chapters
        render.duration_s = duration
        return render.id


def read_chapters(index: Path) -> list[dict[str, Any]]:
    """Chapters from the Manim section index: [{"title", "start", "end"}] in seconds."""
    data = _read_json(index)
    if not isinstance(data, list):
        return []
    chapters: list[dict[str, Any]] = []
    t = 0.0
    for sec in data:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(sec, dict):
            continue
        try:
            d = float(sec.get("duration", 0))  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
        except (TypeError, ValueError):
            continue
        name = str(sec.get("name", ""))  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
        chapters.append({"title": name, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return chapters


# ── helpers ──────────────────────────────────────────────────────────────────


def _set(factory: sessionmaker[Session] | None, job_id: str, **fields: Any) -> None:
    with session(factory) as s:
        job = s.get(JobRow, job_id)
        if job is not None:
            for k, v in fields.items():
                setattr(job, k, v)
            job.updated_at = datetime.now(UTC)


def _log_fields(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(data.get("stages"), dict):
        out["timings"] = data["stages"]
    if isinstance(data.get("tokens"), dict):
        out["tokens"] = data["tokens"]
    if "cost_usd" in data:
        out["cost_usd"] = data["cost_usd"]
    if isinstance(data.get("notes"), list):
        out["notes"] = data["notes"]
    return out


def _public_error(e: Exception) -> str:
    """The error a user sees. Never include paths, tracebacks or the problem statement."""
    msg = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    return msg[:500]


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _tidy(problem_dir: Path) -> None:
    """Published media lives in storage now; keep the small JSON artifacts for debugging."""
    for p in problem_dir.glob("*.mp4"):
        p.unlink(missing_ok=True)
    shutil.rmtree(problem_dir / "sections", ignore_errors=True)


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo is not None else t.replace(tzinfo=UTC)
