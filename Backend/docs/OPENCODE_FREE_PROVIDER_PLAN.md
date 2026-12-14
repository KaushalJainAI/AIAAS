# OpenCode free-models provider plan

**Status:** built on branch `feat/opencode-free-provider` 2026-12-13/14,
**undeployed**, not checked by hand in a browser or on a phone. Nothing here
spends money (the free bucket), so no phase needs a paid-run go-ahead.
To merge: review the one choices-only migration
(`agents/migrations/0031_alter_subagent_llm_provider.py` — `llm_provider`
gains the `opencode` choice; the column stays `varchar(30)`, no other field,
table or index changes), then deploy as usual; the sidecar itself is opt-in
per §6 and is *not* started by the normal deploy.

**Progress:**

| Phase | State | Notes |
|---|---|---|
| 0 Spike against a real local `opencode serve` | **done** 2026-12-13/14 | Shapes pinned below. The free bucket was exhausted both days, so the success stream is from the published schemas (`source: from-docs` recording) and the failure stream is real captured bytes |
| 1 Provider + handler + gating | **built** 2026-12-13 | `llm/opencode_free.py`, `llm/handlers/opencode_server.py`, registry/providers/resolution/views wiring, settings. 9 new tests pass |
| 2 Catalogue seed | **built** 2026-12-13 | Six image-capable free models in `populate_models.py`; text-only free models deliberately not seeded (catalogue image rule) |
| 3 Sidecar packaging | **built** 2026-12-13 | `opencode_service/Dockerfile` (pinned v2.5.1 binary, checksum-verified; build verified locally, image ≈558 MB, idle ≈190 MB), compose profile `opencode-free` in both compose files |
| 4 Docs | **done** with the build | This file, API.md, SAFETY_AND_GUARDRAILS.md, OPEN_WORK.md, CLAUDE.md, H-221 |

---

## 1. What we want

The OpenCode free-tier chat models (Muse Ember 1.1 Free, DeepSeek V4.1 Flash
Free, …) available in AIAAS's model picker, wrapped into the platform's normal
provider funnel — **without** pooling accounts, rotating egress, or imitating
the OpenCode client's requests.

The constraint that shapes everything: Console's docs state *"Free-tier chat
models require OpenCode; use paid models or Go from other clients."* So the
inference endpoint is not called directly. Instead this install runs a real,
pinned `opencode serve` sidecar — the official client — and the backend drives
it over its session API, formatting the streamed response into the chunks
`llm/access.py` already folds (the same translator-at-the-edges pattern as
the ChatGPT-plan handler, H-144).

## 2. Spike results (2026-12-13/14, local server v2.5.1, $0)

Verified live, against a self-started `opencode serve --port 4097`:

- **Auth:** the server generates a password, prints it to its log
  ("server password …"), and answers 401 without it. Basic auth user
  `opencode` + that password works. With `OPENCODE_SERVER_PASSWORD` set it
  uses ours (verified in the sidecar container smoke test).
- **Session create/promp**t: `POST /api/session {title, model:{id, providerID},
  location:{directory}, permissions:[{action, resource, effect}]}` → 200 with
  `data.id`; `POST /api/session/{id}/prompt {text, files?}` → 200 immediately
  (execution is async, delivery `steer`).
- **Event stream:** `GET /api/event` returns `text/event-stream`; each event
  is a `data:` line holding one JSON object `{id, created, type, data,
  durable?, location?}`. The `types` filter takes **repeated** query params
  (`?types=a&types=b`); a comma-joined string subscribes to nothing (400).
  Types pinned live: `session.execution.started`, `session.step.started`,
  `session.step.failed`, `session.execution.failed`. Delta/step-ended shapes
  are from the published OpenAPI schemas (`session.text.delta` data =
  `{sessionID, assistantMessageID, ordinal, delta}`, likewise reasoning;
  `session.step.ended` data = `{…, finish, cost, tokens:{input, output,
  reasoning, cache:{read, write}}}`).
- **Free limit, live:** with the egress bucket exhausted, the assistant
  message and `session.step.failed`/`execution.failed` carry
  `error {type: "provider.free-limit", status: 429, retryAfterMs: …,
  response.body: FreeUsageLimitError…}`, retry ≈ until 00:00 UTC. This is the
  failure the handler's classifier maps to `LLMQuotaExhausted`.
- **Models list:** `GET /api/model?location[directory]=…` returns 445 models
  once the catalogue has loaded (0 immediately after boot — it refreshes
  async; the seed does not depend on it). Free chat models are those with
  `providerID "opencode"` and cost 0 input/output.
- **Delete/interrupt:** `DELETE /api/session/{id}` → 204; interrupt → 200.
- **Footprint:** ~190 MB RSS idle for the server process; sidecar image
  558 MB (the pinned linux-x64 tarball is 134 MB).

## 3. What was built

- **`llm/opencode_free.py`** — the door module: enablement, server URL /
  password / workspace settings, health check, per-user daily cap (cache,
  no table), and the free-limit error classification/explanation hooks.
- **`llm/handlers/opencode_server.py`** — `OpencodeFreeNode`: health is the
  funnel's preflight job; the handler creates a session (deny-all tool
  ruleset), subscribes to events *before* prompting, posts the flattened
  transcript (system + history + prompt, attachments as `data:` file URIs
  via the shared encoder), translates deltas to `content`/`thinking` chunks,
  sums `session.step.ended` usage under the *exclusive* convention, answers
  any stray `permission.asked` with *reject*, and deletes the session.
  `execute()` collects the stream (no non-streaming mode exists upstream).
- **Funnel wiring:** slug `opencode` in `llm/providers.py` (before `chatgpt`),
  handler registered, `KEYLESS_PROVIDERS` += `opencode`, `_build_request` +
  `preflight` refuse when disabled (preflight also health-checks and checks
  the daily cap — fail before looking busy), `classify_provider_error` /
  `explain_provider_failure` hooks, `payer()` returns `free`.
- **Picker:** the provider block is omitted entirely when disabled (the
  ChatGPT-plan rule). Keyless ⇒ `has_credentials` true via the same lookup
  the executor uses.
- **Settings:** `OPENCODE_FREE_ENABLED` (local on, deployment off),
  `OPENCODE_SERVER_URL` (default `http://opencode:4096`),
  `OPENCODE_SERVER_PASSWORD`, `OPENCODE_FREE_WORKSPACE` (`/workspace`),
  `OPENCODE_FREE_DAILY_PER_USER` (50), `OPENCODE_FREE_TIMEOUT_S` (600).
- **Catalogue:** six image-capable free models seeded, $0 prices,
  `supports_tool_calling=False` (honest for v1), privacy notes in
  descriptions. Text-only free models are *not* seeded — the catalogue rule
  (every chat row reads images or is named plumbing) rejected them, and the
  rule is right.
- **Sidecar:** `opencode_service/Dockerfile` (pinned binary + SHA256SUMS
  verification, build verified), compose profile `opencode-free` in both
  compose files, internal-ish network with unpublished port, basic auth from
  env, healthcheck on `/api/info`.

## 4. Deliberate limits (v1)

- **Completion-only.** Config tools are ignored (a chat turn always offers
  tools, so refusing would make the provider unusable in the picker; it
  answers in text and dispatches nothing). Agent runs on these models will
  not call tools — the picker descriptions say free models have daily limits;
  tool-using work should pick another provider.
- **One server = one bucket.** No pooling, no rotation, no fingerprinting.
  Exhaustion surfaces as a quota refusal with the reset time.
- **Per-user daily cap** (`OPENCODE_FREE_DAILY_PER_USER`) keeps one account
  from draining the shared bucket; counted at request start.
- **Usage convention assumption:** `step.ended` tokens are treated as
  *exclusive* (input excludes cache). Free models price at $0 either way;
  verify against a successful live capture after a bucket reset and flip the
  convention in `_usage_of` if the sums disagree with `session.usage.updated`.
- **Success-path recording is `from-docs`** for the same reason: both spike
  days the bucket was already exhausted. Re-record after a reset with
  `RECORD_PROVIDER_FIXTURES=overwrite` (free, $0 — owner go-ahead not needed).

## 5. Tests

`llm/tests/test_opencode_free.py` (9 tests, through the real funnel on
recorded replay): streamed text+reasoning+usage, `complete()` collection,
tools-ignored, free-limit → `LLMQuotaExhausted` (both paths), disabled gate,
daily cap, picker listed/omitted. Neighbouring suites (registry, models
endpoint, seed catalogue) pass. One pre-existing environment failure is
unrelated: `OllamaTests::test_ollama_second_pass…` fails on this machine's
langgraph install (`langgraph.checkpoint.serde.event_hooks` missing) — it
fails without this change too.

## 6. Turning it on (per install)

```bash
# server .env (never committed), then start the sidecar:
OPENCODE_FREE_ENABLED=True
OPENCODE_SERVER_URL=http://opencode:4096
OPENCODE_SERVER_PASSWORD=<the same secret on both services>
docker compose --profile opencode-free up -d opencode   # production image:
#   kaushaljainai/aiaas-opencode (build/push per DEPLOYMENT.md §2)
```

Local dev: `opencode serve --port 4096` on the dev machine +
`OPENCODE_SERVER_URL=http://127.0.0.1:4096`, or the compose profile.
`settings/local.py` defaults the provider on; deployment defaults it off.

## 7. Later, if wanted

- Persistent session per conversation (needs a mapping — schema approval).
- Reading the server's *live* free-model list to hide retired rows (the seed
  prune handles it at reseeds; a dynamic filter like the ChatGPT plan's is
  the upgrade).
- Tool-capable harness mode (OpenCode's own loop in a sandbox workspace) —
  that is the coding-agents plan's territory, not this provider's.
