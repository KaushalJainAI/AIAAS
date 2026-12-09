# Orchestrator latency — record

## Status

**Mostly shipped** (verified against the running container 2026-09-18).
`AGENT_CHECKPOINTER=postgres` is now production compose state, so the last
half of Phase 1 (the checkpointer on SQLite) is done. The instrument
`[Latency]` plus §3d's measurements disagree with this plan's original
profiling: tool discovery is 6–35 ms, and the dominant cost is provider
TTFT. Real production measurements exist; see below. The `cached=0` chase,
Phase 7 and Phase 8 Problem B were built 2026-12-09 (undeployed; their live
effect still needs a paid run to confirm).

## What it delivered

- **Database migration.** Production runs **PostgreSQL**; `AgentTurn`,
  `AgentStep`, `ExecutionLog` and the LangGraph checkpointer all write to
  it. The old `input_data__thread_id=` JSON-path queries on the resume and
  approval paths were the most expensive interactive queries; `thread_id` is
  now an indexed column (`logs/0018` backfills paused rows first).
- **Tool catalogue floor.** `MCPToolCatalogue` (durable) behind the Redis
  cache: chain is **Redis → database → live handshake**; an empty listing is
  never stored. The connector pool is an LRU with a size cap
  (`MCP_MAX_POOLED_SESSIONS`, default 6) alongside the TTL.
- **Parallel dispatch.** Built-ins declare `parallel=True`; MCP calls
  overlap on `mcp_reads_only` (the same guess approval gating trusts);
  sensitive calls always stay serial. Companion web-search images prefetch
  in the same pass as the search: max(search, images), not the sum.
- **Effort tuning.** Middle loop iterations run one ladder rung below the
  chosen level; first and last stay at the user's choice. Ancillary calls
  (curation fold, follow-ups) pass `effort="none"`.
- **Admission limits env-configurable** (`RUNS_PER_USER_LIMIT`,
  `RUNS_TOTAL_LIMIT`, `ADMISSION_WAIT_SECONDS`).
- **Admission-wait telemetry** (2026-12-09): besides the `workflow_queued`
  frame, a run waiting for a slot is marked in the cache (`logs/queued.py`)
  until it is admitted or gives up, so the run list, run detail and Activity
  live feed say `queued` even to a page that loaded after the frame went out.
  The web shows it as "Waiting for a slot".
- **Per-turn memoisation** of MCP descriptors; warm Redis cache with
  background refresh; `[Latency] pre-model` instrumentation.

## Production measurements (2026-09-18, six model calls in 24 h)

- `tools_ms` is 6–35 ms (n=59 descriptors) — never a problem.
- The pre-model segment is ~38 ms total (`preflight=5ms … vision_witness=9ms`)
  — not a problem.
- **`prompt=12003` for a one-line question, all connectors notwithstanding;
  the pre-model hang is provider-side TTFT** (2.0s, 2.6s, 3.2s, 3.7s, 4.2s,
  then 28.7s for `deepseek-v4.1-flash` via OpenRouter). No code phase fixes
  this — it is a provider/routing decision.
- **`cached=0(0%)` on every call** — chased 2026-12-09, see "Built" below:
  our prefix turned out stable; OpenRouter's sticky routing (no session id)
  is the likeliest cause. `cache_control` for `anthropic/` models came with
  H-157.
- Production runs **no stdio MCP servers** (`MCP_ALLOW_STDIO=False`); the
  cold-`npx` phases matter for local dev only.

## Decisions worth remembering

- **Check the runtime, not the repo.** A compose file in the tree is not
  evidence about a deployed box; read the container's own env.
- **The instrument is the product.** Extending `[Latency]` backwards over
  the pre-model segment is what cleared it of suspicion.
- **Tool discovery was cached all along** — measure before optimising.

## Built 2026-12-09 (branch `feature/orchestrator-latency`, undeployed)

- **The `cached=0` chase.** Real pipeline turns with the model scripted at the
  wire showed our own prefix was already stable (system prompt and tool list
  byte-identical on every call; H-079, H-158, H-168 had fixed the movers).
  Two things were still ours to fix:
  1. **OpenRouter sticky routing.** OpenRouter serves one model from several
     upstreams, each with its own cache, and without a session id it pins a
     conversation to one upstream only *after* a cache hit. A conversation
     whose calls landed on different upstreams never got one. Every request
     now carries `session_id` (OpenAI: `prompt_cache_key`), an opaque hash of
     the conversation id (`llm.access.cache_key_for`). The likeliest cause of
     the zero; **not yet confirmed on a live call** (a paid run).
  2. **The question moved on pass two.** The first pass sent its trailing
     notes (pace, plan) before the question; pass two moved them after the
     transcript, so the question and everything after it were read uncached
     again. The first pass's notes now stay frozen in place
     (`agent.OPENING_NOTES_KEY`): each pass begins with the whole previous
     request less its own trailing notes.
  Also: DeepSeek's native `prompt_cache_hit_tokens` is read, and every
  `[Latency]` line ends `head=<digest> kept=<k>/<n>`, so a production log now
  says whether a miss was our prefix moving (`head=...(moved)` or a low
  `kept`) or the provider (high `kept`, `cached=0`). Tests:
  `chat/tests/test_prompt_prefix.py`.
- **Phase 8 Problem B, speculative dispatch** (`chat/turn/speculation.py`,
  `SPECULATIVE_TOOL_DISPATCH`, on). A read starts as soon as its arguments
  finish streaming, if it is offered this pass, a declared `read` +
  `parallel` built-in, not sensitive, not gated by the run's own policy, not a
  question, not spending (`decide`, `deep_research`) and not the browser.
  `tools_node` uses the results only if every call of the batch was started
  early and matches exactly; otherwise everything is cancelled and the batch
  runs as before, approvals first. Never detached; evals and the last pass
  never speculate. `[Latency] speculative it=N used=k/n head_start=Xms`
  measures the gain. Tests: `chat/tests/test_speculative_dispatch.py`.
- **Phase 7, on-demand connector tools and warming**
  (`chat/tools/connections.py`, `CHAT_DEFERRED_CONNECTOR_TOOLS`, **off**).
  Chat sees connections by name in the context update and calls
  `load_tools`; unloaded tools are neither offered nor accepted; what a
  conversation loaded is kept per session (Redis, 24 h) so the tool list
  settles. While nothing MCP is loaded, the MCP listing is started beside the
  first model call (`background.spawn`) instead of in front of it. Off
  because it trades a smaller first request for an extra round trip on
  connector turns and one tool-list change per loaded connection, and once
  caching works the stable full list may be cheaper. Tests:
  `chat/tests/test_deferred_connectors.py`.

## Open

- **Confirm the cache fix live** (paid; needs the owner's go-ahead): a
  two-turn chat on `deepseek/deepseek-v4.1-flash` through OpenRouter, then
  read `cached=` and `kept=` on `it>=1`. If `kept` is high and `cached` is
  still 0, the next lever is `provider.order` (pins an upstream that caches,
  at the cost of OpenRouter's failover).
- **Decide Phase 7's switch** from a measured run: `prompt=` on a fresh
  session with it on and off, and a connector eval for the extra round trip.
- **Measure Phase 8B** from `[Latency] speculative` lines in production; the
  plan expected a few hundred milliseconds per tool step.
- **Effort step-down changes the request between passes** (`iteration_effort`).
  Harmless for DeepSeek's template; on models that put the effort in the
  system header (gpt-oss) it would cost the cached prefix every middle pass.
  Not changed: no measurement says which matters more.
- **Tool catalogue per-user vs shared question** — rows keyed
  `(server, user)` with a null-user row reserved; whether listings differ
  per user is unverified (a short experiment to run).
- **Phase-2 residue:** none known.
