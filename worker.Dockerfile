# Big Oh! worker image. It is also the sandbox image: tests, traces and renders of
# untrusted code run in containers of this image with no network, a read-only root
# and only the job directory mounted at /work (see backend/src/bigoh/sandbox/).
#
#   docker build -f worker.Dockerfile -t bigoh-worker .
#   docker build -f worker.Dockerfile --target test -t bigoh-test .   # pytest, goldens

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

# ---- build: compile pycairo against Cairo, install the locked deps into /opt/venv
FROM ${PYTHON_IMAGE} AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential pkg-config libcairo2-dev libpango1.0-dev \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN uv sync --frozen --no-dev --no-editable

# ---- build-dev: the same venv plus pytest/ruff/pyright, for the test target
FROM build AS build-dev
RUN uv sync --frozen --no-editable

# ---- runtime base: shared libraries only, no compilers
FROM ${PYTHON_IMAGE} AS runtime
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libcairo2 libpango-1.0-0 libpangocairo-1.0-0 fontconfig ffmpeg \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --create-home --shell /usr/sbin/nologin bigoh
# The sandbox runs with a read-only root: every cache (fontconfig, Typst, Manim)
# must land in the /tmp tmpfs. Bytecode is precompiled, so never write it.
ENV PATH=/opt/venv/bin:$PATH \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ---- test: run the suite (and regenerate goldens) with the worker's exact libraries
#   docker run --rm -v "$PWD/backend/tests/golden:/src/tests/golden" bigoh-test \
#     pytest -q tests/test_golden.py --update-golden
FROM runtime AS test
COPY --from=build-dev /opt/venv /opt/venv
COPY --from=build-dev --chown=1000:1000 /src /src
USER 1000:1000
WORKDIR /src
CMD ["pytest", "-q"]

# ---- worker (default target)
FROM runtime AS worker
COPY --from=build /opt/venv /opt/venv
USER 1000:1000
WORKDIR /work
CMD ["bigoh", "--help"]
