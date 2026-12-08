"""Tables: problems, lessons, renders, jobs.

The cache key of a render is (problem_id, pipeline_version, lesson_schema_version,
quality, narration): popular problems render once.
"""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSON,
        list[Any]: JSON,
        datetime: DateTime(timezone=True),  # always UTC
    }


class Stage(enum.StrEnum):
    """A job's lifecycle, in order. composing and narrating run inside rendering for now."""

    queued = "queued"
    fetching = "fetching"
    planning = "planning"
    verifying = "verifying"
    tracing = "tracing"
    composing = "composing"
    narrating = "narrating"
    rendering = "rendering"
    publishing = "publishing"
    done = "done"
    failed = "failed"

    @property
    def finished(self) -> bool:
        return self in (Stage.done, Stage.failed)


class ProblemRow(Base):
    """Public metadata only. LeetCode's statement never reaches the database."""

    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    slug: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    difficulty: Mapped[str] = mapped_column(String(10))
    tags: Mapped[list[Any]] = mapped_column(default=list)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class LessonRow(Base):
    __tablename__ = "lessons"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"), index=True)
    pipeline_version: Mapped[int]
    lesson_schema_version: Mapped[int]
    lesson: Mapped[dict[str, Any]]
    verified: Mapped[bool]
    degraded: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class RenderRow(Base):
    __tablename__ = "renders"
    __table_args__ = (
        UniqueConstraint(
            "problem_id", "pipeline_version", "lesson_schema_version", "quality", "narration",
            name="render_cache_key",
        ),
    )  # fmt: skip

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"), index=True)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id"))
    pipeline_version: Mapped[int]
    lesson_schema_version: Mapped[int]
    quality: Mapped[str] = mapped_column(String(10))
    narration: Mapped[bool] = mapped_column(default=False)
    video_url: Mapped[str] = mapped_column(Text)
    vtt_url: Mapped[str | None] = mapped_column(Text, default=None)
    chapters: Mapped[list[Any]] = mapped_column(default=list)
    """[{"title": str, "start": seconds}, ...] from the scene's Manim sections."""
    duration_s: Mapped[float]
    created_at: Mapped[datetime] = mapped_column(default=now)


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("jobs_by_key", "problem_id", "quality", "narration", "stage"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    problem_id: Mapped[int] = mapped_column(index=True)
    quality: Mapped[str] = mapped_column(String(10))
    narration: Mapped[bool] = mapped_column(default=False)
    replan: Mapped[bool] = mapped_column(default=False)
    """Plan again even if a verified lesson exists (regenerate)."""
    stage: Mapped[Stage] = mapped_column(Enum(Stage, native_enum=False, length=20))
    error: Mapped[str | None] = mapped_column(Text, default=None)
    failed_stage: Mapped[Stage | None] = mapped_column(
        Enum(Stage, native_enum=False, length=20), default=None
    )
    """The stage a failed job was in when it failed."""
    timings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    tokens: Mapped[dict[str, Any]] = mapped_column(default=dict)
    cost_usd: Mapped[float | None] = mapped_column(default=None)
    notes: Mapped[list[Any]] = mapped_column(default=list)
    cached: Mapped[bool] = mapped_column(default=False)
    """Answered from an existing render without running anything."""
    render_id: Mapped[str | None] = mapped_column(ForeignKey("renders.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
