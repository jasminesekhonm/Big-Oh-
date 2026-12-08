from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from bigoh.db import JobRow, LessonRow, ProblemRow, RenderRow, Stage, session
from bigoh.jobs.service import read_chapters, run_job, submit, submit_regenerate
from tests.web_support import Fakes, factory_for, settings_for, storage_for

Factory = sessionmaker[Session]


def run(tmp_path: Path, fakes: Fakes, job_id: str, factory: Factory) -> None:
    cfg = settings_for(tmp_path)
    run_job(
        job_id,
        make_pipeline=fakes.make_pipeline(),
        storage=storage_for(cfg),
        jobs_dir=cfg.jobs_dir,
        factory=factory,
    )


@pytest.fixture
def factory(tmp_path: Path) -> Factory:
    return factory_for(settings_for(tmp_path))


def new_job(factory: Factory, problem: int = 1, quality: str = "low") -> str:
    with session(factory) as s:
        sub = submit(s, problem, quality, False)
        assert sub.enqueue
        return sub.job.id


def test_submit_shares_a_running_job(factory: Factory) -> None:
    first = new_job(factory)
    with session(factory) as s:
        again = submit(s, 1, "low", False)
        assert again.job.id == first and not again.enqueue
        other = submit(s, 1, "high", False)  # another quality is another cache key
        assert other.job.id != first and other.enqueue


def test_a_stale_job_is_not_shared(factory: Factory) -> None:
    first = new_job(factory)
    with session(factory) as s:
        job = s.get(JobRow, first)
        assert job is not None
        job.updated_at = datetime.now(UTC) - timedelta(hours=2)
    with session(factory) as s:
        assert submit(s, 1, "low", False).job.id != first


def test_run_publishes_and_then_answers_from_cache(tmp_path: Path, factory: Factory) -> None:
    fakes = Fakes()
    job_id = new_job(factory)
    run(tmp_path, fakes, job_id, factory)

    assert fakes.stages == ["fetch", "plan", "verify", "trace", "render"]
    with session(factory) as s:
        job = s.get(JobRow, job_id)
        assert job is not None and job.stage == Stage.done and job.error is None
        render = s.get(RenderRow, job.render_id)
        assert render is not None
        assert render.video_url.startswith("http://testserver/media/videos/0001/")
        assert [c["title"] for c in render.chapters] == ["Title", "The problem", "1. Brute force"]
        assert render.duration_s == pytest.approx(58.0)
        problem = s.get(ProblemRow, 1)
        assert problem is not None and problem.title == "Two Sum"
        lesson = s.get(LessonRow, render.lesson_id)
        assert lesson is not None and lesson.verified

        key = render.video_url.removeprefix("http://testserver/media/")
        assert (tmp_path / "media" / key).read_bytes().startswith(b"\x00\x00\x00 ftyp")
        # The video left the job directory once it was stored.
        assert not list((tmp_path / "jobs" / job_id).rglob("*.mp4"))

        cached = submit(s, 1, "low", False)
        assert not cached.enqueue and cached.job.cached
        assert cached.job.stage == Stage.done and cached.job.render_id == render.id


def test_a_rerender_reuses_the_verified_lesson(tmp_path: Path, factory: Factory) -> None:
    fakes = Fakes()
    run(tmp_path, fakes, new_job(factory), factory)
    with session(factory) as s:
        again = submit_regenerate(s, 1, "low", replan=False).id
        fresh = submit_regenerate(s, 1, "low", replan=True).id
    run(tmp_path, fakes, again, factory)
    run(tmp_path, fakes, fresh, factory)
    assert [p.seen_lesson for p in fakes.pipelines] == [[False], [True], [False]]
    assert fakes.pipelines[2].calls[0]["replan"] is True
    with session(factory) as s:
        # One render per cache key: regenerating replaced it.
        assert len(s.scalars(select(RenderRow)).all()) == 1
        assert len(s.scalars(select(LessonRow)).all()) == 3


def test_a_failure_is_reported_with_cost_so_far(tmp_path: Path, factory: Factory) -> None:
    fakes = Fakes(fail=RuntimeError("beats still don't match the trace:\n- detail"))
    job_id = new_job(factory)
    run(tmp_path, fakes, job_id, factory)
    with session(factory) as s:
        job = s.get(JobRow, job_id)
        assert job is not None and job.stage == Stage.failed
        assert job.error == "beats still don't match the trace:"
        assert job.failed_stage == Stage.planning  # the fake fails after on_stage("plan")
        assert job.cost_usd == pytest.approx(0.05) and job.timings == {"fetch": 0.1}
        assert s.scalars(select(RenderRow)).first() is None


def test_an_unverified_lesson_is_never_published(tmp_path: Path, factory: Factory) -> None:
    job_id = new_job(factory)
    run(tmp_path, Fakes(verified=False), job_id, factory)
    with session(factory) as s:
        job = s.get(JobRow, job_id)
        assert job is not None and job.stage == Stage.failed
        assert "could be verified" in (job.error or "")
        assert s.scalars(select(RenderRow)).first() is None
        assert s.scalars(select(LessonRow)).first() is None


def test_a_finished_job_is_not_run_twice(tmp_path: Path, factory: Factory) -> None:
    fakes = Fakes()
    job_id = new_job(factory)
    run(tmp_path, fakes, job_id, factory)
    run(tmp_path, fakes, job_id, factory)
    assert len(fakes.pipelines) == 1


def test_read_chapters(tmp_path: Path) -> None:
    index = tmp_path / "index.json"
    index.write_text('[{"name": "A", "duration": "1.5"}, {"name": "B", "duration": "2"}, 7]')
    assert read_chapters(index) == [
        {"title": "A", "start": 0.0, "end": 1.5},
        {"title": "B", "start": 1.5, "end": 3.5},
    ]
    assert read_chapters(tmp_path / "missing.json") == []


def test_imported_lessons_render_without_planning(tmp_path: Path, factory: Factory) -> None:
    from bigoh.jobs.service import import_lesson
    from bigoh.leetcode.models import Problem
    from bigoh.lesson.models import Lesson
    from tests.web_support import FIXTURES

    problem = Problem.model_validate_json((FIXTURES / "problems" / "0001.json").read_text())
    lesson = Lesson.model_validate_json((FIXTURES / "lessons" / "0001.json").read_text())
    with session(factory) as s:
        assert import_lesson(s, problem, lesson)
        assert not import_lesson(s, problem, lesson)  # the same lesson twice is stored once
    fakes = Fakes()
    run(tmp_path, fakes, new_job(factory), factory)
    assert fakes.pipelines[0].seen_lesson == [True]
