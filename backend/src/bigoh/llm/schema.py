"""The Lesson as Claude writes it: Lesson.model_json_schema(), made fit for structured output.

Changes from the Lesson schema:
- fields we fill in ourselves are dropped (schema_version, problem_id, custom_scene, degraded);
- `example` (a free-form dict, which structured output can't express) becomes
  `example_json`, a JSON-encoded string;
- Binding.view is narrowed to the views the composer can draw today;
- constraints structured output doesn't support (lengths, numeric bounds) are removed:
  Pydantic still enforces them on the way back in, and errors go back to Claude once.
"""

from __future__ import annotations

import copy
import json
from typing import Any, cast

from bigoh.compose.layout import SUPPORTED_VIEWS
from bigoh.lesson import LESSON_SCHEMA_VERSION, Lesson

OURS = ("schema_version", "problem_id", "custom_scene", "degraded")
UNSUPPORTED = (
    "minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "multipleOf", "minItems", "maxItems", "uniqueItems", "pattern",
)  # fmt: skip


def lesson_wire_schema() -> dict[str, Any]:
    schema = copy.deepcopy(Lesson.model_json_schema())
    props: dict[str, Any] = schema["properties"]
    for key in OURS:
        props.pop(key, None)
    example = props.pop("example")
    props_ordered: dict[str, Any] = {}
    for key, value in props.items():
        props_ordered[key] = value
        if key == "summary":
            props_ordered["example_json"] = {
                "type": "string",
                "description": "A JSON object (as a string). " + example.get("description", ""),
            }
    schema["properties"] = props_ordered
    schema["required"] = [
        k for k in props_ordered if k in schema["required"] or k == "example_json"
    ]
    binding = schema["$defs"]["Binding"]["properties"]["view"]
    binding["enum"] = list(SUPPORTED_VIEWS)
    _strip(schema)
    return schema


def _strip(node: Any) -> None:
    if isinstance(node, dict):
        d = cast(dict[str, Any], node)
        for key in UNSUPPORTED:
            d.pop(key, None)
        if d.get("type") == "object" and "properties" in d:
            d["additionalProperties"] = False
        for value in d.values():
            _strip(value)
    elif isinstance(node, list):
        for item in cast(list[Any], node):
            _strip(item)


class WireError(ValueError):
    pass


def lesson_from_wire(wire: dict[str, Any], problem_id: int) -> dict[str, Any]:
    """The Lesson dict for Claude's output (not yet validated)."""
    data = dict(wire)
    raw = data.pop("example_json", None)
    if not isinstance(raw, str):
        raise WireError("example_json must be a string holding a JSON object")
    try:
        example = json.loads(raw)
    except json.JSONDecodeError as e:
        raise WireError(f"example_json is not valid JSON: {e}") from e
    if not isinstance(example, dict):
        raise WireError("example_json must encode a JSON object")
    return {
        "schema_version": LESSON_SCHEMA_VERSION,
        "problem_id": problem_id,
        **data,
        "example": example,
    }


def lesson_to_wire(lesson: Lesson) -> dict[str, Any]:
    """The inverse, for showing Claude a worked example in the prompt."""
    data = lesson.model_dump(mode="json", exclude=set(OURS))
    example = data.pop("example")
    out: dict[str, Any] = {}
    for key, value in data.items():
        out[key] = value
        if key == "summary":
            out["example_json"] = json.dumps(example)
    return out
