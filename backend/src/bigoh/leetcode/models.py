"""Problem metadata. The statement itself is private LLM context and is never shown."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Param(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    type: str
    """LeetCode's type name: "integer[]", "string", "ListNode", "TreeNode", "character[][]"…"""


class Signature(BaseModel):
    """The Solution method a function problem is judged through (LeetCode metaData)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    params: list[Param]
    return_type: str


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: int = Field(ge=1)
    slug: str
    title: str
    difficulty: Literal["Easy", "Medium", "Hard"]
    tags: list[str] = Field(default_factory=list[str])
    paid_only: bool = False
    design: bool = False
    """Design problems (a class with operations, e.g. LRU Cache) are unsupported until M5."""
    signature: Signature | None = None
    examples: list[dict[str, Any]] = Field(default_factory=list[dict[str, Any]])
    """LeetCode's example inputs, keyed by parameter name (decoded JSON)."""
    statement: str | None = None
    """PRIVATE. LeetCode's statement (HTML), used only as LLM context. Never shown or
    served: anything that leaves the backend goes through public()."""

    @property
    def url(self) -> str:
        return f"https://leetcode.com/problems/{self.slug}/"

    def public(self) -> Problem:
        """This problem without the statement: the only form that may leave the backend."""
        return self.model_copy(update={"statement": None})
