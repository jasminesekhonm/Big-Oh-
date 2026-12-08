<div align="center">

# Big Oh!

**From brute force to the “oh!”: animated explainers for coding problems, drawn from code that actually ran.**

Enter a LeetCode problem number. Big Oh! plans a lesson, tests every solution, records what each one does
step by step, and renders a 2–4 minute video that goes from the slow solution, through the wasted work, to the
optimal trick and its code.

[**Live site:** `https://big-oh.example.com`](https://big-oh.example.com) &nbsp;·&nbsp;
[How it works](#how-it-works) &nbsp;·&nbsp; [Run it locally](#run-it-locally) &nbsp;·&nbsp; [API](#api)

<img src="docs/images/two-sum-hash-map.gif" alt="Animation: the one-pass hash map solution to Two Sum, stepping through the array while the code panel highlights each line" width="720">

<sub>A clip from the Two Sum video. Every value on screen comes from recording the real solution as it ran.</sub>

</div>

---

## Contents

- [What you get](#what-you-get)
- [A video, chapter by chapter](#a-video-chapter-by-chapter)
- [How it works](#how-it-works)
  - [The core idea](#the-core-idea)
  - [The pipeline](#the-pipeline)
  - [1. Fetch](#1-fetch) · [2. Plan](#2-plan) · [3. Verify](#3-verify) · [4. Trace](#4-trace) · [5. Compose](#5-compose) · [6. Render](#6-render) · [7. Publish](#7-publish)
- [The web app](#the-web-app)
- [Architecture](#architecture)
- [Safety: running untrusted code](#safety-running-untrusted-code)
- [Run it locally](#run-it-locally)
- [Command line](#command-line)
- [API](#api)
- [Development](#development)
- [Quality: the eval](#quality-the-eval)
- [Repository layout](#repository-layout)
- [Status and roadmap](#status-and-roadmap)
- [Notes and credits](#notes-and-credits)

---

## What you get

Type a problem number, say `1`, and press **Explain it**.

<img src="docs/images/site-home.png" alt="The Big Oh! home page: a headline, a problem-number field with a quality picker and an Explain it button, and a gallery of rendered problems" width="900">

A few minutes later you have a page like this: the video with clickable chapters, a short summary in our own
words, a link to the original problem, every approach with its time and space complexity and code, and the
reusable takeaway.

<img src="docs/images/site-problem.png" alt="The Two Sum page: the video paused on the hash map chapter, chapter buttons below it, and a side panel with the summary, approach tabs, O(n) time and space cards, the Python code and the takeaway" width="900">

If the problem has already been rendered, the page opens at once. Popular problems render only once.

---

## A video, chapter by chapter

Every video follows the same arc, and every chapter is a chapter marker you can jump to. These stills are from
the Two Sum video (example: `nums = [4, 9, 2, 7, 5]`, `target = 12`).

| | |
|:--:|:--:|
| <img src="docs/images/01-title.png" alt="Title card: #1 Two Sum, Easy, Array, Hash Table" width="420"><br>**Title.** Number, name, difficulty and topic tags. | <img src="docs/images/02-problem.png" alt="The example input array and target, with the answer [3, 4] boxed in green" width="420"><br>**The problem in pictures.** The example input and the goal, drawn with the same primitives the solutions use. |
| <img src="docs/images/03-brute-force.png" alt="Brute force trace: pointers i and j over the array, the two compared cells highlighted, the code panel highlighting the comparison line" width="420"><br>**Brute force.** The first iterations at normal speed, then a fast-forward with a counter of lines run. | <img src="docs/images/04-bottleneck.png" alt="O(n²) in red with the caption: every pair of positions may be checked" width="420"><br>**The bottleneck.** The exact repeated work the next approach removes. This chapter is never skipped. |
| <img src="docs/images/05-hash-map-miss.png" alt="Hash map trace: i at index 0, partner needed 8, an empty map, caption: 4 needs 8: not seen" width="420"><br>**The better idea, traced.** Each lookup is shown as a hit or a miss, evaluated against the real map. | <img src="docs/images/06-hash-map.png" alt="Later in the trace: the map holds 4, 9, 2 and 7 with their indices; caption: one lookup per number" width="420"><br>**…until the answer appears.** The highlighted code line stays in sync with the recorded step. |
| <img src="docs/images/07-showdown.png" alt="Complexity showdown: growth curves for O(n²) and O(n) on one axis, with a time and space table" width="420"><br>**Complexity showdown.** Every approach's growth curve on one set of axes, plus a time and space table. | <img src="docs/images/08-code.png" alt="The final input and answer [3, 4] shown next to the code" width="420"><br>**The code.** The final solution, revealed in chunks. |
| <img src="docs/images/09-takeaway.png" alt="Takeaway: when you need a partner whose value is fully determined by the current element, store past elements in a hash map" width="420"><br>**Takeaway.** The reusable pattern, and when to reach for it. | |

**Colors mean the same thing in every video:** <code>blue</code> values at rest · <code>yellow</code> what the algorithm
is looking at now · <code>green</code> a match or the answer · <code>red</code> rejected values and costs ·
<code>grey</code> finished · <code>teal</code> insights. The website uses the same palette and fonts.

> **Audio:** videos are silent for now. Each beat already has narration text, which sets how long it stays on
> screen; voice-over and captions are the next milestone.

---

## How it works

### The core idea

> **Claude writes the lesson. Running the real code drives the animation.**

Claude decides *what to teach*: the approaches from worst to best, the intuition, a small example that hits the
interesting branch, and which visuals fit. It never decides *what the data looks like*. Each solution runs in
a sandbox under a tracer, and the video animates that recording with a library of hand-built, tested
animation primitives. If the screen says `seen = {4: 0, 9: 1}` at some step, that's because the code really
had that map at that step.

An LLM can make up a convincing-looking intermediate state. A recording can't.

### The pipeline

Each stage turns one stored artifact into the next, so any stage can be re-run on its own: re-render without
calling Claude again, re-verify without re-fetching.

```mermaid
flowchart LR
    N(["#1"]) --> F[fetch]
    F -->|problem.json| P[plan]
    P -->|lesson.json| V[verify]
    V -->|verify.json| T[trace]
    T -->|traces.json| C[compose]
    C -->|scene.py| R[render]
    R -->|video.mp4 + chapters| U[publish]

    P -. Claude .- P
    V -. "failing test → Claude repairs the code (≤3×)" .-> P
    T -. "beats don't match the trace → Claude revises them (≤2×)" .-> P

    classDef llm fill:#2a2440,stroke:#8b7cf6,color:#e8e6e3
    classDef sandbox fill:#13283a,stroke:#5aa9f2,color:#e8e6e3
    class P llm
    class V,T,R sandbox
```

<sub>Purple: Claude. Blue: runs inside the no-network sandbox.</sub>

| # | Stage | Input → output | Where |
|---|---|---|---|
| 1 | **fetch** | problem number → `Problem` | `leetcode/` |
| 2 | **plan** | `Problem` → `Lesson` (one structured Claude call) | `llm/planner.py` |
| 3 | **verify** | `Lesson` → `VerifyReport` (tests, cross-checks, repair loop) | `verify/` |
| 4 | **trace** | `Lesson` → `TraceSet` (every variable, every step) | `trace/` |
| 5 | **compose** | `Lesson` + traces → `scene.py` | `compose/` |
| 6 | **render** | `scene.py` → MP4 + chapters (Manim) | `sandbox/` |
| 7 | **publish** | MP4 → object storage + database rows | `jobs/` |

The rest of this section follows **#1 Two Sum** through every stage, with real artifacts.

### 1. Fetch

The problem number becomes metadata: title, difficulty, tags, the function signature and the examples. The
statement itself is used only as private context for Claude; it's never stored in the database or shown in
the UI. The site shows our own short summary and links to the original.

```json
{ "id": 1, "slug": "two-sum", "title": "Two Sum", "difficulty": "Easy",
  "tags": ["Array", "Hash Table"],
  "signature": { "name": "twoSum", "params": [ {"name": "nums", "type": "integer[]"},
                                                {"name": "target", "type": "integer"} ],
                 "returns": "integer[]" } }
```

### 2. Plan

One Claude call returns a `Lesson` as structured output. It's validated against the Pydantic schema, and its
code is checked statically (with `ast`, never by running it): there must be a `class Solution`, bindings must
name real variables, and beat anchors must fall on statement lines. An excerpt:

```json
{
  "summary": "Given a list of integers and a target value, find the two different positions whose numbers add up to the target. Exactly one such pair exists. Return the two indices in either order.",
  "example": { "nums": [4, 9, 2, 7, 5], "target": 12 },
  "approaches": [
    { "name": "Brute force", "time": { "big_o": "O(n^2)", "why": "every pair of positions may be checked" },
      "bottleneck": "For every number it rescans all later numbers looking for its partner, even though the partner's value, target minus the number, is known exactly and could be looked up instantly." },
    { "name": "One-pass hash map",
      "idea": "Each number's partner must be exactly target minus that number. Walk once, remembering every number seen so far with its index, and ask the map whether the partner has already appeared.",
      "time":  { "big_o": "O(n)", "why": "one pass with constant-time map lookups" },
      "space": { "big_o": "O(n)", "why": "the map may store every number" },
      "bindings": [
        { "var": "nums", "view": "array" },
        { "var": "i",    "view": "pointer", "of": "nums" },
        { "var": "need", "view": "scalar",  "label": "partner needed" },
        { "var": "seen", "view": "hashmap", "label": "value → index" }
      ],
      "beats": [
        { "narration": "The first number is 4, so its partner would have to be 8. Nothing is stored yet, so we remember 4 at index 0.",
          "caption": "4 needs 8: not seen",
          "span": { "start": { "line": 4, "hit": 1 }, "end": { "line": 9, "hit": 1 } } }
      ] }
  ],
  "takeaway": "When you need a partner whose value is fully determined by the current element, store past elements in a hash map and look up the complement instead of searching for it."
}
```

Two details make this work:

- **Bindings** say how to draw each variable: `nums` as an array, `i` as a pointer into it, `seen` as a
  hash-map table. The planner can only pick from the primitives that exist; it can't invent new view types.
- **Beats anchor to code lines, not step numbers.** Claude writes the beats before anything has run, so it
  can't know that "the first time line 9 runs" is trace step 4. After tracing, an aligner resolves each
  `{line, hit}` to the recorded step. If a beat points at a line that never ran, Claude is asked to revise it.

### 3. Verify

Before anything is animated, every approach must be correct. In the sandbox, the harness runs each approach on:

- LeetCode's examples, with expected outputs read from the statement,
- the lesson's own example,
- inputs from a generator the planner wrote (`def generate(rng, n)`), up to large `n`,

and cross-checks the approaches against each other (a differential test). When there's no expected output,
the largest group of agreeing approaches wins. A slow brute force that times out on big inputs is skipped, not
failed.

```text
#1 Two Sum: 22 cases (3 with expected outputs)
  Brute force        ok
  One-pass hash map  ok
  complexity check   claims O(n), measured slope ~1.25 (a warning, never a failure, if off by > 0.5)
```

If an approach fails, Claude gets the failing input, the expected and actual output, and the code, and returns
corrected code only: at most 3 rounds. An approach that still fails is dropped and the lesson is marked
*degraded*. **Unverified code is never published as optimal.**

### 4. Trace

Each approach runs once more on the small example under `sys.settrace`, recording only the bound variables.
A snapshot is the state *before* its line runs; consecutive lines that change nothing visible merge into one
step. These are the real first steps of the hash map approach:

```text
step  line  code                         i   need  seen
   3     6  if need in seen:             0   –     {}
   4     9  seen[num] = i                0   8     {}          ← "4 needs 8: not seen"
   5     4  for i in range(len(nums)):   0   8     {4: 0}
   6     6  if need in seen:             1   8     {4: 0}
   7     9  seen[num] = i                1   3     {4: 0}      ← "9 needs 3: not seen"
   8     4  for i in range(len(nums)):   1   3     {4: 0, 9: 1}
   …
  17     –  return [3, 4]
```

In `traces.json` a step looks like this (dicts are encoded deterministically, in insertion order):

```json
{ "i": 7, "event": "line", "line": 9, "raw": [10, 11],
  "vars": { "nums": [4, 9, 2, 7, 5], "i": 1, "need": 3, "seen": { "__map__": [[4, 0]] } } }
```

### 5. Compose

The composer turns pairs of snapshots into semantic operations. Which operation depends on the view, so a map
change becomes `MapPut`, not "redraw everything":

```text
step 7 → 8:   MapPut(seen, 9 → 1)       the new row slides into the table
step 8 → 9:   PointerMove(i, 1 → 2)     the arrow slides one cell right
step 9 → 10:  ScalarSet(need, 3 → 10)   the box updates
```

Some lines change nothing, like `if need in seen:`, but they are the whole point. For those, the composer reads
the code's syntax tree (never running it) to find membership tests and subscript reads, evaluates them against
the snapshot on screen, and shows the hit or miss. So the miss in "9 needs 3: not seen" comes from the real map
too.

Each operation is an animation on a hand-built primitive:

| Primitive | Shows | Key operations |
|---|---|---|
| `ArrayView` | lists | `set_cell`, `highlight`, `window`, `swap` |
| `PointerView` | indices into an array or string | `point_to` (up to 4 lanes per array) |
| `HashMapView`, `SetView` | dicts and sets | `put`, `delete`, `lookup(hit=…)` |
| `GridView` | DP tables | `fill(r, c, v, from_cells=…)` with dependency arrows |
| `ScalarView` | single values | `set_value` |
| `CodePanel` | the solution | `focus(line)`, `reveal(lines)` |
| `ComplexityCard` | growth curves | `present(i)`, `crown(i)` |
| `OpCounter` | fast-forward | `tick(to)` |

Primitives are deterministic (same input, same frames), never call an LLM, and each has a golden-frame test.
The generated `scene.py` is a few lines that point at the lesson and traces; all layout and animation logic
lives in tested library code. A layout check rejects any frame where something leaves the safe area or text
overlaps.

### 6. Render

[Manim Community Edition](https://www.manim.community/) renders the scene inside the sandbox: 480p for previews,
720p by default, 1080p on request. Each chapter is a Manim section, which becomes a chapter marker.

### 7. Publish

The video and its chapter list go to S3-compatible storage (Cloudflare R2 in production), and the database
records the render under its cache key:

```text
(problem_id, pipeline_version, lesson_schema_version, quality, narration)
```

The same request again is answered from the cache immediately. Changing a prompt bumps `PIPELINE_VERSION`,
which makes every video eligible to be made again.

---

## The web app

| Live progress | When it can't be done |
|:--:|:--:|
| <img src="docs/images/site-progress.png" alt="Progress page for problem #20: four steps checked, Animating in progress with the hint: the longest step, a minute or three" width="440"> | <img src="docs/images/site-failed.png" alt="Progress page for #146: Fetching marked failed, and the message: #146 is a class-design problem (like LRU Cache); those aren't supported yet" width="440"> |
| Stages stream over server-sent events; the page opens the video when it's done. | Failures say which step stopped and why, in plain words. |

Pages:

| Path | What it shows |
|---|---|
| `/` | The problem form (480p preview or 720p) and the gallery of rendered problems |
| `/jobs/[id]` | Live progress: fetching → planning → verifying → tracing → animating → publishing |
| `/problems/[id]` | The video with chapters, the summary, a link to the problem on LeetCode, approaches with complexity and code, the takeaway |

Built with Next.js 16 (App Router, Cache Components), TypeScript strict and Tailwind 4. Its API types are
generated from the backend's OpenAPI schema, so the frontend and backend can't drift apart silently.

---

## Architecture

```mermaid
flowchart LR
    B["Browser<br/>(Next.js)"] -- "POST /api/jobs" --> A["API<br/>(FastAPI)"]
    A -- "SSE progress" --> B
    A -- enqueue --> Q[("Redis<br/>(arq)")]
    Q --> W["Worker"]
    W -- "docker run<br/>--network none" --> S["Sandbox<br/>tests · traces · Manim"]
    W -- "Claude API" --> L["Claude"]
    W --> D[("Postgres")]
    A --> D
    W -- "MP4 + chapters" --> O[("Object storage<br/>R2 / S3")]
    O -- CDN --> B
```

A job, end to end:

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant W as Worker
    participant S as Sandbox
    participant C as Claude
    participant O as Storage

    U->>A: POST /api/jobs {problem: 1}
    alt already rendered
        A-->>U: done (cached) + video URL
    else new
        A-->>U: job id (queued)
        U->>A: GET /api/jobs/{id}/events (SSE)
        A->>W: enqueue
        W->>C: plan the lesson (unless a verified one is stored)
        W->>S: verify every approach
        W->>S: trace the example
        W->>S: render with Manim
        W->>O: upload video + chapters
        A-->>U: stage events … done
        U->>U: open /problems/1
    end
```

| Piece | Local (`docker compose`) | Production (planned) |
|---|---|---|
| Frontend | `web` container | Vercel |
| API | `api` container | Fly.io or Railway |
| Worker + sandbox | `worker` + sibling sandbox containers | Modal or Fly Machines |
| Queue | Redis | Upstash Redis |
| Database | Postgres 17 | Neon or Supabase |
| Video storage | SeaweedFS (S3 API) | Cloudflare R2 + CDN |

---

## Safety: running untrusted code

Solutions are written by an LLM, so they're treated as untrusted. They never run in the API or worker process.
Every test, trace and render runs in a throwaway container:

```text
docker run --rm --network none --read-only --tmpfs /tmp:size=512m
           --cpus 2 --memory 2g --memory-swap 2g --pids-limit 256
           --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges
           --mount type=bind,source=<job dir>,target=/work   bigoh-worker …
```

- No network, no secrets: no host environment variable is passed in.
- Only the job directory is mounted. Only the documented outputs (`out/…`) come back.
- Hard timeouts: 10 s for tests and traces, 600 s for a render.
- Everything Claude returns is validated with Pydantic before it's used.

> In `docker compose` the worker reaches Docker through the host's socket, which is root-equivalent on that
> machine. That's fine for local use and a single VPS; production uses a hosted sandbox runner instead.

---

## Run it locally

**Needs:** Docker (Desktop on macOS), and an Anthropic API key for new problems.

```bash
git clone https://github.com/jasminesekhonm/Big-Oh-.git && cd Big-Oh-
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env
docker compose up --build
```

| Service | URL |
|---|---|
| Website | http://localhost:3000 |
| API docs | http://localhost:8000/api/docs |
| Video storage | http://localhost:8333/bigoh/ |

Ports taken? Use `API_PORT=8010 WEB_PORT=3001 docker compose up --build`. On Linux, also set `DOCKER_GID` to
your `docker` group id (`getent group docker | cut -d: -f3`).

**Seed lessons without spending tokens.** Lessons verified by `bigoh make` or `bigoh eval` can be loaded into the
database; web jobs then render them without calling Claude:

```bash
docker compose run --rm -T -v "$PWD/backend/.bigoh:/import:ro" worker bigoh import-lessons /import
# imported 25 lesson(s), skipped 0
```

### Without Docker Compose

```bash
# Backend: Python 3.12 and uv. macOS needs Cairo first: brew install cairo pkgconf
cd backend && uv sync
docker build -f ../worker.Dockerfile -t bigoh-worker ..     # the sandbox image
uv run fastapi dev src/bigoh/api/main.py                    # API on :8000 (SQLite, local media)
uv run arq bigoh.jobs.worker.WorkerSettings                 # worker (needs Redis)

# Frontend
cd apps/web && pnpm install && pnpm dev                     # :3000
```

---

## Command line

Every stage runs on its own: JSON in, JSON out.

```bash
cd backend
uv run bigoh fetch 1                          # → .bigoh/0001/problem.json
uv run bigoh plan  .bigoh/0001/problem.json   # → lesson.json   (calls Claude)
uv run bigoh verify .bigoh/0001/lesson.json   # → verify.json   (sandbox)
uv run bigoh trace  .bigoh/0001/lesson.json   # → traces.json   (sandbox)
uv run bigoh render .bigoh/0001/lesson.json -q low   # → video.mp4 (sandbox)

uv run bigoh make 1 --quality low             # all of the above, with repair loops
uv run bigoh eval --limit 5                   # the eval set, with a report
uv run bigoh demo ArrayView                   # render one primitive's demo scene
```

A full run of `bigoh make`:

```text
$ uv run bigoh make 1 --quality low
fetch…
plan…
verify…
trace…
render…
done in 74s, $0.118
.bigoh/0001/video.mp4
```

No API key? The test fixtures render with no LLM and no network:

```bash
uv run bigoh render tests/fixtures/lessons/0001.json -q low
```

---

## API

Base URL: `https://big-oh.example.com/api` (placeholder), or `http://localhost:8000/api` locally.
Interactive docs at `/api/docs`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/jobs` | Start a job, or get the finished render at once |
| `GET` | `/api/jobs/{id}` | Stage, error, timings, tokens and cost |
| `GET` | `/api/jobs/{id}/events` | Server-sent events, one per change, until done or failed |
| `GET` | `/api/problems` | The gallery |
| `GET` | `/api/problems/{id}` | Summary, lesson (approaches, complexity, code) and latest render |
| `POST` | `/api/problems/{id}/regenerate` | Re-render or re-plan (bearer `ADMIN_TOKEN`) |

Start a job:

```bash
curl -X POST https://big-oh.example.com/api/jobs \
  -H 'content-type: application/json' \
  -d '{"problem": 1, "options": {"quality": "medium"}}'
```

```json
{ "id": "908235800d2e4bc48fb051fa73b8ff1f", "problem_id": 1, "quality": "medium",
  "stage": "queued", "error": null, "failed_stage": null, "cached": false,
  "timings": {}, "tokens": {}, "cost_usd": null, "render": null,
  "created_at": "2026-12-08T00:17:31.516338Z", "updated_at": "2026-12-08T00:17:31.516338Z" }
```

Follow it:

```bash
curl -N https://big-oh.example.com/api/jobs/908235800d2e4bc48fb051fa73b8ff1f/events
```

```text
event: job
data: {"stage": "verifying", …}

event: job
data: {"stage": "rendering", …}

event: job
data: {"stage": "done", "render": {"video_url": "https://…/videos/0001/…-medium.mp4",
       "duration_s": 168.3, "chapters": [{"title": "Title", "start": 0.0, "end": 3.4},
       {"title": "The problem", "start": 3.4, "end": 17.9}, …]}, …}
```

Ask again and the answer is immediate: `"stage": "done", "cached": true`.

---

## Development

```bash
cd backend
uv run pytest -q                 # unit, pipeline and golden-frame tests: no network, no Claude
uv run pytest -m docker          # real sandbox containers
uv run pytest -m live            # calls Claude (needs ANTHROPIC_API_KEY)
uv run ruff check . && uv run ruff format . && uv run pyright   # strict

cd apps/web
pnpm lint && pnpm typecheck && pnpm build
pnpm gen:types                   # regenerate the API types from the backend schema
```

- **Tests never call Claude.** Recorded responses live in `backend/tests/fixtures/llm/` and are replayed.
- **Golden frames.** Each primitive's demo is rendered and compared to a PNG in `backend/tests/golden/`.
  Goldens are generated inside the worker image, so fonts and libraries match production:
  ```bash
  docker build -f worker.Dockerfile --target test -t bigoh-test .
  docker run --rm -v "$PWD/backend/tests/golden:/src/tests/golden" bigoh-test \
    pytest -q tests/test_golden.py --update-golden
  ```
- **Fixtures** (`backend/tests/fixtures/lessons/`): hand-written lessons for #1, #70 and #121 that every
  change is composed against, with strict layout checks.
- **Prompts** are versioned files in `backend/prompts/`. Changing one bumps `PIPELINE_VERSION`.

---

## Quality: the eval

`bigoh eval` runs 25 problems spanning the main patterns (hash maps, two pointers, sliding windows, stacks,
binary search, prefix products, Kadane, DP in 1D and 2D, greedy, bit tricks) through the live pipeline. The
latest run:

```text
plan valid 25/25 · tests pass 25/25 · differential 25/25 · verified 25/25 · rendered 25/25
code repairs needed 0 · cost $2.95 total ($0.12 per problem) · render ~45 s each at 480p
```

| # | Problem | Approaches |
|---|---|---|
| 1 | Two Sum | brute force → one-pass hash map |
| 3 | Longest Substring Without Repeating Characters | grow from every start → sliding window with last-seen index |
| 15 | 3Sum | all triples → sort, then two pointers |
| 53 | Maximum Subarray | every start → Kadane's algorithm |
| 70 | Climbing Stairs | plain recursion → bottom-up table → two rolling variables |
| 238 | Product of Array Except Self | brute force → prefix and suffix arrays → two running products |
| 300 | Longest Increasing Subsequence | DP over every earlier element → smallest tails with binary search |
| 1143 | Longest Common Subsequence | every subsequence → DP over prefixes |
| | | *…and 17 more in [`evals/problems.txt`](evals/problems.txt)* |

---

## Repository layout

```text
.
├── apps/web/                 Next.js front end
│   └── src/lib/api-types.ts  generated from the API's OpenAPI schema
├── backend/
│   ├── prompts/              planner.md, repair_code.md (versioned)
│   ├── src/bigoh/
│   │   ├── api/              FastAPI app and routes (SSE progress)
│   │   ├── db/               problems, lessons, renders, jobs
│   │   ├── jobs/             pipeline, job service, arq worker, eval
│   │   ├── leetcode/         number → slug → metadata, cached
│   │   ├── llm/              Claude client, structured output, cost tracking
│   │   ├── lesson/           the Lesson schema: the contract between every stage
│   │   ├── verify/           sandboxed test harness, differential tests, complexity check
│   │   ├── trace/            settrace recorder, aligner, snapshot diff → operations
│   │   ├── compose/          lesson + traces → scene; layout and lint checks
│   │   ├── visuals/          theme and animation primitives (+ demos)
│   │   ├── sandbox/          SandboxRunner, DockerRunner
│   │   ├── storage/          S3-compatible storage
│   │   └── cli.py            the `bigoh` CLI
│   └── tests/                unit, pipeline, golden frames, fixtures
├── docs/images/              the pictures in this README
├── evals/problems.txt        the eval set
├── worker.Dockerfile         sandbox image (+ API/worker `service` target)
└── docker-compose.yml        the whole app on one machine
```

---

## Status and roadmap

- [x] **M0 Contracts:** the Lesson schema and hand-written fixture lessons
- [x] **M1 Look and feel:** theme, primitives, composer
- [x] **M2 Trace-driven:** recorder, diff engine, sandbox
- [x] **M3 Planner:** LeetCode fetcher, planner, verifier and repair loop, `bigoh make`, `bigoh eval`
- [x] **M4 Web app:** API, worker, storage, website, `docker compose up`
- [ ] **M5 Breadth:** narration and captions; stacks, queues, heaps, linked lists, trees, graphs, recursion trees; class-design problems
- [ ] **M6 Ship:** deploy to `https://big-oh.example.com`, precompute popular problems, accounts, rate limits, cost dashboard

Known gaps: premium problems can't be fetched yet (a "paste the problem" fallback is planned), the player has
no poster frame, and videos have no sound until M5.

---

## Notes and credits

- **Inspired by the style of 3Blue1Brown.** Big Oh! borrows the feel (dark canvas, smooth transforms, color
  with meaning) and none of the branding. Animations use [Manim Community Edition](https://www.manim.community/).
- **LeetCode** problem statements are never reproduced. Pages show our own summary and link to the original
  problem. Big Oh! isn't affiliated with LeetCode.
- **Fonts:** [Inter](https://rsms.me/inter/) and [JetBrains Mono](https://www.jetbrains.com/lp/mono/)
  (no-ligatures build), both under the SIL Open Font License, bundled in the repo.
- **Lessons** are planned by [Claude](https://www.anthropic.com/claude); every data state on screen comes from
  executing the code.
