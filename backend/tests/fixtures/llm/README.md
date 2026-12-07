Recorded Claude responses, replayed by tests through `ReplayLLM`. Record new ones
with `uv run bigoh make <n> --record tests/fixtures/llm` (or `bigoh plan … --record`):
each response is saved as `<prefix>_<k>.json` (text blocks only, plus usage).

- 0003_0.json: Opus 5.5 planning #3 (first live run, 2026-12-07): valid on the
  first try, verified, rendered.

Code inside a recording was written by Claude: tests may parse and validate it
in-process, but only ever run it in the sandbox (`docker`-marked tests).
tests/test_pipeline.py still builds synthetic completions from the reviewed
fixture lessons, because it runs their code in-process.
