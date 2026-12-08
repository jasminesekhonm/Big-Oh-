"""ASGI entry point: `uv run fastapi dev src/bigoh/api/main.py`."""

from bigoh.api.app import create_app

app = create_app()
