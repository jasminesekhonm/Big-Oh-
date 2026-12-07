"""Problem metadata. The statement itself is private LLM context and is never shown."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: int = Field(ge=1)
    slug: str
    title: str
    difficulty: Literal["Easy", "Medium", "Hard"]
    tags: list[str] = Field(default_factory=list[str])

    @property
    def url(self) -> str:
        return f"https://leetcode.com/problems/{self.slug}/"
