"""The one place that talks to Claude. Stages depend on the LLM protocol, so tests
replay recorded completions (tests/fixtures/llm/) and never call the API."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from bigoh.config import PRICING

Effort = Literal["low", "medium", "high", "xhigh", "max"]
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    pass


class LLMRefusalError(LLMError):
    pass


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def cost_usd(self) -> float | None:
        price = PRICING.get(self.model)
        if price is None:
            return None
        i, o, r, w = price
        tokens = (
            self.input_tokens,
            self.output_tokens,
            self.cache_read_tokens,
            self.cache_write_tokens,
        )
        return sum(t * p for t, p in zip(tokens, (i, o, r, w), strict=True)) / 1_000_000


def total_cost(usages: Sequence[Usage]) -> float | None:
    costs = [u.cost_usd for u in usages]
    return None if any(c is None for c in costs) else sum(c for c in costs if c is not None)


@dataclass(frozen=True)
class Completion:
    text: str
    """The JSON text of the structured output."""
    content: list[dict[str, Any]]
    """Every content block as returned (thinking included), to send back unchanged."""
    stop_reason: str
    usage: Usage
    request_id: str | None = None


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    messages: list[dict[str, Any]]
    schema: dict[str, Any]
    max_tokens: int
    effort: Effort


class LLM(Protocol):
    def complete(self, request: Request) -> Completion: ...


class AnthropicLLM:
    """Streaming Messages API with adaptive thinking, structured output, a cached
    system prompt and server-side refusal fallbacks."""

    ATTEMPTS = 3
    """A stream that drops mid-body (or a 5xx) isn't retried by the SDK: retry it here."""

    def __init__(self, client: Any = None, sleep: Callable[[float], None] = time.sleep) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.sleep = sleep

    def complete(self, request: Request) -> Completion:
        import anthropic

        for attempt in range(1, self.ATTEMPTS + 1):
            try:
                return self._complete_once(request)
            except (anthropic.APIConnectionError, anthropic.InternalServerError) as e:
                if attempt == self.ATTEMPTS:
                    raise _llm_error(e) from e
                self.sleep(2.0 * 2 ** (attempt - 1))
            except anthropic.APIError as e:
                raise _llm_error(e) from e
        raise AssertionError("unreachable")

    def _complete_once(self, request: Request) -> Completion:
        with self.client.beta.messages.stream(
            model=request.model,
            max_tokens=request.max_tokens,
            system=[
                {"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}
            ],
            messages=request.messages,
            thinking={"type": "adaptive"},
            output_config={
                "effort": request.effort,
                "format": {"type": "json_schema", "schema": request.schema},
            },
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
        return _completion(message)


def _llm_error(e: Exception) -> LLMError:
    import anthropic

    match e:
        case anthropic.AuthenticationError():
            return LLMError("Claude rejected the credentials (ANTHROPIC_API_KEY)")
        case anthropic.RateLimitError():
            return LLMError("Claude is rate limiting us; try again later")
        case anthropic.APIStatusError():
            return LLMError(f"Claude API error {e.status_code}: {e.message}")
        case anthropic.APIConnectionError():
            return LLMError(f"cannot reach the Claude API: {e}")
        case _:
            return LLMError(f"Claude API error: {e}")


def _completion(message: Any) -> Completion:
    u = message.usage
    usage = Usage(
        model=str(message.model),
        input_tokens=u.input_tokens or 0,
        output_tokens=u.output_tokens or 0,
        cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )
    stop = str(message.stop_reason)
    if stop == "refusal":
        details = getattr(message, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        raise LLMRefusalError(f"Claude declined the request (category: {category})")
    if stop == "max_tokens":
        raise LLMError("Claude's answer was cut off at max_tokens")
    content = cast(list[dict[str, Any]], message.to_dict()["content"])
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    return Completion(
        text=text,
        content=content,
        stop_reason=stop,
        usage=usage,
        request_id=getattr(message, "_request_id", None),
    )


# ---------------------------------------------------------------- recording and replay


@dataclass
class ReplayLLM:
    """Test double: returns recorded completions in order and keeps the requests."""

    completions: list[Completion]
    requests: list[Request] = field(default_factory=list[Request])

    @classmethod
    def from_files(cls, *paths: Path) -> ReplayLLM:
        return cls([load_completion(p) for p in paths])

    def complete(self, request: Request) -> Completion:
        self.requests.append(request)
        if not self.completions:
            raise AssertionError("ReplayLLM ran out of recorded completions")
        return self.completions.pop(0)


@dataclass
class RecordingLLM:
    """Wraps a real LLM and saves each completion as a fixture (bigoh record-llm)."""

    inner: LLM
    out_dir: Path
    prefix: str
    count: int = 0

    def complete(self, request: Request) -> Completion:
        completion = self.inner.complete(request)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / f"{self.prefix}_{self.count}.json"
        self.count += 1
        save_completion(completion, path, request)
        return completion


def save_completion(c: Completion, path: Path, request: Request | None = None) -> None:
    data: dict[str, Any] = {
        "text": c.text,
        "content": [b for b in c.content if b.get("type") == "text"],
        "stop_reason": c.stop_reason,
        "usage": asdict(c.usage),
    }
    if request is not None:
        data["request"] = {"model": request.model, "effort": request.effort}
    path.write_text(json.dumps(data, indent=1) + "\n")


def load_completion(path: Path) -> Completion:
    data = json.loads(path.read_text())
    return Completion(
        text=data["text"],
        content=data["content"],
        stop_reason=data["stop_reason"],
        usage=Usage(**data["usage"]),
    )
