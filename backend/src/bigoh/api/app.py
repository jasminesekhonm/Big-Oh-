"""FastAPI app factory. `uv run fastapi dev src/bigoh/api/main.py` serves create_app().

Routes are plain `def`: the database layer is synchronous and FastAPI runs them in its
threadpool. The SSE stream is async and polls the jobs table, which needs no pub/sub
and survives API restarts.
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from bigoh.api.schemas import (
    GalleryItem,
    JobCreate,
    JobOut,
    LessonOut,
    ProblemDetail,
    ProblemOut,
    Regenerate,
    RenderOut,
)
from bigoh.config import Settings, settings
from bigoh.db import JobRow, LessonRow, ProblemRow, RenderRow, session, sessions
from bigoh.jobs.service import Enqueue, submit, submit_regenerate
from bigoh.lesson.versions import LESSON_SCHEMA_VERSION, PIPELINE_VERSION
from bigoh.storage import LocalStorage, get_storage

POLL_S = 0.5
HEARTBEAT_S = 15.0


def get_db(request: Request) -> Iterator[Session]:
    with session(request.app.state.factory) as s:
        yield s


DB = Annotated[Session, Depends(get_db)]


def require_admin(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    token: str | None = request.app.state.cfg.admin_token
    if not token:
        raise HTTPException(403, "regenerate is disabled (no ADMIN_TOKEN configured)")
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not secrets.compare_digest(given.encode(), token.encode()):
        raise HTTPException(401, "bad or missing token", headers={"WWW-Authenticate": "Bearer"})


def create_app(
    *,
    factory: sessionmaker[Session] | None = None,
    enqueue: Enqueue | None = None,
    cfg: Settings | None = None,
) -> FastAPI:
    cfg = cfg or settings()
    factory = factory or sessions()
    if enqueue is None:
        from bigoh.jobs.queue import ArqEnqueue

        enqueue = ArqEnqueue(cfg.redis_url)
    queue: Enqueue = enqueue

    app = FastAPI(
        title="Big Oh!", version="0.4.0", docs_url="/api/docs", openapi_url="/api/openapi.json"
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    storage = get_storage(cfg)
    if isinstance(storage, LocalStorage):
        storage.root.mkdir(parents=True, exist_ok=True)
        app.mount("/media", StaticFiles(directory=storage.root), name="media")

    app.state.factory = factory
    app.state.cfg = cfg

    def job_out(s: Session, job: JobRow) -> JobOut:
        render = s.get(RenderRow, job.render_id) if job.render_id else None
        return JobOut.of(job, render)

    # ── jobs ──
    @app.post("/api/jobs", response_model=JobOut, tags=["jobs"])
    def create_job(body: JobCreate, s: DB) -> JobOut:
        """Start a job. A finished render for the same cache key answers immediately
        (stage done, cached true); a job already running for it is shared."""
        sub = submit(s, body.problem, body.options.quality, body.options.narration)
        s.commit()
        if sub.enqueue:
            queue(sub.job.id)
        return job_out(s, sub.job)

    @app.get("/api/jobs/{job_id}", response_model=JobOut, tags=["jobs"])
    def get_job(job_id: str, s: DB) -> JobOut:
        job = s.get(JobRow, job_id)
        if job is None:
            raise HTTPException(404, "no such job")
        return job_out(s, job)

    def snapshot(job_id: str) -> JobOut | None:
        with session(factory) as s:
            job = s.get(JobRow, job_id)
            return None if job is None else job_out(s, job)

    @app.get(
        "/api/jobs/{job_id}/events",
        tags=["jobs"],
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        """Server-sent events: one `job` event (a JobOut) per change, until done or failed."""
        if await asyncio.to_thread(snapshot, job_id) is None:
            raise HTTPException(404, "no such job")

        async def stream() -> AsyncIterator[str]:
            last: str | None = None
            quiet = 0.0
            while not await request.is_disconnected():
                job = await asyncio.to_thread(snapshot, job_id)
                if job is None:
                    return
                data = job.model_dump_json()
                if data != last:
                    yield f"event: job\ndata: {data}\n\n"
                    last, quiet = data, 0.0
                    if job.stage.finished:
                        return
                elif quiet >= HEARTBEAT_S:
                    yield ": keep-alive\n\n"
                    quiet = 0.0
                await asyncio.sleep(POLL_S)
                quiet += POLL_S

        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)

    # ── problems ──
    def current_renders(s: Session, problem_id: int | None = None) -> list[RenderRow]:
        q = select(RenderRow).where(
            RenderRow.pipeline_version == PIPELINE_VERSION,
            RenderRow.lesson_schema_version == LESSON_SCHEMA_VERSION,
        )
        if problem_id is not None:
            q = q.where(RenderRow.problem_id == problem_id)
        return list(s.scalars(q.order_by(RenderRow.created_at.desc())))

    @app.get("/api/problems", response_model=list[GalleryItem], tags=["problems"])
    def gallery(s: DB) -> list[GalleryItem]:
        """Every problem with a current render, newest first."""
        items: list[GalleryItem] = []
        seen: set[int] = set()
        for r in current_renders(s):
            if r.problem_id in seen:
                continue
            seen.add(r.problem_id)
            problem, lesson = s.get(ProblemRow, r.problem_id), s.get(LessonRow, r.lesson_id)
            if problem is None or lesson is None:
                continue
            render = RenderOut.of(r)
            assert render is not None
            summary = str(lesson.lesson.get("summary", ""))
            items.append(
                GalleryItem(problem=ProblemOut.of(problem), summary=summary, render=render)
            )
        return items

    @app.get("/api/problems/{problem_id}", response_model=ProblemDetail, tags=["problems"])
    def problem_detail(problem_id: int, s: DB) -> ProblemDetail:
        """Our summary, the lesson (approaches, complexity, code) and the latest render."""
        renders = current_renders(s, problem_id)
        problem = s.get(ProblemRow, problem_id)
        if not renders or problem is None:
            raise HTTPException(404, "not rendered yet")
        lesson = s.get(LessonRow, renders[0].lesson_id)
        render = RenderOut.of(renders[0])
        assert lesson is not None and render is not None
        return ProblemDetail(
            problem=ProblemOut.of(problem), lesson=LessonOut.of(lesson), render=render
        )

    @app.post(
        "/api/problems/{problem_id}/regenerate",
        response_model=JobOut,
        tags=["problems"],
        dependencies=[Depends(require_admin)],
    )
    def regenerate(
        problem_id: int, body: Regenerate, s: Annotated[Session, Depends(get_db)]
    ) -> JobOut:
        """Authenticated. Re-render (reusing the verified lesson) or re-plan from scratch."""
        job = submit_regenerate(s, problem_id, body.quality, replan=body.mode == "replan")
        s.commit()
        queue(job.id)
        return job_out(s, job)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, object]:
        return {
            "ok": True,
            "pipeline_version": PIPELINE_VERSION,
            "lesson_schema_version": LESSON_SCHEMA_VERSION,
        }

    return app
