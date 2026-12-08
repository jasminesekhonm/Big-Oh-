"""Database access: synchronous SQLAlchemy 2.

Sync on purpose: the pipeline is synchronous (it shells out to the sandbox), the worker
runs it in a thread, and FastAPI runs plain `def` routes in its threadpool.
Tables are created on startup (create_all); migrations arrive with deployment (M6).
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

from bigoh.config import settings
from bigoh.db.models import Base, JobRow, LessonRow, ProblemRow, RenderRow, Stage

__all__ = [
    "Base", "JobRow", "LessonRow", "ProblemRow", "RenderRow", "Stage",
    "engine", "make_engine", "session", "sessions",
]  # fmt: skip


def make_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(url, connect_args={"check_same_thread": False})

        event.listen(eng, "connect", _sqlite_pragmas)
    else:
        eng = create_engine(url, pool_pre_ping=True)
    Base.metadata.create_all(eng)
    return eng


def _sqlite_pragmas(conn: Any, _record: Any) -> None:
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")  # the API and the worker share the file
    cur.close()


@lru_cache
def engine() -> Engine:
    return make_engine(settings().database_url)


@lru_cache
def sessions() -> sessionmaker[Session]:
    return sessionmaker(engine(), expire_on_commit=False)


@contextmanager
def session(factory: sessionmaker[Session] | None = None) -> Generator[Session]:
    """A session that commits on success and rolls back on error."""
    with (factory or sessions())() as s:
        try:
            yield s
            s.commit()
        except BaseException:
            s.rollback()
            raise
