"""Shared helpers for the web tests: a temp database, local storage and a fake pipeline
that writes what a real run writes (no Docker, no Redis, no Claude)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from sqlalchemy.orm import Session, sessionmaker

from bigoh.config import Settings
from bigoh.db import make_engine
from bigoh.jobs.pipeline import JobLog, Pipeline
from bigoh.jobs.service import MakePipeline
from bigoh.storage import LocalStorage

FIXTURES = Path(__file__).parent / "fixtures"
SECTIONS = [
    {"name": "Title", "duration": "3.4"},
    {"name": "The problem", "duration": "14.6"},
    {"name": "1. Brute force", "duration": "40.0"},
]


def settings_for(tmp: Path, **overrides: Any) -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=f"sqlite:///{tmp / 'db.sqlite'}",
        storage_local_dir=tmp / "media",
        public_video_base_url="http://testserver/media",
        jobs_dir=tmp / "jobs",
        **overrides,
    )


def factory_for(cfg: Settings) -> sessionmaker[Session]:
    return sessionmaker(make_engine(cfg.database_url), expire_on_commit=False)


@dataclass
class FakePipeline:
    """Writes problem.json, lesson.json, video.mp4 and sections/ like Pipeline.make."""

    work_dir: Path
    on_stage: Callable[[str], None]
    verified: bool = True
    fail: Exception | None = None
    seen_lesson: list[bool] = field(default_factory=list[bool])
    calls: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])

    def make(self, number: int, *, quality: str = "low", replan: bool = False) -> JobLog:
        self.calls.append({"number": number, "quality": quality, "replan": replan})
        job = self.work_dir / f"{number:04d}"
        job.mkdir(parents=True, exist_ok=True)
        self.seen_lesson.append((job / "lesson.json").exists())
        log = JobLog(problem_id=number, verified=self.verified)
        self.on_stage("fetch")
        (job / "problem.json").write_text(
            (FIXTURES / "problems" / f"{number:04d}.json").read_text()
        )
        self.on_stage("plan")
        if self.fail is not None:
            (job / "job.json").write_text(json.dumps({"stages": {"fetch": 0.1}, "cost_usd": 0.05}))
            raise self.fail
        (job / "lesson.json").write_text((FIXTURES / "lessons" / f"{number:04d}.json").read_text())
        for stage in ("verify", "trace", "render"):
            self.on_stage(stage)
            log.stages[stage] = 1.0
        (job / "sections").mkdir(exist_ok=True)
        (job / "sections" / "index.json").write_text(json.dumps(SECTIONS))
        (job / "video.mp4").write_bytes(b"\x00\x00\x00 ftypisom fake video")
        log.video = str(job / "video.mp4")
        return log


@dataclass
class Fakes:
    pipelines: list[FakePipeline] = field(default_factory=list[FakePipeline])
    stages: list[str] = field(default_factory=list[str])
    verified: bool = True
    fail: Exception | None = None

    def make_pipeline(self) -> MakePipeline:
        def make(work: Path, on_stage: Callable[[str], None]) -> Pipeline:
            def record(name: str) -> None:
                self.stages.append(name)
                on_stage(name)

            p = FakePipeline(work, record, verified=self.verified, fail=self.fail)
            self.pipelines.append(p)
            return cast(Pipeline, p)

        return make


def storage_for(cfg: Settings) -> LocalStorage:
    return LocalStorage(cfg.storage_local_dir, cfg.public_video_base_url)
