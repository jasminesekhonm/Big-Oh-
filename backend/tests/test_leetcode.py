"""LeetCode client against recorded-shape responses (httpx.MockTransport, no network)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from bigoh.leetcode import (
    LeetCodeClient,
    LeetCodeError,
    PremiumProblemError,
    Problem,
    ProblemNotFoundError,
)
from bigoh.leetcode.client import parse_question, parse_testcases

FIX = Path(__file__).parent / "fixtures" / "leetcode"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIX / name).read_text())


class FakeLeetCode:
    """Answers GraphQL by query kind; can be told to fail the first N requests."""

    def __init__(self, *, fail_with: list[int] | None = None) -> None:
        self.requests: list[dict[str, Any]] = []
        self.fail_with = list(fail_with or [])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.fail_with:
            return httpx.Response(self.fail_with.pop(0), headers={"Retry-After": "2"})
        variables = body["variables"]
        if "kw" in variables:
            name = {"1": "search_1.json"}.get(variables["kw"], "search_none.json")
        else:
            slug = variables["titleSlug"]
            name = f"question_{slug}.json" if (FIX / f"question_{slug}.json").exists() else None
            if name is None:
                return httpx.Response(200, json={"data": {"question": None}})
        return httpx.Response(200, json=load(name))


def client(
    fake: FakeLeetCode, tmp_path: Path | None = None, **kw: Any
) -> tuple[LeetCodeClient, list[float]]:
    sleeps: list[float] = []
    c = LeetCodeClient(
        tmp_path,
        http=httpx.Client(transport=httpx.MockTransport(fake)),
        sleep=sleeps.append,
        clock=lambda: 0.0,
        **kw,
    )
    return c, sleeps


def test_fetch_two_sum(tmp_path: Path) -> None:
    fake = FakeLeetCode()
    c, _ = client(fake, tmp_path)
    p = c.fetch(1)
    assert (p.id, p.slug, p.title, p.difficulty) == (1, "two-sum", "Two Sum", "Easy")
    assert p.tags == ["Array", "Hash Table"]
    assert p.signature is not None and p.signature.name == "twoSum"
    assert [x.type for x in p.signature.params] == ["integer[]", "integer"]
    assert p.signature.return_type == "integer[]"
    assert p.examples == [
        {"nums": [2, 7, 11, 15], "target": 9},
        {"nums": [3, 2, 4], "target": 6},
        {"nums": [3, 3], "target": 6},
    ]
    assert p.statement and p.public().statement is None
    assert len(fake.requests) == 2  # search, then details


def test_cache_means_one_fetch_per_problem(tmp_path: Path) -> None:
    fake = FakeLeetCode()
    c, _ = client(fake, tmp_path)
    c.fetch(1)
    again, _ = client(fake, tmp_path)
    assert again.fetch(1).title == "Two Sum"
    assert len(fake.requests) == 2


def test_details_cache_expires_but_slug_does_not(tmp_path: Path) -> None:
    fake = FakeLeetCode()
    c, _ = client(fake, tmp_path)
    c.fetch(1)
    later = datetime.now(UTC) + timedelta(days=8)
    stale, _ = client(fake, tmp_path, now=lambda: later)
    stale.fetch(1)
    assert [("kw" in r["variables"]) for r in fake.requests] == [True, False, False]


def test_requests_are_spaced_and_retried_politely() -> None:
    fake = FakeLeetCode(fail_with=[429, 503])
    c, sleeps = client(fake, min_interval_s=1.0)
    c.fetch(1)
    # 1 s spacing before every request after the first; Retry-After honoured, then backoff.
    assert 2.0 in sleeps and sleeps.count(1.0) >= 3
    assert len(fake.requests) == 4


def test_gives_up_with_a_clear_error() -> None:
    c, _ = client(FakeLeetCode(fail_with=[503] * 10), retries=2)
    with pytest.raises(LeetCodeError, match="503 after retries"):
        c.fetch(1)


def test_unknown_number() -> None:
    c, _ = client(FakeLeetCode())
    with pytest.raises(ProblemNotFoundError, match="#99999"):
        c.fetch(99999)


def test_premium_problem_carries_metadata(tmp_path: Path) -> None:
    (tmp_path / "slugs.json").write_text(json.dumps({"1999": "paid"}))
    c, _ = client(FakeLeetCode(), tmp_path)
    with pytest.raises(PremiumProblemError) as e:
        c.fetch(1999)
    assert e.value.problem.title == "Some Premium Problem" and e.value.problem.statement is None


def test_design_problem_has_no_signature() -> None:
    p = parse_question(load("question_lru-cache.json")["data"]["question"])
    assert p.design and p.signature is None and p.examples == []


def test_linked_list_examples_stay_as_arrays() -> None:
    p = parse_question(load("question_reverse-linked-list.json")["data"]["question"])
    assert p.signature is not None and p.signature.params[0].type == "ListNode"
    assert p.examples == [{"head": [1, 2, 3, 4, 5]}, {"head": [1, 2]}, {"head": []}]


def test_parse_testcases_edge_cases() -> None:
    assert parse_testcases('"abc"\n2\n"de"', ["s", "k"]) == [{"s": "abc", "k": 2}]
    assert parse_testcases("not json\n", ["x"]) == [{"x": "not json"}]
    assert parse_testcases("", ["x"]) == []


def test_fixture_problems_still_load() -> None:
    for path in (Path(__file__).parent / "fixtures" / "problems").glob("*.json"):
        assert Problem.model_validate_json(path.read_text()).statement is None
