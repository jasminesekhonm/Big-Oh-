"""LLM layer: wire schema, prompts, planner and repair. Never calls the real API."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from bigoh.leetcode import Param, Problem, Signature
from bigoh.lesson import Lesson
from bigoh.llm.client import (
    FALLBACK_BETA,
    AnthropicLLM,
    Completion,
    LLMError,
    LLMRefusalError,
    ReplayLLM,
    Request,
    Usage,
    load_completion,
    save_completion,
    total_cost,
)
from bigoh.llm.planner import EXAMPLE_LESSON, PlanError, plan_lesson, system_prompt
from bigoh.llm.prompts import prompt_text, render
from bigoh.llm.repair import RepairError, repair_code
from bigoh.llm.schema import lesson_from_wire, lesson_to_wire, lesson_wire_schema
from bigoh.verify.models import Failure

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_lesson(pid: str) -> Lesson:
    return Lesson.model_validate_json((FIXTURES / "lessons" / f"{pid}.json").read_text())


def completion(payload: Any, model: str = "claude-opus-5-5") -> Completion:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return Completion(
        text=text,
        content=[{"type": "text", "text": text}],
        stop_reason="end_turn",
        usage=Usage(model, input_tokens=12_000, output_tokens=6_000, cache_read_tokens=4_000),
    )


TWO_SUM = Problem(
    id=1,
    slug="two-sum",
    title="Two Sum",
    difficulty="Easy",
    tags=["Array", "Hash Table"],
    signature=Signature(
        name="twoSum",
        params=[Param(name="nums", type="integer[]"), Param(name="target", type="integer")],
        return_type="integer[]",
    ),
    examples=[{"nums": [2, 7, 11, 15], "target": 9}],
    statement="<p>Placeholder.</p><pre><strong>Output:</strong> [0,1]\n</pre>",
)


# ---------------------------------------------------------------- schema and prompts


def _walk(node: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(node, dict):
        out.append(node)  # pyright: ignore[reportUnknownArgumentType]
        for v in node.values():  # pyright: ignore[reportUnknownVariableType]
            out += _walk(v)
    elif isinstance(node, list):
        for v in node:  # pyright: ignore[reportUnknownVariableType]
            out += _walk(v)
    return out


def test_wire_schema_is_structured_output_safe() -> None:
    schema = lesson_wire_schema()
    for node in _walk(schema):
        assert not {"minLength", "maxLength", "minimum", "maxItems", "minItems"} & set(node)
        if node.get("type") == "object" and "properties" in node:
            assert node["additionalProperties"] is False
    assert "example" not in schema["properties"] and "example_json" in schema["required"]
    assert not {"schema_version", "problem_id", "degraded"} & set(schema["properties"])
    view = schema["$defs"]["Binding"]["properties"]["view"]["enum"]
    assert "tree" not in view and {"array", "pointer", "hashmap"} <= set(view)


@pytest.mark.parametrize("pid", ["0001", "0070", "0121"])
def test_wire_round_trip(pid: str) -> None:
    lesson = fixture_lesson(pid)
    wire = json.loads(json.dumps(lesson_to_wire(lesson)))
    assert Lesson.model_validate(lesson_from_wire(wire, lesson.problem_id)) == lesson


def test_packaged_example_is_the_reviewed_fixture() -> None:
    assert json.loads(EXAMPLE_LESSON.read_text()) == json.loads(
        (FIXTURES / "lessons" / "0121.json").read_text()
    )


def test_prompts_render_completely() -> None:
    system = system_prompt()
    assert "$" not in system.replace("$$", "")
    assert "**hashmap**" in system
    assert "$example_lesson" in prompt_text("planner") and "$example_lesson" not in system
    assert "maxProfit" in system  # the worked example is spliced in
    assert render("repair_code").startswith("You fix one approach")
    with pytest.raises(KeyError):
        render("planner")


def test_prompts_ship_inside_the_wheel() -> None:
    pyproject = (Path(__file__).parents[1] / "pyproject.toml").read_text()
    assert '"prompts" = "bigoh/prompts"' in pyproject


# ---------------------------------------------------------------- planner


def test_plan_valid_on_first_try() -> None:
    llm = ReplayLLM([completion(lesson_to_wire(fixture_lesson("0001")))])
    result = plan_lesson(TWO_SUM, llm, "claude-opus-5-5", effort="high")
    assert result.lesson == fixture_lesson("0001") and result.attempts == 1
    req = llm.requests[0]
    assert (req.model, req.effort) == ("claude-opus-5-5", "high")
    message = req.messages[0]["content"]
    assert "twoSum(nums: integer[], target: integer) -> integer[]" in message
    assert "nums = [2, 7, 11, 15], target = 9 → [0, 1]" in message
    assert "<statement>" in message and "never quote it" in message
    assert req.schema == lesson_wire_schema()


def test_plan_retries_once_with_the_errors() -> None:
    bad = lesson_to_wire(fixture_lesson("0001"))
    bad["summary"] = "word " * 80
    good = lesson_to_wire(fixture_lesson("0001"))
    llm = ReplayLLM([completion(bad), completion(good)])
    result = plan_lesson(TWO_SUM, llm, "m")
    assert result.attempts == 2 and len(result.usages) == 2
    retry = llm.requests[1].messages[0]["content"]
    assert "summary: Value error, summary is longer than 60 words" in retry
    assert "You already wrote this lesson" in retry and '"summary": "word word' in retry


def test_plan_gives_up_after_one_retry() -> None:
    llm = ReplayLLM([completion("not json"), completion({"summary": "x"})])
    with pytest.raises(PlanError, match="still invalid"):
        plan_lesson(TWO_SUM, llm, "m")


def test_plan_refuses_design_problems() -> None:
    with pytest.raises(PlanError, match="design"):
        plan_lesson(TWO_SUM.model_copy(update={"signature": None}), ReplayLLM([]), "m")


# ---------------------------------------------------------------- repair


FAIL = Failure(
    approach=1,
    case=0,
    source="example",
    kind="wrong",
    args={"nums": [2, 7, 11, 15], "target": 9},
    expected=[0, 1],
    actual=[1, 1],
)


def test_repair_replaces_only_that_approach() -> None:
    lesson = fixture_lesson("0001")
    good = lesson.approaches[1].code
    raw = lesson.model_dump(mode="json")
    raw["approaches"][1]["code"] = good.replace("[seen[need], i]", "[i, i]")
    broken = Lesson.model_validate(raw)
    llm = ReplayLLM([completion({"code": good, "notes": "Returned i twice."}, "claude-sonnet-5-5")])
    result = repair_code(TWO_SUM, broken, 1, [FAIL], llm, "claude-sonnet-5-5")
    assert result.lesson == lesson and result.notes == "Returned i twice."
    sent = llm.requests[0].messages[0]["content"]
    assert "[wrong] input" in sent and "expected [0, 1]; got [1, 1]" in sent
    assert "  1  class Solution:" in sent and "Bound variables (keep them)" in sent


def test_repair_that_breaks_the_lesson_is_rejected() -> None:
    lesson = fixture_lesson("0001")
    llm = ReplayLLM([completion({"code": "def nope(): pass\n", "notes": "x"})])
    with pytest.raises(RepairError, match="breaks the lesson"):
        repair_code(TWO_SUM, lesson, 1, [FAIL], llm, "m")


# ---------------------------------------------------------------- client


class FakeMessage:
    def __init__(self, stop_reason: str = "end_turn", text: str = '{"a": 1}') -> None:
        self.model = "claude-opus-5-5"
        self.stop_reason = stop_reason
        self.stop_details = SimpleNamespace(category="cyber") if stop_reason == "refusal" else None
        self.usage = SimpleNamespace(
            input_tokens=100,
            output_tokens=50,
            cache_read_input_tokens=1000,
            cache_creation_input_tokens=0,
        )
        self._text = text

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": [
                {"type": "thinking", "thinking": "", "signature": "sig"},
                {"type": "text", "text": self._text},
            ]
        }


class FakeStream:
    def __init__(self, message: FakeMessage) -> None:
        self.message = message

    def __enter__(self) -> FakeStream:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_final_message(self) -> FakeMessage:
        return self.message


class FakeClient:
    def __init__(self, message: FakeMessage) -> None:
        self.calls: list[dict[str, Any]] = []
        outer = self

        class _Messages:
            def stream(self, **kw: Any) -> FakeStream:
                outer.calls.append(kw)
                return FakeStream(message)

        self.beta = SimpleNamespace(messages=_Messages())


REQ = Request(
    "claude-opus-5-5", "sys", [{"role": "user", "content": "hi"}], {"type": "object"}, 1000, "high"
)


def test_anthropic_request_shape() -> None:
    client = FakeClient(FakeMessage())
    c = AnthropicLLM(client).complete(REQ)
    kw = client.calls[0]
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["output_config"] == {
        "effort": "high",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }
    assert kw["betas"] == [FALLBACK_BETA] and kw["fallbacks"] == "default"
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert c.text == '{"a": 1}' and c.content[0]["type"] == "thinking"
    assert c.usage.cache_read_tokens == 1000


@pytest.mark.parametrize(
    ("stop", "error"), [("refusal", LLMRefusalError), ("max_tokens", LLMError)]
)
def test_anthropic_bad_stops(stop: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        AnthropicLLM(FakeClient(FakeMessage(stop))).complete(REQ)


def test_cost_and_recording_round_trip(tmp_path: Path) -> None:
    u = Usage("claude-opus-5-5", input_tokens=1_000_000, output_tokens=100_000)
    assert u.cost_usd == pytest.approx(4.0 + 2.0)  # pyright: ignore[reportUnknownMemberType]
    assert total_cost([u, Usage("mystery-model")]) is None
    c = completion({"x": 1})
    save_completion(c, tmp_path / "c.json", REQ)
    back = load_completion(tmp_path / "c.json")
    assert back.text == c.text and back.usage == c.usage


# ---------------------------------------------------------------- recorded responses


LONGEST_SUBSTRING = Problem(
    id=3,
    slug="longest-substring-without-repeating-characters",
    title="Longest Substring Without Repeating Characters",
    difficulty="Medium",
    tags=["Hash Table", "String", "Sliding Window"],
    signature=Signature(
        name="lengthOfLongestSubstring",
        params=[Param(name="s", type="string")],
        return_type="integer",
    ),
    examples=[{"s": "abcabcbb"}, {"s": "bbbbb"}, {"s": "pwwkew"}],
)


def test_recorded_plan_for_3_validates() -> None:
    """A real Opus 5.5 response (bigoh make 3 --record): parses and validates as recorded."""
    llm = ReplayLLM.from_files(FIXTURES / "llm" / "0003_0.json")
    result = plan_lesson(LONGEST_SUBSTRING, llm, "claude-opus-5-5")
    lesson = result.lesson
    assert result.attempts == 1 and lesson.problem_id == 3
    assert [a.time.big_o for a in lesson.approaches] == ["O(n^2)", "O(n)"]
    assert {b.view for a in lesson.approaches for b in a.bindings} <= {
        "string",
        "pointer",
        "set",
        "scalar",
    }
    assert len(lesson.example["s"]) <= 8


class FlakyClient:
    """Drops the stream mid-body `failures` times, then answers."""

    def __init__(self, failures: int) -> None:
        import anthropic
        import httpx2

        self.calls = 0
        outer = self
        drop = anthropic.APIConnectionError(
            message="peer closed connection", request=httpx2.Request("POST", "https://x")
        )

        class _Messages:
            def stream(self, **kw: Any) -> FakeStream:
                outer.calls += 1
                if outer.calls <= failures:
                    raise drop
                return FakeStream(FakeMessage())

        self.beta = SimpleNamespace(messages=_Messages())


def test_dropped_stream_is_retried() -> None:
    client, waits = FlakyClient(failures=2), list[float]()
    c = AnthropicLLM(client, sleep=waits.append).complete(REQ)
    assert c.text == '{"a": 1}' and client.calls == 3 and waits == [2.0, 4.0]


def test_retries_give_up_with_a_clear_error() -> None:
    client = FlakyClient(failures=5)
    with pytest.raises(LLMError, match="cannot reach the Claude API"):
        AnthropicLLM(client, sleep=lambda _: None).complete(REQ)
    assert client.calls == AnthropicLLM.ATTEMPTS
