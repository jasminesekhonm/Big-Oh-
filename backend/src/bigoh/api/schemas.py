"""Request and response models: the OpenAPI schema apps/web/src/lib/api-types.ts is
generated from. Only public data: never LeetCode's statement, never internal paths."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from bigoh.db import LessonRow, ProblemRow, RenderRow, Stage
from bigoh.db.models import JobRow

Quality = Literal["low", "medium", "high"]


def _utc(t: datetime) -> datetime:
    """Times are stored in UTC; SQLite drops the zone, so say so explicitly."""
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_utc)]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class JobOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quality: Quality = "medium"
    """medium (720p30) by default: high (1080p60) can take longer than the render timeout."""
    narration: Literal[False] = False
    """Narration arrives in M5."""


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    problem: int = Field(ge=1, le=10_000, description="LeetCode problem number")
    options: JobOptions = Field(default_factory=JobOptions)


class Regenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["replan", "rerender"] = "rerender"
    quality: Quality = "medium"


class Chapter(_Out):
    title: str
    start: float
    end: float


class RenderOut(_Out):
    id: str
    quality: str
    video_url: str
    vtt_url: str | None
    chapters: list[Chapter]
    duration_s: float
    created_at: UtcDatetime

    @classmethod
    def of(cls, row: RenderRow | None) -> RenderOut | None:
        return None if row is None else cls.model_validate(row)


class JobOut(_Out):
    id: str
    problem_id: int
    quality: str
    stage: Stage
    error: str | None
    failed_stage: Stage | None
    cached: bool
    timings: dict[str, float]
    tokens: dict[str, int]
    cost_usd: float | None
    render: RenderOut | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @classmethod
    def of(cls, job: JobRow, render: RenderRow | None) -> JobOut:
        out = cls.model_validate(job)
        out.render = RenderOut.of(render)
        return out


class ComplexityOut(BaseModel):
    big_o: str
    why: str


class ApproachOut(BaseModel):
    name: str
    idea: str
    bottleneck: str | None
    time: ComplexityOut
    space: ComplexityOut
    code: str


class LessonOut(BaseModel):
    summary: str
    takeaway: str
    degraded: bool
    approaches: list[ApproachOut]

    @classmethod
    def of(cls, row: LessonRow) -> LessonOut:
        data: dict[str, Any] = row.lesson
        return cls(
            summary=data["summary"],
            takeaway=data["takeaway"],
            degraded=bool(data.get("degraded", False)),
            approaches=[
                ApproachOut(
                    name=a["name"],
                    idea=a["idea"],
                    bottleneck=a.get("bottleneck"),
                    time=ComplexityOut(**a["time"]),
                    space=ComplexityOut(**a["space"]),
                    code=a["code"],
                )
                for a in data["approaches"]
            ],
        )


class ProblemOut(_Out):
    id: int
    slug: str
    title: str
    difficulty: str
    tags: list[str]
    url: str = ""

    @classmethod
    def of(cls, row: ProblemRow) -> ProblemOut:
        out = cls.model_validate(row)
        out.url = f"https://leetcode.com/problems/{row.slug}/"
        return out


class GalleryItem(BaseModel):
    problem: ProblemOut
    summary: str
    render: RenderOut


class ProblemDetail(BaseModel):
    problem: ProblemOut
    lesson: LessonOut
    render: RenderOut
