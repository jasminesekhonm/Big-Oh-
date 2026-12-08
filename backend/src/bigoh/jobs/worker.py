"""arq worker: `uv run arq bigoh.jobs.worker.WorkerSettings`.

Generated code never runs here: every stage that executes a solution or renders a
scene goes through the sandbox runner. This process only orchestrates.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from arq.connections import RedisSettings

from bigoh.config import settings
from bigoh.jobs.pipeline import Models, Pipeline
from bigoh.jobs.service import run_job
from bigoh.leetcode.client import LeetCodeClient
from bigoh.llm.client import AnthropicLLM
from bigoh.sandbox import get_runner
from bigoh.storage import get_storage

JOB_TIMEOUT_S = 40 * 60
"""Planning + up to 3 repairs + 2 beat revisions + a 600 s render, with room to spare."""


def make_pipeline(work_dir: Path, on_stage: Callable[[str], None]) -> Pipeline:
    cfg = settings()
    return Pipeline(
        llm=AnthropicLLM(),
        runner=get_runner(cfg),
        image=cfg.sandbox_image,
        leetcode=LeetCodeClient(cfg.cache_dir / "leetcode"),
        models=Models(
            cfg.llm_planner_model,
            cfg.llm_repair_model,
            cfg.llm_planner_effort,
            cfg.llm_repair_effort,
        ),
        work_dir=work_dir,
        say=lambda _m: None,
        on_stage=on_stage,
    )


async def run(ctx: dict[str, Any], job_id: str) -> None:
    cfg = settings()
    await asyncio.to_thread(
        run_job,
        job_id,
        make_pipeline=make_pipeline,
        storage=get_storage(cfg),
        jobs_dir=cfg.jobs_dir,
    )


class WorkerSettings:
    functions: ClassVar[list[Any]] = [run]
    redis_settings = RedisSettings.from_dsn(settings().redis_url)
    max_jobs = settings().worker_max_jobs
    job_timeout = JOB_TIMEOUT_S
    max_tries = 1  # a failed job is reported, not silently retried (it costs tokens)
    keep_result = 3600
