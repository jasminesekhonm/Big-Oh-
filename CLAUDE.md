CLAUDE.md: Big Oh!

Product name: Big Oh! It combines Big-O notation with the "oh!" moment when the optimal trick clicks. The exclamation mark belongs to the display name only (UI, title cards, page titles). Never use it in code identifiers, URLs, file names or package names: the repo is big-oh, the Python package bigoh, the CLI bigoh, and the site slug big-oh.

What this is

A hostable web app. A user enters a LeetCode problem number and gets back an animated explainer in the style of 3Blue1Brown, rendered with Manim Community Edition. The video goes from the brute-force solution to the optimal one, shows time and space complexity, and ends with the code.

Core idea: Claude writes the lesson, and running the real code drives the animation. Claude decides what to teach: the approaches, the intuition, a small example, and which visuals fit. We then run each solution in a sandbox, record what its variables actually do, and animate that recording with a library of hand-built, tested Manim primitives. The LLM never makes up what the array looks like at step 7. The tracer records it.

Status: greenfield. Build in the order given under Milestones and tick items off there.

Rules that must not be broken
Animations come only from real execution. Every on-screen data state comes from a trace recorded by trace/. An LLM never writes trace events or intermediate values.
LLM output is untrusted input. Validate it with Pydantic before using it. Run generated code only inside the sandbox (sandbox/): never in the API or worker process, never with network access, never with secrets in its environment.
Visual primitives are deterministic. The same input gives the same frames. visuals/ makes no LLM calls, does no I/O and uses no unseeded randomness.
The Lesson schema is the contract between the planner, verifier, tracer, composer and frontend. If you change it, bump LESSON_SCHEMA_VERSION, update the fixtures and regenerate the frontend types.
Prompts are versioned files in backend/prompts/*.md. Any prompt change bumps PIPELINE_VERSION, which is part of every cache key.
Tests never call the real Claude API. Use the recorded fixtures in tests/fixtures/llm/. Live tests carry @pytest.mark.live and are excluded by default.
Use Manim CE (manim), never ManimGL (manimgl). See Gotchas.
Never show LeetCode problem statements in full. Statements are used only as private context for the LLM. The UI shows our own short summary plus a link to the problem page.
No third-party branding. Don't use Pi creatures, the 3Blue1Brown logo or name, or the LeetCode logo in the product. "3B1B-style" describes the feel and is not a brand to copy.
Architecture
 Browser (Next.js) ──POST /jobs──► FastAPI ──enqueue──► Redis ──► Worker (arq)
     ▲      ▲                         │                             │
     │      └──── SSE progress ───────┤                             ├─► Sandbox (no network)
     │                                ▼                             │     ├─ run tests
     │                           Postgres  ◄────────────────────────┤     ├─ record traces
     └──── CDN ◄── Object storage (MP4, VTT, chapters) ◄────────────┘     └─ render Manim
Pipeline: each stage turns one stored artifact into the next
#	Stage	Input → Output	Where	Notes
1	fetch	problem number → Problem	leetcode/	Metadata and statement, cached in Postgres
2	plan	Problem → Lesson	llm/planner.py	One Claude call returning structured output that matches Lesson
3	verify	Lesson → VerifyReport	verify/	Examples, generated tests, brute-vs-optimal differential test; repair loop
4	trace	Lesson → list[Trace]	trace/	Runs each approach on the lesson's small example under sys.settrace
5	compose	Lesson + traces → scene.py	compose/	Deterministic code generation from visuals/ primitives
6	narrate	beats → audio + durations (optional)	narrate/	Speech is synthesized first and its durations set animation timing
7	render	scene.py → MP4	sandbox/	Preview with -ql, final with -qh
8	publish	MP4 → storage + Render row	jobs/	Chapters JSON and VTT captions

Every stage can be run on its own from the CLI with JSON in and JSON out. That makes the pipeline debuggable and cacheable: you can re-render a lesson without calling Claude again, or re-plan without fetching the problem again.

Repair loops (at most 3 attempts each, then degrade gracefully)
verify fails → send Claude the failing test, the expected and actual output and the code, and ask for a corrected Approach.code only.
render fails (escape-hatch scenes only) → send Claude the traceback and the scene source and ask for a corrected scene.
still failing → drop the broken approach or fall back to a video with only the code walkthrough. Mark the lesson degraded=true. Never publish unverified code as "optimal".
Core data contracts (backend/src/bigoh/lesson/)
python
class Complexity(BaseModel):
    big_o: str                 # "O(n^2)"; ComplexityCard renders it as math
    why: str                   # one sentence: "two nested loops over n elements"

class Binding(BaseModel):      # how to draw one variable of the solution
    var: str                   # local variable name: "nums", "i", "seen", "dp"
    view: Literal["array", "pointer", "hashmap", "set", "stack", "queue", "heap",
                  "linked_list", "tree", "graph", "grid", "string", "scalar"]
    of: str | None = None      # pointers only: the array or string it indexes
    label: str | None = None

class LineHit(BaseModel):     # "the 3rd time line 5 runs"
    line: int                  # 1-based line in Approach.code; must start a statement in a Solution method
    hit: int | Literal["last"] = 1   # counted over raw line events (all frames), before step merging

class StepSpan(BaseModel):
    start: LineHit
    end: LineHit

class Beat(BaseModel):
    narration: str             # at most 2 spoken sentences
    caption: str | None = None # at most 8 words on screen
    span: StepSpan | None = None   # what this beat animates; None for a beat with no trace
    speed: Literal["normal", "fast"] = "normal"

# Beats anchor to code lines, not trace step indices: the planner writes beats before
# anything is traced, so it can't know step numbers. After tracing, an aligner (trace/)
# resolves each LineHit to the merged trace step that contains that raw line event.

class Approach(BaseModel):
    name: str                  # "Brute force", "One-pass hash map"
    idea: str                  # the intuition in 1 or 2 sentences
    bottleneck: str | None     # the wasted work that motivates the next approach (None on the last)
    time: Complexity
    space: Complexity
    code: str                  # Python using LeetCode's `class Solution` signature
    bindings: list[Binding]
    beats: list[Beat]

class Lesson(BaseModel):
    schema_version: int
    problem_id: int
    summary: str               # in our own words, at most 60 words, never LeetCode's text
    example: dict[str, Any]    # small animation input (n ≤ 8) that exercises the key branch;
                               # keys are exactly the Solution method's parameter names
    approaches: list[Approach] # 2 or 3, ordered from worst to best complexity
    takeaway: str              # the reusable pattern: "complement lookup with a hash map"
    custom_scene: bool = False # escape hatch (M5)
    degraded: bool = False

The models forbid unknown fields and statically check (with ast, never by running it) that each approach's code has class Solution, that bindings name real variables, that pointers point into a bound array or string, and that beat anchors fall on statement lines.

Trace (trace/recorder.py): runs inside the sandbox and records only the variables named in bindings.

json
{ "approach": 1, "result": [0, 1], "truncated": false,
  "steps": [ {"i": 0, "line": 4, "event": "line", "vars": {"i": 0, "seen": {}, "nums": [2,7,11,15]}} ] }
Take snapshots with copy.deepcopy and a size cap. Stop at 5,000 steps (truncated=true).
Merge consecutive steps in which no bound variable changed, keeping the last line number.
trace/diff.py turns pairs of snapshots into semantic operations: PointerMove, CellSet, MapPut, MapDel, Push, Pop, ScalarSet, NodeVisit, Swap. The composer maps each operation to a primitive's animation. The line number drives the CodePanel highlight.

Test harness (verify/harness.py) uses LeetCode metaData (function name, parameter types, return type) to call Solution().<fn>(**args). It converts LeetCode's array encodings to ListNode/TreeNode and back. For problems where several answers are valid ("return any"), use a checker function and skip exact-match differential testing. Design problems (LRU Cache and others with operation and argument lists) are not supported until Milestone 5.

Visual system (backend/src/bigoh/visuals/)

Each primitive is a VGroup subclass with a small, typed API that returns Animations and never calls self.play itself. The composer decides timing.

Primitive	Key methods
ArrayView	set(i, v), highlight(i, color), window(lo, hi), swap(i, j)
PointerView	move_to(i) (arrow and label under an ArrayView or StringView index)
HashMapView, SetView	put(k, v), remove(k), lookup(k, hit: bool)
StackView, QueueView, HeapView	push, pop, peek
LinkedListView, TreeView, GraphView	visit(node), relink(a, b); layout computed once, deterministically
GridView	fill(r, c, v, from_cells=[...]), which draws arrows from the cells it depends on (DP tables)
ScalarView	set(v) for things like best = 5
CodePanel	focus(line), reveal(lines)
ComplexityCard	Big-O label plus growth curves on Axes comparing all approaches
OpCounter	Operation count that ticks during fast-forward

Every primitive has a demo scene in visuals/demos/ and a golden-frame test.

Escape hatch: if a problem needs a visual that no primitive covers, the planner may set custom_scene=true, and Claude writes a Manim CE Scene that uses the primitives together with plain Manim. That scene goes through the ManimGL lint, the sandbox and the render repair loop. When this keeps happening for the same kind of problem, build a new primitive instead.

Video structure (each section is a chapter and a Manim next_section)
Title (about 3 s): number, title, difficulty, pattern tag.
The problem in pictures: draw the example input with its primitives and state the goal.
Brute force: idea, then the animated trace (the first 2 or 3 iterations at normal speed, then fast-forward with OpCounter), then its complexity.
The bottleneck: highlight the repeated or wasted work on screen. This sets up the insight, so never skip it.
Better and optimal approaches: idea, then the animated trace with CodePanel beside it and the highlighted line synced to the trace.
Complexity showdown: all approaches' growth curves on one Axes, plus a time and space table.
Code: the final solution, revealed in chunks with short notes.
Takeaway: the pattern and when to use it.

Aim for 2 to 4 minutes per video.

Style guide
All colors are tokens in visuals/theme.py. Never hard-code a color anywhere else.
BG near-black background · INK light text · DATA blue for values at rest · ACTIVE yellow for what the algorithm is looking at now · GOOD green for a match or the answer · BAD red for rejected values or conflicts · MUTED grey for visited or finished · ACCENT teal for insight callouts.
A color means the same thing in every video.
Transform instead of cutting. Prefer Transform, ReplacementTransform, Indicate, Circumscribe, LaggedStart and FadeIn(shift=...).
Keep on-screen text short: at most 8 words of caption outside the CodePanel. The narration carries the explanation.
Every beat ends on a frame that makes sense as a still image.
Keep at least 0.5 units of margin from the frame edges. compose/layout_check.py rejects any scene whose mobjects leave the safe area or overlap other text.
Use one sans-serif font for prose and one monospace font for code, both set in theme.py.
Render math (Big-O) with MathTypst from manim[typst], which needs no TeX install. Use Text for everything else. Use MathTex only if Typst can't do what you need, and then add TeX to the worker image on purpose.
Repo layout
.
├── CLAUDE.md
├── docker-compose.yml          # api, worker, redis, postgres, minio: the whole app locally
├── apps/web/                   # Next.js (App Router, TypeScript strict, Tailwind)
│   └── src/lib/api-types.ts    # GENERATED from FastAPI OpenAPI; never edit by hand
├── backend/
│   ├── pyproject.toml          # uv project; manim pinned to one minor version
│   ├── prompts/                # planner.md, repair_code.md, repair_scene.md (versioned)
│   ├── src/bigoh/
│   │   ├── api/                # FastAPI app, routes, SSE
│   │   ├── jobs/               # arq worker, pipeline orchestration, stage enum
│   │   ├── leetcode/           # number → slug → metadata; cache; premium-problem handling
│   │   ├── llm/                # Anthropic client, prompt loader, structured output, cost tracking
│   │   ├── lesson/             # Pydantic models (source of truth) + version constants
│   │   ├── verify/             # harness, input generators, differential tests, complexity check
│   │   ├── trace/              # settrace recorder, snapshot diff → semantic ops
│   │   ├── sandbox/            # SandboxRunner protocol; DockerRunner (local), hosted runner
│   │   ├── visuals/            # theme.py, primitives, demos/
│   │   ├── compose/            # Lesson + traces → scene.py; ManimGL lint; layout check
│   │   ├── narrate/            # TTS interface; NoopTTS default
│   │   ├── storage/            # S3-compatible client (R2 in prod, MinIO locally)
│   │   └── cli.py              # `bigoh` Typer CLI
│   └── tests/
│       ├── fixtures/lessons/   # hand-written Lesson JSON (0001, 0070, 0121 to start)
│       ├── fixtures/llm/       # recorded Claude responses
│       └── golden/             # golden frames for primitives
├── evals/problems.txt          # ~25 problem numbers spanning the main patterns
├── worker.Dockerfile           # manim + cairo/pango + Python; also the sandbox image
└── infra/                      # fly.toml / modal app / deploy notes
Commands
bash
# Backend (Python 3.12, uv)
cd backend && uv sync
uv run fastapi dev src/bigoh/api/main.py            # API on :8000
uv run arq bigoh.jobs.worker.WorkerSettings          # worker
uv run pytest -q                                          # unit + golden (no live API)
uv run pytest -m live                                     # calls Claude; needs ANTHROPIC_API_KEY
uv run ruff check . && uv run ruff format . && uv run pyright

# Run single stages from the CLI (JSON in, JSON out)
uv run bigoh fetch 1                         # → .bigoh/0001/problem.json
uv run bigoh plan .bigoh/0001/problem.json    # → lesson.json (calls Claude)
uv run bigoh verify .bigoh/0001/lesson.json   # sandbox tests + differential
uv run bigoh trace .bigoh/0001/lesson.json    # → traces.json
uv run bigoh render .bigoh/0001/lesson.json --quality low   # compose + render
uv run bigoh make 1 --quality low            # every stage end to end
uv run bigoh render tests/fixtures/lessons/0001.json -q low   # no LLM, no network
uv run bigoh demo ArrayView                  # render a primitive's demo scene
uv run bigoh eval                            # run evals/problems.txt, print report

# Frontend
cd apps/web && pnpm install && pnpm dev     # :3000
pnpm gen:types                              # regenerate api-types.ts from :8000/openapi.json

# Everything
docker compose up --build

To check a primitive or layout by eye, render the last frame only: uv run manim -ql -s <file.py> <SceneName> (writes a PNG).

Environment variables (.env, never committed)
ANTHROPIC_API_KEY=
LLM_PLANNER_MODEL=claude-opus-5-5      # lesson planning
LLM_REPAIR_MODEL=claude-sonnet-5-5     # code and scene repair loops
DATABASE_URL=postgresql://...
REDIS_URL=redis://...
STORAGE_ENDPOINT=  STORAGE_BUCKET=  STORAGE_ACCESS_KEY_ID=  STORAGE_SECRET_ACCESS_KEY=
PUBLIC_VIDEO_BASE_URL=                 # CDN in front of the bucket
SANDBOX_BACKEND=docker                 # docker | hosted
TTS_PROVIDER=none                      # none | <provider>
PIPELINE_VERSION=1

Model IDs live in config, never in code.

API (FastAPI)
Method	Path	Purpose
POST	/api/jobs {problem: int, options: {quality, narration}}	Start a job. If the cache key already has a finished render, return it immediately.
GET	/api/jobs/{id}	Status, current stage, error, timings, token cost
GET	/api/jobs/{id}/events	Server-sent events stream of stage changes
GET	/api/problems/{id}	Summary, lesson (approaches, complexity, code), latest render
GET	/api/problems	Gallery of rendered problems
POST	/api/problems/{id}/regenerate	Authenticated; re-plan or re-render

Job stages: queued → fetching → planning → verifying → tracing → composing → narrating → rendering → publishing → done | failed.

Tables: problems, lessons (lesson JSON, pipeline_version, verified), renders (video URL, VTT URL, chapters, duration), jobs. Cache key: (problem_id, PIPELINE_VERSION, LESSON_SCHEMA_VERSION, quality, narration).

Sandbox

SandboxRunner.run(image, cmd, files, timeout_s) -> SandboxResult(stdout, stderr, exit_code, out_files).

Local DockerRunner flags: --network none --cpus 2 --memory 2g --pids-limit 256 --read-only --tmpfs /tmp:size=512m --user 1000:1000, with only the job directory mounted at /work. Timeouts: tests 10 s, trace 10 s, render 600 s. Pass no environment variables from the host. The hosted runner (Modal sandboxes or Fly Machines, chosen at deploy time) must keep the same guarantees.

LeetCode data (leetcode/)
Number to slug: https://leetcode.com/api/problems/all/ (map frontend_question_id to question__title_slug). Cache the whole map and refresh it daily.
Details: GraphQL https://leetcode.com/graphql question(titleSlug) gives title, difficulty, topicTags, content, exampleTestcases, metaData and isPaidOnly.
These endpoints are unofficial and can change or rate-limit us. Keep all access in one module, cache aggressively, send requests politely (one at a time, with backoff), and handle failure with a clear error.
Premium problems (isPaidOnly) and fetch failures: the UI offers a "paste the problem" fallback.
Prompting (prompts/planner.md)
Use tool use / structured output with the JSON Schema from Lesson.model_json_schema(), then validate with Pydantic. On a validation error, send the error back to Claude once.
Tell the planner to: order approaches from worst to best; make every bottleneck name the exact repeated work the next approach removes; choose an example with n ≤ 8 that hits the interesting branch (Two Sum's answer should not be at index 0 and 1); write the summary in its own words; bind only the variables that matter.
Give the planner the list of primitives and their capabilities. Never let it invent new view types.
Gotchas
Manim CE vs ManimGL. Grant Sanderson's manimgl has a different API, and LLMs mix the two. compose/lint.py rejects from manimlib, ShowCreation, TexText, self.embed(), CONFIG = { and OldTex. The CE equivalents are Create, Tex/Text and plain __init__ arguments.
Pin manim to one minor version (0.21.x at the time of writing). Minor releases break things. Code was fully rewritten in 0.19. In 0.21, Code ignores color overrides passed through paragraph_config, and syntax colors now come from the Pygments formatter_style. SurroundingRectangle arguments after the first are keyword-only. next_section takes section_type=. Check the installed version's docs instead of trusting memory, whether yours or the LLM's.
Since 0.19, Manim encodes video with pyav and no longer needs a system ffmpeg. The worker image still installs ffmpeg because we use it to mux narration audio and write chapter metadata.
Give each job its own media_dir so concurrent renders never share Manim's partial-movie cache.
Use max_inflight_encoders (0.21) on the worker to overlap encoding with rendering.
sys.settrace adds a large slowdown. Trace only the small lesson example and never the differential or complexity tests.
Recursion: record call and return events so RecursionTree and the call stack can be drawn. Cap the depth.
Empirical complexity check (verify/complexity.py): time the optimal solution at n = 1e3, 1e4 and 1e5 and fit the slope on a log-log plot. A large mismatch with the claimed Big-O is a warning shown in the job log, not a failure, because it is noisy.
Testing and evals
Unit: schema round-trips, trace diff → operations, harness type conversion, lint rules.
Golden frames: each primitive demo renders -ql -s, and the PNG is compared to tests/golden/ within a pixel tolerance. Run pytest --update-golden only when a visual change is intended, and say so in the commit message.
Pipeline: the fixture lessons render end to end with no LLM and no network.
Evals: bigoh eval runs evals/problems.txt through the live pipeline and reports, per problem: plan valid, tests pass, differential pass, render success, render seconds, tokens and cost. Run it before and after any prompt change and paste both summaries into the PR.
Hosting
Piece	Choice	Why
Frontend	Vercel (Next.js)	Zero-config, previews per PR
API	Fly.io or Railway container	Small, always-on, close to the DB
Render workers	Modal or Fly Machines	Bursty CPU, scale to zero, sandbox isolation
Queue	Redis (Upstash)	arq backend
DB	Postgres (Neon or Supabase)	
Video storage	Cloudflare R2 + CDN	S3-compatible, no egress fees

docker compose up must also work as a single-VPS deployment.

Cost controls: cache by key (popular problems render once); rate-limit job creation per IP and user; cap queue depth; precompute about 150 popular problems; log token cost per job.

Milestones
[x] M0: Contracts. Lesson models and three hand-written fixture lessons: #1 Two Sum (hash map), #121 Best Time to Buy and Sell Stock (one pass), #70 Climbing Stairs (DP).
[ ] M1: Look and feel. theme.py, ArrayView, PointerView, HashMapView, ScalarView, GridView, CodePanel, ComplexityCard, OpCounter; the composer renders the fixtures. Get the visual quality right here, before any LLM work.
[ ] M2: Trace-driven. Recorder, diff engine and sandbox; the fixtures are animated from real traces.
[ ] M3: Planner. LeetCode fetcher, planner prompt, verifier and repair loop. bigoh make <n> works end to end; bigoh eval exists.
[ ] M4: Web app. FastAPI, arq worker, storage, Next.js UI (input, progress, player with chapters, side panel with code and complexity, gallery); docker compose up.
[ ] M5: Breadth. Narration and captions; StackView, QueueView, HeapView, LinkedListView, TreeView, GraphView, RecursionTree; escape-hatch scenes; design problems.
[ ] M6: Ship. Deploy, precompute popular problems, auth, rate limits, cost dashboard.
Working agreements for Claude Code
After touching visuals/ or compose/, render a fixture at -ql and look at the frames. Don't rely on tests alone.
Add a primitive in this order: demo scene, then golden test, then registration in the planner's primitive list.
Keep stage functions pure (artifact in, artifact out). Orchestration and side effects belong in jobs/.
Prefer small PRs that each finish one milestone checkbox.