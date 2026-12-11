# Triage and close the app-flow gap register

Status: Phase 1 done 2026-12-10. Phase 2 done 2026-12-10 on
`feature/gap-triage` (G4 `fb2ce6a`, G1 `00a231a`, G2 `5739d24`, G3 `a8ba431`,
G5 `3e3a4d5`, plus the late A9/A10/A15 fixes): of 26 Highs, 22 fixed,
3 partly (A1 chat-tool echo, A2 share survival by design, U2 Settings UI),
1 blocked with a precise reason (A16 spend reservation basis), 0 open.
Phase 3 done 2026-12-10 on `feature/gap-phase3` (docs-only re-check, no
product code changed): of 69 Med rows, 6 Fixed (C12 from G4, O3 `b8199d9`,
U6 `9c147b0`, W7-W9 re-verified), 19 Partly fixed, 44 Still open;
of 49 Low rows, 3 Fixed (C13 `3762287`, C19, F15 `5000c40` test-verified),
7 Partly fixed, 39 Still open. Remaining open now: 44 Med + 39 Low still
open outright, plus 19 Med + 7 Low partly fixed. One Med row hides a
security-relevant remainder: C11 (lead-turn taint can still be lost to
curation compaction; workers inherit taint). See H-202-gap-phase3.
Close-out 2026-12-11 on `feature/gap-closeout` (merged after Phase 3):
the three partly rows are closed as far as they were scoped — A1's chat-tool
echo (required `expected_updated_at`, 409 on stale), A2 proven Fixed with no
design change (published-share SET_NULL survival deliberate), U2's web
Settings UI (mobile Settings export/delete remains the noted leftover).
A16 stays blocked. See H-203-gap-closeout.

## Why

`APP_FLOW_GAP_REVIEW.md` lists about 140 open gaps (26 High, 66 Med, 47 Low),
found in the 2026-11-16 and 2026-11-19 reviews. OPEN_WORK.md only links to it,
so these gaps are invisible in every summary of what is left. The register is
also **stale**: a spot check on 2026-12-09 found U1 (silent token refresh)
already fixed by commit `b40aa43` but still marked Open, and W1 partly fixed
(sign-out clears the query cache; the 401 handler and `login()` still need
checking). Several Highs are real and serious.

## Phase 1: re-check every High (no fixes yet)

For each of the 26 High rows, read the named file on today's `develop` and mark
it **Still open**, **Fixed (commit)**, or **Partly fixed (what is left)**. Write
the result in the register's status column with the date. Spot-checked on
2026-12-09:

| Id | Gap | 2026-12-09 |
|---|---|---|
| U1 | Silent refresh 404s; everyone logged out after 24 h | Looks fixed (`b40aa43`); confirm with a test |
| W1 | Another account's cached data survives sign-in | Partly: sign-out clears; 401 path and `login()` unchecked |
| O2 | Video generation never finishes in prod (polling is a Celery task; prod runs no Celery) | Still open: `imagine/services/dispatcher.py` calls `poll_video_generation.delay` |
| U2 | No account deletion or export (DPDP/GDPR) | Still open: no route in `core/urls.py` |
| R2 | A webhook hit 1000×/min starts 1000 runs | Looks open: no throttle in `agents/views/triggers.py` |

The rest still need checking. Some overlap other plans: C7 (Stop leaves
detached workers running) is `SPRINT_FOLLOWUPS_PLAN.md` item 2, and E1 (eval
cases use real tools) was narrowed by H-192's eval send allowlist but not
closed for non-send tools.

## Phase 2: fix the Highs that are still open, grouped by mechanism

Group so one branch fixes one mechanism, not one row:
1. **Runs that never end or never start:** C4, C5, C6, F6, R15, T1, O2. The
   shared cause is work that is lost or stuck across a restart or a missing
   worker. Fix through `agents/recovery.py` and the in-process scheduler
   (`agents/scheduler.py::PERIODIC_JOBS`), never a new Celery dependency (prod
   runs none).
2. **Approvals that vanish or lie:** C1, C3, R1, R9. A person's answer must
   either resume the run or say clearly that it did not.
3. **Auth and account:** C2, U1, U2, W1. Revoked tokens must stop chat
   streams; account delete and export (DPDP, before May 2027).
4. **Abuse and spend:** R2, C12, C7. Throttle webhooks; a chat-level cap on
   detached workers.
5. **Content and isolation:** O1 (published page with `<header>` gets no
   network CSP), E1 (eval cases on real tools), A1 and A2 (agent edits and
   deletes that silently lose data), T2 (e-sign, latent while off).

## Phase 3: Med and Low

Re-check them in the same way, then fold the ones still open into the plans
for their area (flow tests will catch many UI ones: `FLOW_TESTS_PLAN.md`).

## Rules

- Re-check before fixing: never fix a row from its description alone.
- A failing test first for each High, named after the row id.
- Update the register row (status, date, commit) and OPEN_WORK.md in the same
  change.

## Done when

Every High row has a 2026-12 status; no High is open except ones the owner
chose to defer; OPEN_WORK.md states the remaining count by severity.
