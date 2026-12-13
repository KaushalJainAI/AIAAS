# Buzz learnings plan: what AIAAS should borrow from Block's Buzz — and what not to

**Status:** proposed 2026-12-13. Nothing here is built, and no phase may start
without the decisions in §10. Buzz itself is fast-moving (preview builds every
few days), so re-check its docs before any phase starts; when this plan and
the code disagree, the code wins.

**Why this plan exists.** Buzz (Block, Apache-2.0, <https://buzz.xyz>) is a
self-hostable, Slack-like workspace where humans and AI agents are equal
members, built as a Nostr relay: every message, reaction, workflow step and
git event is a cryptographically signed event in one Postgres-backed log.
AIAAS made the same bet — humans and agents in one workspace, every action
recorded — from the opposite direction (Django relations + a rich run log).
That makes Buzz a useful mirror: some of its mechanisms are genuinely better
than ours, some are weaker, and telling them apart is the point of this plan.

Sources read 2026-12-13: `block/buzz` README + `ARCHITECTURE.md`,
`block/buzz-app` README. File paths below are from `Backend/` unless noted.

**Progress** (update this table as phases move):

| Phase | State | Notes |
|---|---|---|
| B0 Design rules (docs only) | Proposed | §4. No code, no schema. Can be adopted independently of B1–B4 |
| B1 Hash-chained audit for runs | **Blocked on §10 schema approval** | §5. Exact fields proposed there are *not* approved; approval must name them |
| B2 Agent presence + "agents in this room" | Proposed | §6. Derived read-model first; a real membership table is a separate decision |
| B3 Unified incident-memory search | Proposed | §7. Builds on `solutions/`; one door per source, hits re-authorized |
| B4 Mission room (branch-as-room, read-model form) | Proposed, later | §8. Depends on `COMPUTE_ISOLATION_PLAN.md` / `CODING_AGENTS_PLAN.md` workspace engine existing |
| — Explicitly not copied | Decided (proposed) | §9 |

---

## 1. What Buzz does that prompted this plan

Four mechanisms, from its `ARCHITECTURE.md`:

1. **One signed event log.** An event is `{id, pubkey, kind, tags, content,
   sig}`; `kind` is the only dispatch switch (standard Nostr kinds plus Buzz
   custom kinds in 40000+). The relay verifies the Schnorr signature, checks
   channel membership, stores the event in Postgres, publishes to Redis, fans
   out to subscribers, appends to a **hash-chained audit log**, and fires
   workflows — in that order, every time.
2. **Agents are members, not bots.** An agent has its own keypair, its own
   channel memberships and its own audit trail ("scoped by identity, not by
   permission flags"). Agents run *locally* in the desktop app (Claude /
   Codex / Goose / Pi harnesses in `~/.buzz`); the relay never calls an LLM.
   An agent owner's app sends **one presence heartbeat for all its agents**
   (kind 20003) instead of a socket per agent.
3. **Ephemeral kinds are never stored.** Kinds 20000–29999 (typing,
   presence) are verified and fanned out but bypass DB, audit and search by
   construction.
4. **One search over everything.** Because messages, patches, CI results and
   approvals are one table, Postgres full-text search (a generated `tsvector`
   column maintained on insert) covers all of them; the relay re-authorizes
   every hit (channel membership) before returning it. Its demo story:
   *"have we seen this error before?"* answered from six months of history,
   with the threads as receipts.

## 2. What exists today (checked 2026-12-13)

**Run recording is already strong.** `logs.models.ExecutionLog` (one run:
status, timing, cost, caller — `logs/models.py:120`) → `AgentTurn` (one model
call, full reasoning) → `AgentStep` (one tool call), plus `SubAgentRevision`
(the exact config a run executed under) and `ChangeSet`/`Change` (what a run
or chat message changed, for undo). Deferred-observation rules are pinned in
`Backend/docs/AGENT_OBSERVABILITY.md`.

**But nothing is tamper-evident.** There is no hash chain (`prev_hash` /
`hash_chain` appears nowhere under `Backend/`). Worse for a naive copy of
Buzz's audit: `logs/retention.py` *redacts* run detail after
`RUN_DETAIL_RETENTION_DAYS` (default 180) — reasoning cleared, tool
args/results replaced with `{'redacted': 'retention'}` — because DPDP/GDPR
require keeping personal data (mail bodies, file contents passing through
tool payloads) no longer than needed, while the run row, status, cost, tool
names and approvals stay. Any audit design must survive that redaction (§5).

**Agent reach is already more granular than Buzz's.** Ours: grants
(`agents/grants.py::GRANT_TOOLS`) × scopes × autonomy ladder
(`AUTONOMY_LADDER`), checked at both the offer door and the dispatch door.
Buzz: channel membership + roles. Ours is harder to reason about and stronger
in effect; Buzz's win is *visibility* — you can see which agents are in a
room. We have no presence surface at all (`streaming/` has no presence or
typing concept; live state is run-status over Channels/SSE).

**Search is fragmented but principled.** `solutions/` already implements the
"have we seen this error before?" idea for solved problems: error-signature +
keyword + vector indexes, a search that *abstains* without evidence, and one
read door `solutions/access.py::visible(user_id, org_id)` that checks org
membership live on every call (a choke-point test fails on any other
`Solution.objects` read). Chat, run logs and change sets have no equivalent
cross-search.

**Delegated work already reports back, invisibly.** Rules H-185/H-187:
a delegated run's result is posted into the chat as a session record
(`ChatMessage.RECORD_KEY`, `chat/models.py:233`) and reaches the model only
through the enveloped `get_agent_run` — never inlined. There is no persistent
"room" per mission: `missions.Mission` links runs, but the mission's story is
scattered across chat, logs and Activity.

## 3. Side by side

| | Buzz | AIAAS | Verdict |
|---|---|---|---|
| Record of actions | Signed events, hash-chained audit | Rich relational run log, mutable rows, no chain | **Borrow the chain** (B1), keep the relations |
| Agent identity | Keypair per agent, membership-scoped, visible presence | `SubAgent` config + revision per user account; delegation invisible in chat | **Borrow visibility** (B2), keep grants/scopes |
| Search | One FTS index over one table, hits re-authorized | Per-domain search; solutions' door is exemplary | **Borrow the unification** (B3), keep per-source doors |
| Project memory | Branch/room holds patch+CI+review+decision | Mission links runs; story scattered | **Borrow later** (B4) |
| Kind registry vs tool registry | `kind` ints in `buzz-core`; new feature = new kind. (Its docs even disagree: "127 kinds" in README vs "80 entries" in ARCHITECTURE — registry drift is real.) | `@tool(schema)` registration *is* the schema (`chat/tools/`), plus Django models + generated OpenAPI contract | **Keep ours.** Typed models cost a migration per feature but business data (invoices, files, approvals) wants types a JSON `content` string can't give. The shared lesson: both registries make the catalogue *derived* from code (`GET /api/orchestrator/capabilities/` already does this for us) |
| Approvals | Workflow approval gates built halfway (a run hitting one currently fails) | HITL pause/resume/reject, settled before dispatch, held sends with cancel | **Keep ours; do not copy** |
| Agent execution | Local shell + file edits on the user's machine, scoped by membership | Server-side, sandboxed per-user slot, grant+scope at both doors, `<untrusted_data>` envelope | **Keep ours; do not copy** (§9) |
| Account recovery | Lose your backed-up private key, lose your identity | JWT + `tokens_valid_after` revocation, email recovery | **Keep ours; do not copy** |
| Evals, undo | Multi-agent E2E tests; no graders, no undo journal | Graders + supervision + pass^k benchmarks; `ChangeSet` undo that skips newer work | **Keep ours** — ahead, no lesson |

## 4. B0 — Design rules to adopt (docs only, no schema)

Adoptable independently of B1–B4, as a short addition to
`ENGINEERING_STANDARDS.md` (repo root) when the owner approves this plan:

1. **Label every new streamed/persisted signal at design time: stored,
   ephemeral, or audited — and which.** Typing/presence-style signals are
   ephemeral by default: not stored, not searched, not in run detail (so
   retention never has to redact them). Anything carrying user content is
   stored-and-redactable. This is Buzz's kind-range discipline applied to our
   SSE/Channels frames and `logs/` writers.
2. **Tenant/context comes from the connection, never from client input.**
   Buzz resolves the community from the host before auth and fails closed on
   unknown hosts. We already do this per-door (folder resolution, org choice
   per chat, `solutions/access.py`); state it as the rule for any *new*
   transport so the next one doesn't re-derive it from a client tag.
3. **Publish stability tiers for extension surfaces.** Buzz documents its
   plugin API as steady (manifest, commands, file reads) vs likely-to-break
   (relay reads, UI injection). Our skills/tools overlays need the same
   public split: what a third-party skill may rely on, in writing, before
   anyone builds on it.
4. **External parity for agent surface.** Buzz ships a JSON-in/out CLI so
   scripts/agents can do everything the GUI does. Our tool registry already
   aims at this; keep "if a page can do it, a tool/CLI can too" as a review
   checklist item for new features.

## 5. B1 — Hash-chained audit for runs and approvals

**Goal:** make the run record tamper-evident — provable after the fact that
rows were not edited, reordered or deleted — without breaking retention
redaction or the DPDP/GDPR purpose limitation in `logs/retention.py`.

### Design (to be settled in Phase 0, then approved exactly per §10)

- **Chain per tenant context, not global.** Buzz chains per community. Ours:
  one chain per `(user_id, org_id-or-personal)` — the same scoping
  `solutions/access.py::visible` uses — so verification is owner-scoped and a
  global chain's length/timing leaks nothing across users. Head appends take
  a per-chain advisory lock inside the transaction (Buzz's
  `pg_advisory_xact_lock` pattern), so two concurrent runs of one user cannot
  fork the chain.
- **Hash the hash, not the payload.** Each entry stores `payload_hash` =
  SHA-256 of a canonical serialization of the entry's payload *at write
  time*, and the entry hash covers `prev_hash`, sequence, timestamp, actor,
  action, object reference and `payload_hash` — **never the payload itself**.
  Retention can then redact `AgentTurn`/`AgentStep` payloads at 180 days
  while chain verification still passes: the hash commits to what the
  payload *was*, the bytes are gone. This is the one place a naive Buzz copy
  would have broken our law-driven redaction.
- **Canonicalization is versioned.** JSON with sorted keys, fixed separators,
  UTC ISO-8601 timestamps, and an `audit_hash_version` on the chain head row,
  so a future format change starts a new version instead of silently
  invalidating old verification. Frozen test clock (`testclock.py`), never
  wall-clock sleeps, in tests.
- **What gets an entry (start narrow):** run started/finished/cancelled,
  approval granted/rejected/edited (with approver), send delivered (incl.
  held-send outcome), change set sealed/reverted. Tool steps are *covered*
  indirectly: the run-finished entry's payload hash commits to the ordered
  step list hashes. Per-step entries are a later decision — they multiply
  writes on a small box for little gain.
- **Backfill honesty.** Existing rows cannot be proven retroactively. The
  chain starts at deploy with a genesis entry naming the cutover; verification
  reports "verified from genesis (2026-…)" and never claims history before
  it. Fabricating backfilled hashes would fake the very property being added.
- **Verification is an operator command first** (`manage.py
  verify_audit_chain --user <id>`), printing the first breaking sequence and
  field. A user-facing "verify this run" surface, if ever, is a separate
  decision — proving tamper-evidence to the owner is the point, not UX.

### Phases

- **B1-0 Facts (no schema):** spike the canonicalization + redaction
  interplay on synthetic rows in a test; measure append cost; check SQLite
  dev parity (advisory locks are Postgres — dev must degrade to a
  transaction-scoped row lock, or the spike says dev-only divergence is
  unacceptable and we stop). Confirm counts: entries/day per active user.
- **B1-1 Schema (§10 approval of the exact fields):** chain head + entry
  models in `logs/`, migration, `logs/audit_chain.py` append helper called
  from existing run-lifecycle points only (no step-level writes).
- **B1-2 Verify + tests:** management command; tests pin: tamper one stored
  field → verification fails at that sequence; retention sweep redacts →
  verification still passes; two appends racing → single chain, no fork;
  foreign user cannot verify another's chain; genesis cutover reported
  honestly. Choke-point test in the `solutions/` style: no other module
  writes chain rows.
- **B1-3 Docs:** `AGENT_OBSERVABILITY.md` (chain, what it does not prove),
  `SAFETY_AND_GUARDRAILS.md` (audit row), `logs/README.md`, API.md only if a
  route is added (default: none).

**What a hash chain does not prove:** that the content was true, that the
model did what the log says before deploy, or anything about rows written by
a compromised process holding DB credentials. It proves non-tampering after
the fact — say so in the doc, plainly.

## 6. B2 — Agent presence and "which agents are in this room"

**Goal:** borrow Buzz's *visibility*, not its protocol. In Buzz you can see
an agent is a member of a channel and whether it's online; in AIAAS a chat
delegates to workers invisibly. Users should be able to answer "which agents
have been acting in this conversation, and are any running now?" without
opening run detail.

- **Derived first, stored never (v1).** Presence here is a read-model over
  data we already keep: `ExecutionLog` rows for the session's delegated runs
  (status `running`/`paused` = busy/waiting-for-you), last-run time per
  agent, session records already on the chat. No presence table, no
  heartbeat machinery — our agents are server-side, so Buzz's
  one-heartbeat-for-many-agents trick (solving *its* socket-per-agent cost)
  buys us nothing. Deriving also dodges Buzz's own roster lesson (§9).
- **Surfaces:** chat header/sidebar agent area (agents that have run in this
  session, with live status dot while a run is live over the existing
  Channels/SSE path); agent picker shows status; @mention/invite flow for a
  not-yet-in-this-chat agent asks first (Buzz's "Invite?" prompt) instead of
  silently delegating. **Phase 0 must re-check how @mention/delegation
  actually triggers today** (`chat/tools/tasks.py`, sandbox tools) before
  designing the prompt point.
- **Mobile parity is part of the phase**, not a follow-up: any route the web
  calls is a mobile change too (`mobile-native/` copies request bodies
  exactly). A derived read-model endpoint, if added, types against
  `generated.ts` and regenerates the contract in the same change.
- **Tests:** two-user isolation (presence never crosses accounts), live
  status flips on run start/finish via the scripted model at the wire,
  no-signal-when-idle (an agent with no live run shows its last state, not a
  fabricated "online").

## 7. B3 — Unified incident-memory search

**Goal:** widen `solutions/`'s proven idea — *error signature in, evidenced
fix out, abstain otherwise* — to a single retrieval door over four sources:
solutions, chat history, finished run logs (error/result/tool names), and
change sets. The user-facing shape is Buzz's demo sentence: "have we seen
this error before?" answered with cited threads, not vibes.

**Rules that do not bend:**

- **One door per source, reused — never bypassed.** Solutions through
  `solutions/access.py::visible`; files/folders through
  `inference/filesystem.py::resolve_folder`; runs only the caller's own
  (`ExecutionLog.user`); chat only own sessions. The fusion layer may rank
  and merge *candidate hits it is handed*; it may not query a source
  directly. A choke-point test per source, in the `solutions/` style.
- **Unknown and foreign ids stay indistinguishable 404s**, including in
  merged results — a hit from another org/user must be impossible, not
  filtered-and-counted.
- **Third-party text stays enveloped.** Snippets returned to a model ride
  inside `<untrusted_data>` (`provenance.wrap_untrusted`); only content that
  is purely ours may declare `trusted_output`. Session records
  (`RECORD_KEY`) are never deleted to make results cleaner.
- **Abstain like solutions does.** No evidence → say so. A fabricated
  "we saw this before" citation is worse than none, and evals should pin
  that (below).

**Phases:**

- **B3-0 Facts:** what indexing exists per source today (solutions indexes;
  inference extraction/embeddings for chats/files; nothing for logs);
  Postgres FTS availability in prod vs SQLite dev (a generated `tsvector`
  column has no SQLite equivalent — either the phase is Postgres-only with a
  documented dev fallback, or fusion is keyword/signature-based like
  solutions v1). Pick per-source candidacy before any fusion design.
- **B3-1 Retrieval door:** a `search_memory(user, org, query)` reader in
  `solutions/` (the natural home — it owns abstention and `visible`) or a
  small new module if the layering contracts (`.importlinter`) require it;
  per-source candidate adapters behind it; bounded result count with an
  explicit `truncated` marker (no unbounded lists rule).
- **B3-2 Tool + eval:** expose as a chat/agent tool; add eval cases (work
  tier, scripted model at the wire) proving: planted prior error is found
  *and cited by id*, foreign-org plant is *not* found, no-evidence query
  abstains. Guardrail bar is 100% — these test our code, not the model.

## 8. B4 — Mission room (later, read-model form)

Buzz's branch-as-room is attractive but presupposes git hosting on the relay,
which we don't have (workspace engine still stubbed —
`COMPUTE_ISOLATION_PLAN.md`). The borrowable core is narrower: **one durable
place per mission/run where patch, approvals, eval result and the merge
decision sit together and stay searchable.** Do that as a *read-model*
timeline over existing rows (Mission → linked `ExecutionLog`s, `ChangeSet`s,
approvals, eval supervision outcome) on the Activity/mission surface — no
new "room" entity, no chat-session-per-mission until the read-model proves
the shape is wanted. Sharing a worker's transcript into a room must respect
H-185: results reach the model only enveloped via `get_agent_run`, never
raw-inlined history. Revisit only after a workspace engine exists.

## 9. Explicitly not copied

| Buzz choice | Why not |
|---|---|
| Private key as account; user backs up `nsec1…` or loses identity | Recovery footgun; our JWT/revocation model is safer for hosted users |
| Agents run a shell + edit files on the user's laptop, scoped by channel membership | Inverts our sandbox trust model (H-169/H-170); membership-only scoping is weaker than grant+scope at both doors |
| Member roster as signed events | Last-writer-wins overwrites on concurrent admin adds (their own gotcha list); current-state belongs in transactional rows |
| New feature = new `kind` in a JSON event | Kind registries drift (their docs can't agree on the count) and untyped `content` fights business data; our migrations + generated contract are the deliberate cost |
| Local-first, relay-never-calls-LLM agent hosting | Their agents die when the laptop sleeps; ours run server-side, scheduled, unattended — different product, keep ours |
| Half-built approval gates | We already built the finished version (HITL + holds); nothing to learn |

## 10. Decisions needed before B1/B3 schema work (§10 gate)

Per the project rule — *no schema change without explicit approval of that
exact change* — B1 and B3 each need, before code:

1. **B1 exact fields:** chain head + entry field list (names, types,
   nullability, indexes, retention interaction), chain key
   (`(user_id, org_id)`), entry actions in v1, backfill/genesis policy.
2. **B1 dev parity:** Postgres advisory lock vs SQLite fallback — accept the
   divergence or design around it (Phase B1-0 spike answers feasibility;
   approval answers acceptability).
3. **B3 per-source candidacy:** Postgres FTS (prod-only) vs
   signature/keyword fusion (portable); whether run-log search includes
   redacted payloads (it must not — post-retention rows keep only tool
   names/status, and search must be honest about that).
4. **B2 product call:** derived presence only (recommended), or a real
   membership table with invite semantics — the latter is its own schema
   approval.

## 11. Risks

- **Small-box cost.** Every added write path lands on a constrained host;
  B1 appends are per-run-boundary, not per-step, and B3 candidates are
  bounded reads — measure in Phase 0s, don't assume.
- **Hash-format ossification.** Canonicalization mistakes are forever;
  versioning (§5) is not optional garnish.
- **Buzz drift.** Their surface changes every few days; anything copied
  should be copied as a *mechanism*, re-verified at phase start, never as a
  pinned dependency on their kinds/names.
- **Scope creep by analogy.** "One event log" is a tempting rewrite. It is
  explicitly out of scope: this plan borrows four mechanisms into the
  existing relational core.
