"""Trace models: what the recorder produced, validated before anyone uses it."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TRACE_SCHEMA_VERSION = 1


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    i: int
    event: Literal["call", "line", "return"]
    line: int = Field(ge=1)
    depth: int = Field(ge=1)
    vars: dict[str, Any]
    raw: tuple[int, int] = Field(description="Raw event indices merged into this step.")
    ret: Any = None


class Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    approach: int = Field(ge=0, description="Index into Lesson.approaches.")
    entry: str
    result: Any
    truncated: bool
    error: str | None
    raw_lines: list[int] = Field(description="Line of each raw event; 0 for call/return.")
    steps: list[Step]


class TraceSet(BaseModel):
    """traces.json: one trace per approach of a lesson."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = TRACE_SCHEMA_VERSION
    problem_id: int
    traces: list[Trace]
