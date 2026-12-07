Recorded Claude responses, replayed by tests through `ReplayLLM`. Record new ones
with `uv run bigoh make <n> --record tests/fixtures/llm` (or `bigoh plan … --record`):
each response is saved as `<prefix>_<k>.json` (text blocks only, plus usage).

Until real recordings exist, tests/test_llm.py and tests/test_pipeline.py build
synthetic completions from the hand-written fixture lessons (`lesson_to_wire`),
which exercises our side of the contract exactly but not Claude's behaviour.
