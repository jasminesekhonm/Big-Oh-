from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bigoh.api.app import create_app
from bigoh.jobs.service import run_job
from tests.web_support import Fakes, factory_for, settings_for, storage_for


class Harness:
    def __init__(self, tmp: Path, **cfg: Any) -> None:
        self.cfg = settings_for(tmp, **cfg)
        self.factory = factory_for(self.cfg)
        self.queued: list[str] = []
        app = create_app(factory=self.factory, enqueue=self.queued.append, cfg=self.cfg)
        self.client = TestClient(app)

    def work(self, fakes: Fakes | None = None) -> None:
        """Run every queued job, as the worker would."""
        while self.queued:
            run_job(
                self.queued.pop(0),
                make_pipeline=(fakes or Fakes()).make_pipeline(),
                storage=storage_for(self.cfg),
                jobs_dir=self.cfg.jobs_dir,
                factory=self.factory,
            )


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path, admin_token="s3cret")


def test_a_job_is_queued_then_shared(h: Harness) -> None:
    r = h.client.post("/api/jobs", json={"problem": 1, "options": {"quality": "low"}})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["stage"] == "queued" and not job["cached"] and job["render"] is None
    assert h.queued == [job["id"]]
    again = h.client.post("/api/jobs", json={"problem": 1, "options": {"quality": "low"}}).json()
    assert again["id"] == job["id"] and h.queued == [job["id"]]
    assert h.client.get(f"/api/jobs/{job['id']}").json()["stage"] == "queued"
    # Browsers parse a zone-less time as local time: always send UTC explicitly.
    assert job["created_at"].endswith(("Z", "+00:00"))


@pytest.mark.parametrize(
    "body",
    [
        {"problem": 0},
        {"problem": 1, "options": {"quality": "4k"}},
        {"problem": 1, "options": {"narration": True}},
        {"problem": 1, "extra": 1},
    ],
)
def test_bad_requests_are_rejected(h: Harness, body: dict[str, Any]) -> None:
    assert h.client.post("/api/jobs", json=body).status_code == 422
    assert h.queued == []


def test_finished_job_problem_page_gallery_and_cache(h: Harness) -> None:
    job = h.client.post("/api/jobs", json={"problem": 1}).json()
    h.work()
    done = h.client.get(f"/api/jobs/{job['id']}").json()
    assert done["stage"] == "done" and done["quality"] == "medium"
    assert done["timings"]["render"] == 1.0
    video_url = done["render"]["video_url"]
    assert [c["title"] for c in done["render"]["chapters"]][:2] == ["Title", "The problem"]

    # The stored video is served from /media when storage is local.
    media = h.client.get(video_url.removeprefix("http://testserver"))
    assert media.status_code == 200 and media.content.startswith(b"\x00\x00\x00 ftyp")

    detail = h.client.get("/api/problems/1").json()
    assert detail["problem"]["title"] == "Two Sum"
    assert detail["problem"]["url"] == "https://leetcode.com/problems/two-sum/"
    assert detail["lesson"]["approaches"][0]["name"] == "Brute force"
    assert "class Solution" in detail["lesson"]["approaches"][-1]["code"]
    assert detail["render"]["video_url"] == video_url
    # Only our own words leave the API: never LeetCode's statement.
    assert "statement" not in json.dumps(detail)

    gallery = h.client.get("/api/problems").json()
    assert [g["problem"]["id"] for g in gallery] == [1]
    assert gallery[0]["summary"] == detail["lesson"]["summary"]

    cached = h.client.post("/api/jobs", json={"problem": 1}).json()
    assert cached["stage"] == "done" and cached["cached"] and cached["id"] != job["id"]
    assert cached["render"]["video_url"] == video_url and h.queued == []


def test_failed_job_shows_a_short_error(h: Harness) -> None:
    job = h.client.post("/api/jobs", json={"problem": 1}).json()
    h.work(Fakes(fail=RuntimeError("#1 is a premium problem\n/private/path")))
    failed = h.client.get(f"/api/jobs/{job['id']}").json()
    assert failed["stage"] == "failed" and failed["error"] == "#1 is a premium problem"
    # A failed job doesn't block a new attempt.
    retry = h.client.post("/api/jobs", json={"problem": 1}).json()
    assert retry["id"] != job["id"] and retry["stage"] == "queued"


def test_events_stream_ends_when_the_job_finishes(h: Harness) -> None:
    job = h.client.post("/api/jobs", json={"problem": 1}).json()
    h.work()
    with h.client.stream("GET", f"/api/jobs/{job['id']}/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    events = [e for e in body.split("\n\n") if e.startswith("event: job")]
    assert len(events) == 1
    data = json.loads(events[0].split("data: ", 1)[1])
    assert data["stage"] == "done"


def test_unknown_things_are_404(h: Harness) -> None:
    assert h.client.get("/api/jobs/nope").status_code == 404
    assert h.client.get("/api/jobs/nope/events").status_code == 404
    assert h.client.get("/api/problems/1").status_code == 404
    assert h.client.get("/api/problems").json() == []


def test_regenerate_needs_the_admin_token(h: Harness, tmp_path: Path) -> None:
    url = "/api/problems/1/regenerate"
    assert h.client.post(url, json={}).status_code == 401
    bad = {"Authorization": "Bearer wrong"}
    assert h.client.post(url, json={}, headers=bad).status_code == 401
    ok = {"Authorization": "Bearer s3cret"}
    r = h.client.post(url, json={"mode": "replan", "quality": "low"}, headers=ok)
    assert r.status_code == 200 and h.queued == [r.json()["id"]]

    off = Harness(tmp_path / "off")  # no ADMIN_TOKEN: regenerate is disabled
    assert off.client.post(url, json={}, headers=ok).status_code == 403


def test_openapi_is_served_for_the_frontend_types(h: Harness) -> None:
    spec = h.client.get("/api/openapi.json").json()
    assert {
        "/api/jobs",
        "/api/jobs/{job_id}",
        "/api/problems",
        "/api/problems/{problem_id}",
    } <= set(spec["paths"])
    assert "JobOut" in spec["components"]["schemas"]


def test_openapi_cli_prints_the_schema_without_a_server() -> None:
    from typer.testing import CliRunner

    from bigoh.cli import app

    result = CliRunner().invoke(app, ["openapi"])
    assert result.exit_code == 0, result.output
    assert "/api/jobs/{job_id}/events" in json.loads(result.output)["paths"]
