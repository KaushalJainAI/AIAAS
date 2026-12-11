# Improvement round 2, December 2026

A record of the second round, started 2026-12-10 from the six plans written at
the end of the December sprint (`IMPROVEMENT_SPRINT_2026_12.md`). Read this to
find out what landed in `develop`, which branches carried it, and what is still
open. Companion record-keeping follows the sprint's: leads write `H-XXX-<topic>`
history entries, the parent renumbers at merge.

## Why

The sprint record left six proposed plans and a starter prompt
(`NEXT_WORK_PROMPT.md`): filmed flow tests, gap-register triage, sprint
follow-ups, one-command dev setup, a deploy pipeline, and proof runs. The owner
ran flow-tests and gap-triage first with two Opus leads, then authorised the
parent session to run the rest in parallel with sub-agents, under the plans'
own guardrails: no paid model calls, no production changes.

## How the work was run

- **Two original Opus leads** (separate sessions): flow-tests and gap-triage,
  each in a locked worktree off the integration branch.
- **Four parent-session sub-agent leads**, each in its own worktree off
  `integration/sprint-2026-12`: sprint-followups, dev-setup, deploy-pipeline
  (Phases 2–3 code only), feature-status (proof runs Part A only).
- **Interruptions and takeovers (2026-12-10):** the gap-triage Opus lead hit the
  5-hour usage limit; a replacement sub-agent inherited its worktree (Phase 1
  re-check committed, G4 partial uncommitted) and finished it. Later all three
  running sub-agents reported a network error (`ENOTFOUND opencode.ai`): sprint
  had in fact committed and finished before dying; dev-setup had drafted files
  but not committed, so the parent verified them, fixed one `check_env` false
  positive (comment-only env values), added its docs, and committed it.
  Flow-tests' original lead had committed an *unrun* Phase 1 and gone silent;
  a takeover sub-agent ran it, fixed three defects, and built Phases 2–4.
- **Merging:** parent session, one branch at a time into `develop` (the
  integration branch was merged into `develop` first, together with the
  generated-API-contract work that had been sitting uncommitted in the main
  folder). `main` untouched. Workflow-file pushes needed the `workflow`-scoped
  GitHub token (`gh auth token --user KaushalJainAI`); the default credential
  lacks that scope.

## Workstreams

| Workstream | Branch | Head commit | Design history |
|---|---|---|---|
| Feature status table (PROOF_RUNS Part A) | `feature/feature-status` | `68c18fc` | H-196 |
| Deploy pipeline, Phases 2–3 code (`scripts/deploy.sh`) | `feature/deploy-pipeline` | `c454918` | H-197 |
| Sprint follow-ups 1–8 (+10 at merge) | `feature/sprint-followups` | `161bcc0` | H-198 |
| Dev setup Phases 1–3 (`check_env`, `seed_world`, `dev up`) | `feature/dev-setup` | `e95a8e3` | H-199 |
| Gap register Highs, groups G1–G5+G4 | `feature/gap-triage` | `ca68099` | H-200 |
| Filmed flow tests Phases 1–4 | `feature/flow-tests` | `8128063` | H-201 |
| Generated API contract (main-folder work, committed at merge) | `develop` | `1b92146` (+ regens `01d2baf`, `d15c389`) | — (contract/README.md) |

### Per workstream, briefly

- **Feature status (H-196).** `FEATURE_STATUS.md`: 25 rows, evidence-only
  ("Not recorded" where sources are silent). Found 6 doc contradictions,
  recorded not resolved. Filmed-flow column since updated from H-201's flows.
- **Deploy pipeline (H-197).** `scripts/deploy.sh`: check_env → backup → SHA-tag pull →
  one-off migrate → start → health check with rollback; `--dry-run` tested
  (11 tests). Fixed en route: backend image lacked `pg_dump`, prod compose
  didn't pin CORS off. Phase 1 (off-server backups) and all server steps remain
  owner-gated.
- **Sprint follow-ups (H-198).** Calendar invites became sends (hold + eval
  allowlist); Stop stops the chat's delegated runs; hold race closed via
  `queued_at`; `pypdfium2` renders vector PDF pages for OCR/`ask_vision(page=)`;
  image check fails closed in `full` mode only (owner decision); mobile parity
  (edit-before-approve, live cost, queued runs); "edited by you" chip;
  `edited_arguments` declared (contract regenerated at merge). Item 9 deferred
  pending proof run 1.
- **Dev setup (H-199).** One settings table (`workflow_backend/envcheck.py`) behind
  `check_env`; `seed_world` (refuses non-local DBs) + `smoke_pages`; `dev up/down`
  scripts. Parent fix: comment-only env values (`KEY=   # comment` left literal
  by the local settings loader) are blank, not malformed. Phase 4 mock mode deferred.
- **Gap triage (H-200).** Phase 1 re-checked all 26 Highs (2 already fixed, 3
  partly, 21 open). Fixes by group: G4 webhook throttle + stop-workers + chat run
  cap; G1 runs that never end/start (in-process sweeps, no new Celery);
  G2 approvals resume-or-say-so; G3 auth/account (export + password-confirmed
  delete API; Settings UI left, see below); G5 CSP/settings-guard/eval-withhold/
  e-sign. Final: **22 fixed, 3 partly (A1 chat echo, A2 share survival by
  design, U2 UI), 1 blocked (A16 spend reservation — needs an owner design
  decision), 0 open.** At merge, C7's two stop implementations were reconciled:
  gap's turn-scoped pass runs first, sprint follow-up 2's chat-wide sweep second
  (chat-wide is the policy).
- **Flow tests (H-201).** Real backend + scripted model at the wire; the unrun
  Phase 1 didn't boot (three defects fixed: two event loops in seed, script
  blind to tool-result nudges, seeded wallet emptied by priced scripted turns).
  10 flows at phone + desktop, **22/22 passed** filmed, `flows` CI job with
  14-day artifacts. No product code changed; no `test.fail()` needed.

## Merge log (into `develop`)

1. API contract committed (`1b92146`), then `integration/sprint-2026-12` merged
   (`fa36f7b`) — December sprint + plans + feature-status + deploy.
2. Sprint follow-ups merged (`540a160`); contract regenerated (`01d2baf`).
3. Dev setup merged (`e7fc54a`); both CI steps (env check, contract drift) coexist.
4. Gap triage merged (`6961d51`); C7 reconciled; contract regenerated (`d15c389`);
   seedworld choke-point catch fixed (`e681a2c`, route solution creation through
   `solutions/api.save`).
5. Flow tests merged (`c956cb8`); history renumbered H-196…H-201 in file order,
   references updated; `OPEN_WORK` approval line merged from both sides.
6. Full backend suite on merged develop: **5,851 passed**, 1 failure (the
   choke-point catch above). Contract in sync; import contracts 4/4 kept.

## CI debt found after landing — fixed on `fix/ci-green`, flows still open

First real runner runs on `develop` failed where local Windows runs passed.
`fix/ci-green` (`30c8c58`, merged `9bd640a`) fixed all three root causes:

- **Flows job** installed `Backend/requirements.txt` (Windows-pinned:
  `python-magic-bin` has no Linux distribution) instead of
  `requirements-linux.txt` — now installs the Linux set (+ `libmagic1`).
- **Backend job**: 5 PDF-render tests failed because `pypdfium2` was in
  `requirements.txt` but not `requirements-linux.txt` — added, same pin.
- **Backend job**: 2 `EvalEmailTests` failed only on the runner — root cause was
  product code, not tests: `_all_recipients` joined to/cc/bcc into one strict
  `email.utils.getaddresses` call, which on **Python 3.12** discards the whole
  list when parsed/expected counts mismatch (the dev venv is 3.11, where it
  passes). Now parses each non-empty field separately.

After the fix: **backend CI green** (runs 48727778643, 48734209172). The flows
job boots and films on the runner. First pass **18 passed / 3 failed**; after
`fix/flows-runner` (H-204, merged `2108e23`) **20 passed / 2 failed** — flow 03
fixed (cold-first-resume warmup in arrange). Flow 07's first cause was diagnosed
from runner traces: the A15 autonomy clamp (landed on develop after the flows
branch was cut) pauses the Messenger for approval under a default Ask chat, so
no hold ever queues; the fix arranges a Never-ask session. That passed locally
but flow 07 **still** saw `holds: []` on the runner (run 48734209033). Second
diagnosis round (`fix/flows07-runner`, H-205, merged `2080021`) found the real
cause in the harness: gap close-out's A1 change added `updated_at` to
`search_agents` summaries, which broke the e2e script's parser (eager
`dict.get` default raising `KeyError`, swallowed; regex fallback assumed
`name` adjacent to the id) — so delegation never started and no hold existed.
Parser fixed, fixture now mirrors the real summary shape. **Run 48738638284:
flows job green on the runner (all 22 filmed flows), backend green** — the
first fully-green CI on develop for this work.

## Still open

Continuation work launched 2026-12-10 (sub-agents, results appended when merged):

- `fix/ci-green` — **done** (above): backend CI green on the runner.
- `feature/gap-phase3` — **done** (`29de86f`, merged `bcb6733`, H-202): all 118
  Med/Low rows re-checked and dated — Med 6 Fixed / 19 Partly / 44 Still open;
  Low 3 Fixed (+C14 partly) / 6 Partly / 39 Still open. Flagged: **C11 hides a
  High remainder** (lead turn recomputes taint after compaction; `curation.py`
  keeps no taint memory — `chat/turn/agent.py` ~2464), not fixed (register-only
  pass). Most important still-open Meds: C10, C17, A18, A12, R4/R17, O4, I1/I2,
  F12/F13, T6/T8.
- `feature/gap-closeout` — **done** (`7288506`, merged `cddc2ee`, H-203): A1
  chat `update_agent` now requires `expected_updated_at` (409 on stale, chained
  stamps); A2 verified-closed (SET_NULL survival deliberate, proven by test);
  U2 web Settings UI shipped (export download + typed/password-confirmed
  delete). Leftovers recorded in-row: mobile Settings UI, mobile builder echo.
  Register now: **Highs 25 fixed / 0 partly / 1 blocked (A16) / 0 open.**
- `fix/flows-runner` — **done** (`1a7fe1e`, merged `2108e23`, H-204): flow 03
  warmup + visible-row clicks; flow 07 A15-aware arrange (see CI section).
- `fix/flows07-runner` — **done** (`26dd474`, merged `2080021`, H-205): flow 07
  green on the runner as part of the fully-green run 48738638284 (above).

Owner-gated, nothing started: proof runs Part B (7 paid runs, each needs its
own go-ahead at its ceiling); deploy Phase 1 (GCS bucket, off-server backups,
restore test, server `.env` DEBUG/CORS fix, `SECRET_KEY` rotation, first
scripted deploy); A16 spend-reservation design decision; sprint item 9
(pending proof run 1); `dev up` on a truly fresh clone; mobile parity on a
real device. (The first real GitHub `flows` runner run landed green on
2026-12-11, run 48738638284 — see the CI section above.)
