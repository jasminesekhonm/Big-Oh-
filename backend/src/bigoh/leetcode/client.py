"""All LeetCode access lives here: number → slug → Problem.

LeetCode's endpoints are unofficial. /api/problems/all/ sits behind a bot
challenge, so both lookups use the GraphQL endpoint: a keyword search for the
number (exact frontend-id match), then question(titleSlug). Requests go one at a
time with a minimum spacing and exponential backoff, and results are cached on
disk (slugs forever, details for a week) so a popular problem is fetched once.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx

from bigoh.leetcode.models import Param, Problem, Signature

GRAPHQL_URL = "https://leetcode.com/graphql"
USER_AGENT = "bigoh/0.1"
DETAILS_TTL = timedelta(days=7)

SEARCH_QUERY = """
query search($kw: String) {
  questionList(categorySlug: "all-code-essentials", skip: 0, limit: 20,
               filters: {searchKeywords: $kw}) {
    data { questionFrontendId titleSlug isPaidOnly }
  }
}"""

QUESTION_QUERY = """
query question($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    questionFrontendId title titleSlug difficulty isPaidOnly
    content exampleTestcases metaData topicTags { name }
  }
}"""


class LeetCodeError(RuntimeError):
    """LeetCode could not be reached or answered with something unexpected."""


class ProblemNotFoundError(LeetCodeError):
    pass


class PremiumProblemError(LeetCodeError):
    """The statement is behind LeetCode Premium; the UI offers "paste the problem"."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(f"#{problem.id} {problem.title} is a premium problem, so we can't read it")
        self.problem = problem


class LeetCodeClient:
    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        http: httpx.Client | None = None,
        min_interval_s: float = 1.0,
        retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.cache_dir = cache_dir
        self.http = http or httpx.Client(
            timeout=20,
            headers={"User-Agent": USER_AGENT, "Referer": "https://leetcode.com"},
        )
        self.min_interval_s = min_interval_s
        self.retries = retries
        self._sleep = sleep
        self._clock = clock
        self._now = now
        self._last_request: float | None = None

    # ------------------------------------------------------------------ public

    def fetch(self, number: int, *, refresh: bool = False) -> Problem:
        """The problem with private statement. Raises PremiumProblemError for paid-only."""
        cached = None if refresh else self._read_details(number)
        problem = cached or self._fetch_details(self.slug_for(number))
        if problem.id != number:
            raise LeetCodeError(f"asked for #{number}, LeetCode returned #{problem.id}")
        if cached is None:
            self._write_details(problem)
        if problem.paid_only:
            raise PremiumProblemError(problem)
        return problem

    def slug_for(self, number: int) -> str:
        slugs = self._read_slugs()
        if str(number) in slugs:
            return slugs[str(number)]
        data = self._graphql(SEARCH_QUERY, {"kw": str(number)})
        rows = _get(data, "questionList", "data")
        for row in cast(list[dict[str, Any]], rows or []):
            if str(row.get("questionFrontendId")) == str(number):
                slug = str(row["titleSlug"])
                slugs[str(number)] = slug
                self._write_slugs(slugs)
                return slug
        raise ProblemNotFoundError(f"no LeetCode problem #{number}")

    # ------------------------------------------------------------------ fetching

    def _fetch_details(self, slug: str) -> Problem:
        q = _get(self._graphql(QUESTION_QUERY, {"titleSlug": slug}), "question")
        if not isinstance(q, dict):
            raise ProblemNotFoundError(f"no LeetCode problem {slug!r}")
        return parse_question(cast(dict[str, Any], q))

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        delay = 1.0
        for attempt in range(self.retries + 1):
            self._pace()
            try:
                resp = self.http.post(GRAPHQL_URL, json={"query": query, "variables": variables})
            except httpx.HTTPError as e:
                if attempt == self.retries:
                    raise LeetCodeError(f"LeetCode is unreachable: {e}") from e
                self._sleep(delay)
                delay *= 2
                continue
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.retries:
                    raise LeetCodeError(f"LeetCode answered {resp.status_code} after retries")
                retry_after = resp.headers.get("Retry-After", "")
                self._sleep(float(retry_after) if retry_after.isdigit() else delay)
                delay *= 2
                continue
            if resp.status_code != 200:
                raise LeetCodeError(f"LeetCode answered {resp.status_code}")
            try:
                raw: Any = resp.json()
            except ValueError as e:
                raise LeetCodeError("LeetCode answered with something other than JSON") from e
            if not isinstance(raw, dict) or "data" not in raw:
                raise LeetCodeError(f"unexpected LeetCode response: {resp.text[:200]}")
            body = cast(dict[str, Any], raw)
            if body.get("errors") and not body.get("data"):
                raise LeetCodeError(f"LeetCode GraphQL error: {str(body['errors'])[:200]}")
            return cast(dict[str, Any], body["data"] or {})
        raise AssertionError("unreachable")

    def _pace(self) -> None:
        now = self._clock()
        if self._last_request is not None:
            wait = self.min_interval_s - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    # ------------------------------------------------------------------ cache

    def _read_slugs(self) -> dict[str, str]:
        path = self._cache_path("slugs.json")
        if path is None or not path.exists():
            return {}
        return cast(dict[str, str], json.loads(path.read_text()))

    def _write_slugs(self, slugs: dict[str, str]) -> None:
        if (path := self._cache_path("slugs.json")) is not None:
            _atomic_write(path, json.dumps(slugs, sort_keys=True))

    def _read_details(self, number: int) -> Problem | None:
        path = self._cache_path(f"problems/{number:04d}.json")
        if path is None or not path.exists():
            return None
        entry = json.loads(path.read_text())
        fetched = datetime.fromisoformat(entry["fetched_at"])
        if self._now() - fetched > DETAILS_TTL:
            return None
        return Problem.model_validate(entry["problem"])

    def _write_details(self, problem: Problem) -> None:
        path = self._cache_path(f"problems/{problem.id:04d}.json")
        if path is not None:
            entry = {"fetched_at": self._now().isoformat(), "problem": problem.model_dump()}
            _atomic_write(path, json.dumps(entry))

    def _cache_path(self, rel: str) -> Path | None:
        return None if self.cache_dir is None else self.cache_dir / rel


def parse_question(q: dict[str, Any]) -> Problem:
    """A Problem from GraphQL `question` fields (pure; tested on recorded responses)."""
    try:
        meta = json.loads(q.get("metaData") or "{}")
    except json.JSONDecodeError as e:
        raise LeetCodeError(f"bad metaData for {q.get('titleSlug')}") from e
    design = bool(meta.get("classname") or meta.get("systemdesign"))
    signature = None
    if not design and "name" in meta:
        signature = Signature(
            name=meta["name"],
            params=[Param(name=p["name"], type=p["type"]) for p in meta.get("params", [])],
            return_type=meta.get("return", {}).get("type", "void"),
        )
    examples = (
        parse_testcases(q.get("exampleTestcases") or "", [p.name for p in signature.params])
        if signature is not None
        else []
    )
    return Problem(
        id=int(q["questionFrontendId"]),
        slug=q["titleSlug"],
        title=q["title"],
        difficulty=q["difficulty"],
        tags=[str(t["name"]) for t in cast(list[dict[str, Any]], q.get("topicTags") or [])],
        paid_only=bool(q.get("isPaidOnly")),
        design=design,
        signature=signature,
        examples=examples,
        statement=q.get("content") or None,
    )


def parse_testcases(text: str, params: list[str]) -> list[dict[str, Any]]:
    """LeetCode's exampleTestcases: one JSON value per line, params in order, cases in a row.

    Lines that don't decode as JSON are kept as strings; an incomplete trailing case is
    dropped rather than guessed at.
    """
    if not params:
        return []
    values: list[Any] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            values.append(json.loads(line))
        except json.JSONDecodeError:
            values.append(line)
    n = len(params)
    return [
        dict(zip(params, values[i : i + n], strict=True)) for i in range(0, len(values) - n + 1, n)
    ]


def _get(data: dict[str, Any], *keys: str) -> Any:
    cur: Any = data
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cast(dict[str, Any], cur).get(k)
    return cur


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)
