"""Putting jobs on the arq queue. The API depends on the Enqueue protocol, so tests
pass a fake and never need Redis."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from bigoh.config import settings


class ArqEnqueue:
    """Enqueue from sync code (FastAPI's threadpool): a private event loop owns the pool."""

    def __init__(self, redis_url: str | None = None) -> None:
        self._settings = RedisSettings.from_dsn(redis_url or settings().redis_url)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._pool: ArqRedis | None = None

    def _call[T](self, coro: Coroutine[Any, Any, T]) -> T:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout=10)

    async def _enqueue(self, job_id: str) -> None:
        if self._pool is None:
            self._pool = await create_pool(self._settings)
        # _job_id makes enqueueing idempotent: the same job is never queued twice.
        await self._pool.enqueue_job("run", job_id, _job_id=job_id)

    def __call__(self, job_id: str) -> None:
        self._call(self._enqueue(job_id))
