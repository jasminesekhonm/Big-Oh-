"""Expected outputs of LeetCode's examples, read from the (private) statement HTML.

exampleTestcases carries inputs only; outputs appear in the statement as
"<strong>Output:</strong> [0,1]" (older <pre> blocks) or inside
<span class="example-io">…</span> (newer blocks). Anything that doesn't decode
cleanly becomes None, and the verifier then relies on differential testing.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

_OUTPUT = re.compile(r"Output:?\s*</strong>\s*:?\s*(.*?)(?:\n|</p>|<strong>|</pre>|$)", re.S)
_TAG = re.compile(r"<[^>]+>")


def expected_outputs(statement: str | None, count: int) -> list[Any | None]:
    """count expected outputs, aligned with Problem.examples; all None if they don't line up."""
    if not statement:
        return [None] * count
    found = [_decode(m.group(1)) for m in _OUTPUT.finditer(statement)]
    if len(found) != count:
        return [None] * count
    return found


def _decode(fragment: str) -> Any | None:
    text = html.unescape(_TAG.sub("", fragment)).strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None
