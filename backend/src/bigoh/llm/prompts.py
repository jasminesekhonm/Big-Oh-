"""Versioned prompt files (backend/prompts/*.md). Changing one bumps PIPELINE_VERSION."""

from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path
from string import Template

_REPO_PROMPTS = Path(__file__).resolve().parents[3] / "prompts"


def prompt_text(name: str) -> str:
    """The raw prompt: from the installed package (worker image) or the repo (dev)."""
    packaged = resources.files("bigoh") / "prompts" / f"{name}.md"
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    return (_REPO_PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values: str) -> str:
    """Fill $placeholders; a missing value is an error, not a silent blank."""
    return Template(prompt_text(name)).substitute(values)


def prompt_hash(name: str) -> str:
    return hashlib.sha256(prompt_text(name).encode()).hexdigest()[:12]
