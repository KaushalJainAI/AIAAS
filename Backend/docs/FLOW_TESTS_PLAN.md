# Filmed flow tests

Status: **built 2026-12-10** (Phases 1–4, branch `feature/flow-tests`;
H-201). All 10 flows pass at both viewports locally (22 tests, filmed) and
the `flows` CI job runs them on every pull request touching the frontend
or the e2e backend. Phase 5 (mobile app flows) remains out of scope.

First runner run (48727778631): 18 passed, 3 failed. Flow 7's arrange was
invalidated by the A15 autonomy clamp landing on develop after the flows
branch was cut (a `full` worker under an `ask` chat is clamped to `ask`,
so its send pauses instead of queueing the hold) — the spec now arranges a
Never-ask chat. Flow 3 (phone) exposed a slow first approval-resume in a
fresh server process on the runner: the arrange helper now absorbs that
cold path with a throwaway warmup cycle, and the spec polls run completion
before the file text. Details in H-204-flows-runner.

Second runner run (48734209033, after the H-204 fix): 20 passed, flow 7
still failed at both viewports — but differently: the chat replied "I could
not find an agent called Messenger" and no send was ever held. Root cause
was in the harness, not the arrangement: `e2e/script.py::_agent_id` read
the agent id with `agent.get("agent_id", agent["id"])`, whose default is
evaluated eagerly and raises `KeyError` on the real `search_agents`
summary (key `agent_id`, no `id`); the swallowed exception fell through to
a regex that required `"name"` immediately after the id, which the A1
`updated_at` field between them breaks. The unit fixture had neither
`updated_at` nor a missing-id shape, so it passed by adjacency. Fixed in
the parser (lazy lookup, adjacency-free fallback) and the fixture now
mirrors `_agent_summary`. Details in H-205-flows07.

Phase 1 as built (the original partial commit was finished and run by the
takeover; running it found three defects — seed cross-loop checkpointer
lock, script blind to the continuation nudge and to `agent_id`, seeded
credit wallet too small — all fixed in e2e-only code, see `e2e/README.md`
"Gotchas"):
- `workflow_backend/settings/e2e.py`: test settings plus a file DB under
  `Backend/.e2e/` (gitignored), the `e2e` app, `E2E_SCRIPTED_MODEL = True` (a
  constant, never read from the environment), sqlite checkpoints, fake keys
  hard-set, `RUNS_PER_USER_LIMIT=1`, OCR on (scripted).
- `Backend/e2e/`: `safety.py` (refuses non-e2e settings and non-local DBs),
  `network.py` (blocks every non-loopback connection; answers `/embeddings`
  with deterministic vectors), `script.py` (one `always(respond)` responder:
  side calls by system prompt, workers by `[e2e:<role>]` in the agent brief,
  chat by phrase), `model.py` (installs guard + scripted model, slow replies),
  `seed.py` + `manage.py seed_e2e`, `manage.py e2e_serve [--fresh]`.
- Tests: `workflow_backend/tests/test_e2e_settings.py` (the switch cannot
  come from the environment, in subprocesses), `e2e/tests/test_script.py`,
  `e2e/tests/test_network.py`, `e2e/README.md`, and `E2E_API_TARGET` in the
  vite proxy.

Phases 2–4 as built:
- `better-n8n-frontend/tests/e2e/flows/`: the 10 flow specs, named for what
  a person does, plus `fixtures/scanned-invoice.pdf` (a real image-only
  PDF) and `helpers/` (seeded sign-in API, `BUGS.md` reporter).
- `playwright.config.ts`: `phone` (390×844) and `desktop` (1280×800)
  projects for flows only, `video: 'on'` there, `slowMo` 250 under
  `E2E_FILM=1`, zero retries for flows, one worker while `E2E_FLOWS=1`
  (one seeded account, one run slot). The old `chromium` project ignores
  `flows/`.
- `.github/workflows/frontend.yml`: a `flows` job that installs both
  stacks, starts `e2e_serve --fresh`, waits on the login endpoint, runs
  both projects, and uploads `test-results/` + `BUGS.md` (14 days).
  Videos are never committed.

## Why

The biggest weakness in the 2026-12-09 review: many features are **built but
never seen working**. Unit tests pass, then nobody opens a browser. This plan
makes "done" mean "here is a video of the flow working, from CI". The idea comes
from `learning/17_learnings_from_examsetu.md` §1.

## What exists

- `better-n8n-frontend/playwright.config.ts`: `video: 'retain-on-failure'`,
  a `webServer` block, and `E2E_NO_SERVER` to point at a running server.
- `tests/e2e/`: 10 specs (auth, landing, connections, connector cards, key
  balance, code page, and `live/` specs that call a real model).
- `tests/demo/agents-walkthrough.spec.ts` with its own config: the demo video.
- The frontend CI (`.github/workflows/frontend.yml`) runs tsc, lint, vitest,
  the integration tests and the build. **It does not run Playwright.**

## Goal

One spec per user flow, at a phone size and a desktop size, every run filmed,
run in CI on every pull request, videos kept as CI artifacts. Known bugs are
written as `test.fail()` so they are recorded without breaking the build.

## Phases

### Phase 1: a mock backend for flows

Flows must not call a paid model or need a seeded database in CI.
- Choose one of: (a) MSW handlers in the browser, (b) a Django test server
  with the model scripted at the wire (`llm/testing.py`) and a seed command.
  **Recommendation: (b)**, because it tests the real backend and the real SSE
  stream; (a) only tests the frontend against our guess of the backend.
- Add `manage.py seed_e2e` (or extend `scripts/seed_demo.py`): one user per
  role, two agents, one pending approval, one finished run, one file. Dates
  relative to today.
- Add a scripted-model mode the e2e server starts with (a setting read only
  under `settings/test.py`, never in deployment), so a chat turn returns a
  fixed reply and a fixed tool call.

### Phase 2: the flow specs

One file per flow in `tests/e2e/flows/`, each named for what a person does:
1. Sign in and land on chat.
2. Send a chat message and see the streamed answer.
3. Approve a tool call; edit a tool call before approving it (B3, H-194).
4. See the live turn cost and the cost breakdown (B12, H-194).
5. Run an agent and watch it in Activity, including "Waiting for a slot".
6. Undo a reply's change (H-171..H-173).
7. Stop a turn while a send is held; the send is cancelled (H-192).
8. Upload a scanned PDF and see it read (H-193; the vision call is scripted).
9. Open a file in the side pane; open a deck in Slides.
10. Create an agent from a template and save it.

### Phase 3: two viewports and filming

- Two Playwright projects: phone (390×844) and desktop (1280×800).
- `video: 'on'` for the `flows` project only (the other specs keep
  `retain-on-failure`).
- `slowMo` of about 250 ms when `E2E_FILM=1`, so a person can follow the video.
- A small reporter that writes `BUGS.md` for the run: each `test.fail()` and
  each failure, with steps, expected, actual and the video file name.

### Phase 4: CI

- A `flows` job in `frontend.yml`: start the backend with the seed and the
  scripted model, run the flows, upload `test-results/` and `BUGS.md` as
  artifacts (kept 14 days). Never commit videos.
- It must pass on every pull request. A flaky test is fixed or marked, never
  retried silently.

### Phase 5: the phone app

Later, the same flow names on the React Native app (Maestro or Detox). Out of
scope until the app has run on a device once (`MOBILE_APP_PLAN.md`).

## Rules

- No paid model calls in CI. The `live/` specs stay manual and need the owner's
  go-ahead.
- One flow per file; a flow's name is what a person does, not a component name.
- A known bug is `test.fail()` with a link to its OPEN_WORK line.

## Done when

All 10 flows pass in CI at both sizes, the videos are attached to the run, and
OPEN_WORK's "Built, not yet checked" lines that these flows cover are removed.
