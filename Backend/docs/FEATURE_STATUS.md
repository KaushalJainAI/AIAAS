# Feature status

Dated **2026-12-10**. One row per major surface. This table is filled only
from evidence in `OPEN_WORK.md`, `IMPROVEMENT_SPRINT_2026_12.md`, the plan and
reference docs in this folder, `CLAUDE.md`, and `DESIGN_HISTORY.md` entry
titles and status lines. It is not a test report: a green unit-test suite
mentioned in a plan is recorded under **Proof** where the plan gives one, not
under **Measured**.

## How to read

- **Built** — `Yes — <date>` / `Partial — …` / `No` as the source docs state
  it. "Built" means the code is described as built in those docs; it is not
  re-verified here.
- **Checked by hand** — a person opening the real UI (or, for a provider, a
  real account) is recorded. `No` is used only where a source says it was
  *not* checked / not run. `Not recorded` means the sources checked say
  nothing either way.
- **Filmed flow** — a recorded video of the user flow working.
  Update 2026-12-10 (H-201): `FLOW_TESTS_PLAN.md` Phases 1–4 built — 10 flows
  filmed at phone (390×844) and desktop (1280×800), 22/22 passed in one
  combined run, videos in CI artifacts. Rows covered by a flow say Yes with
  its number; the rest remain `No`.
- **Deployed** — per-feature evidence of deployment. `Not recorded` is not
  "no": production exists (see `DEPLOY_PIPELINE_PLAN.md`), but most older
  features have no per-feature deploy record in the sources checked, so it
  is not inferred feature by feature.
- **Measured** — a real provider/production number (latency, cache hit,
  accuracy, benchmark score), not a unit-test count. `No` where a source
  says "unmeasured" / "not confirmed live" / "paid run pending".
- **Proof** — the date, commit, `H-` entry or number the other columns rest
  on, so a reader can check the claim. `—` means no such evidence was found.

## How to update

- When a hand check, filming, deploy or paid measurement happens, fill that
  one cell **and** put its date/commit/video/number in **Proof** in the same
  change. Never fill a cell from memory.
- Paid measurements are the runs in `PROOF_RUNS_PLAN.md` Part B. Each needs
  the owner's go-ahead for that run and its ceiling before it starts; none
  had started as of 2026-12-10.
- Remove a row's "Not recorded" only with a dated source. Keep history in
  `DESIGN_HISTORY.md`, not here.

## Table

| Feature | Built | Checked by hand | Filmed flow | Deployed | Measured | Proof (date/commit/video/number) |
|---|---|---|---|---|---|---|
| Chat turn and chat-as-orchestrator (read tools only, delegation reports back) | Yes — longstanding; prompt/memory rework 2026-09-28 | Not recorded | Yes — flow 02 (2026-12-10) | Not recorded | — | `PROMPT_AND_MEMORY_PLAN.md` built 2026-09-28; H-185 and H-187 (2026-11-27) delegated/late results; CLAUDE.md "Chat is the orchestrator" |
| Sub-agents, delegation and coding roster | Yes — sub-agents longstanding; coding roster 2026-09-22 | Not recorded (coding roster cannot run until a workspace engine exists) | No | Not recorded | — | `CODING_AGENTS_PLAN.md` built 2026-09-22; H-001, H-005; OPEN_WORK "Code tab" / workspaces engine raises on every call |
| Agent config, builder, schedules/triggers and specialist templates | Yes — config 2026-09-18; specialists 2026-09-20; schedules phases 1–4 2026-09-22 | No — browser click-throughs and acceptance checks not recorded | Yes — flow 10 (2026-12-10) | Not recorded | — | Plan status lines in `Backend/docs/README.md`; OPEN_WORK "Built, not yet checked" (agent config, specialists, schedules, tool configuration) |
| Approvals and HITL (pause/resume/reject, autonomy ladder) | Yes — longstanding | Not recorded (run-visibility Phase C manual checks not recorded) | Yes — flow 03 (2026-12-10) | Not recorded | — | H-021, H-088, H-089; `RUN_VISIBILITY_AND_REMINDERS_PLAN.md` built undeployed, manual checks not recorded |
| Approval and cost UX: edit before approving (B3), live turn cost (B12), per-reply cost breakdown, "Waiting for a slot" | Yes — 2026-12-09 (H-194); mobile parity + "edited by you" step chip 2026-12-10 (sprint follow-ups) | No — not checked by hand in a browser; mobile parity not run on a device (tsc/lint clean) | Yes — flows 03, 04 (2026-12-10) | No — undeployed | — | 2026-12-09 `394a01f`+`8c89fb0`; follow-ups `161bcc0` merged `540a160` into develop 2026-12-10; H-194, H-198-sprint-followups; targeted tests 166 passed on merged develop (tests, not a measurement) |
| Undo and change sets (per chat message and per run) | Yes — 2026-11-23 to 2026-11-25 | No — not checked by hand in a browser or on a phone | Yes — flow 06 (2026-12-10) | No — undeployed | — | `UNDO_PLAN.md` status; H-171..H-173, gap fixes H-181 (2026-11-25) |
| Messaging sends and the attended-send hold (20 s cancel window) | Yes — 2026-11-24; stop-keeping and watched-worker holds 2026-12-09 | Not recorded | Yes — flow 07 (2026-12-10) | No for the 2026-12-09 sprint changes — undeployed; earlier hold: not recorded | — | H-171 (2026-11-24); H-192 2026-12-09, branch `b8199d9` merged (sprint record) |
| Scanned-PDF reading (vision OCR of pages with no text layer) | Yes — 2026-12-09 (H-193) | No — long scans (up to 45 s) not checked in a browser | Yes — flow 08 (2026-12-10) | No — undeployed (sprint workstreams recorded undeployed) | No — accuracy on real scans unmeasured; paid run 3 in `PROOF_RUNS_PLAN.md` | 2026-12-09; `a25d195` merged (sprint record); H-193; sprint tests chat+inference+core+office 2567 passed |
| Raw-file and image injection checks (envelope across resume, raw docs scanned, vision check on raw images) | Yes — phases 1–2 2026-11-24, phase 3 2026-11-25 | Not recorded | No | Not recorded | No — clean/planted screenshot rates unmeasured; paid run 4 in `PROOF_RUNS_PLAN.md` | `INJECTION_GAPS_PLAN.md` status; H-176 (2026-11-24), H-178 and H-181 (2026-11-25) |
| Connectors and MCP catalogue (curated catalogue, retiring custom MCP servers) | Partial — core MCP longstanding; catalogue phases 0, 9 and 10 built 2026-11-24..25; phases 1–8 and 11 onward not started | No — each of the 23 API cards still needs a live `connector_check` with a test key | No | Not recorded | — | `CONNECTOR_CATALOGUE_PLAN.md` status; H-175 (custom servers retired behind `MCP_CUSTOM_SERVERS_ENABLED`); OPEN_WORK connector line |
| Orchestrator latency: prompt cache, speculative reads, connector tools on demand | Yes (earlier latency work mostly shipped; H-195 items built 2026-12-09) | Not recorded | No | Partial — earlier work recorded in production; the 2026-12-09 items are undeployed | Earlier: Yes (below). H-195: No — `cached>0` not confirmed on a live call, speculative gain and connector switch unmeasured (paid runs 1, 2, 7) | `ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md`: verified against running container 2026-09-18, tool discovery 6–35 ms, dominant cost provider TTFT; H-195 2026-12-09, `dcc0b5d` + `a8e181d` |
| Concurrency / lag fix (DB pool, checkpointer, sync-thread, memory) | Yes — phases 0–5 built 2026-09-24; phase 6 open | Not recorded | No | Not recorded (phase 5 helps only after the instance resize) | Not recorded | `CONCURRENCY_LAG_FIX_PLAN.md` phases 0–5 (CLAUDE.md, docs index); OPEN_WORK decisions line |
| Sandbox (`execute_python` / JS / commands; hardened `service` vs dev `inprocess`) | Yes — longstanding | Not recorded | No | Not recorded per feature (`SANDBOX_ENGINE=service` is the production setting in CLAUDE.md; JS/commands exist only on `service`) | — | H-169, H-170 (2026-11-24, Unix user per slot); `SANDBOX_EXECUTION.md`; CLAUDE.md sandbox row |
| Files, folders, VFS and recycle bin | Yes — VFS hardening 2026-09-26 | Not recorded | Yes — flow 09 (2026-12-10) | Not recorded | — | `VFS_HARDENING_PLAN.md` built 2026-09-26; CLAUDE.md inference/`vfs.py` rules |
| RAG / knowledge bases and extraction | Yes — longstanding | Not recorded | No | Not recorded | — | `RAG_STRATEGY.md`; CLAUDE.md inference app row (hierarchical RAG, `documents`/`extraction` routes) |
| Solutions and org/team knowledge (orgs, capture, shared KBs, citations, curators) | Yes — S0–S4 2026-09-28; K0–K7 2026-11-11; S5 benchmark not built | No — K0–K7 not checked in a browser | No | No — S0–S4 and K0–K7 recorded undeployed | — | `SOLUTION_MEMORY_PLAN.md` S0–S4 undeployed; `ORG_KNOWLEDGE_PLAN.md` K0–K7 undeployed, not checked in a browser |
| Notifications, HITL reminders and device push | Yes — longstanding; run-visibility reminders built (undeployed) | No — Phase C manual checks not recorded (run visibility) | No | Not recorded in general; No for run-visibility (undeployed) | — | `NOTIFICATION_SERVICE.md`; H-038, H-039; `RUN_VISIBILITY_AND_REMINDERS_PLAN.md` |
| Imagine media generation (image/video/audio via OpenRouter) | Yes — longstanding | Not recorded | No | Not recorded | — | `IMAGINE.md`; CLAUDE.md imagine app row |
| Missions and slash commands | Yes — P7 missions and P10 commands in platform build 2026-09-21; missions surfaced in Activity 2026-09-28 | Not recorded | No | Not recorded | — | `PLATFORM_CAPABILITIES_PLAN.md` P7/P10 built 2026-09-21; `ACTIVITY_PAGE_PLAN.md` built 2026-09-28; H-031, H-096 |
| Evals and benchmarks (suites, graders, supervision, work tier) | Yes — eval production plan implemented 2026-09-19; E-1–E-5 built 2026-09-24 | Not recorded | No | Not recorded | No — baseline, judge calibration and E-6 proof runs are paid runs pending owner go-ahead (runs 5–6 in `PROOF_RUNS_PLAN.md`) | `EVALUATION_PRODUCTION_PLAN.md` implemented 2026-09-19, paid runs pending; `EVAL_ENVIRONMENTS_PLAN.md` E-6 pending; OPEN_WORK paid-runs list |
| Security review fixes (whole-project review S1–S11, N1–N8) | Yes — built | Not recorded (S10 is an owner housekeeping step) | No | No — undeployed | — | `SECURITY_REVIEW_FIX_PLAN.md` built, not deployed; CLAUDE.md doc-index line |
| ChatGPT-plan provider ("Continue with ChatGPT", Responses API) | Yes — 2026-10-11 | No — never run against a real ChatGPT account | No | Not recorded (deployment setting `CHATGPT_PLAN_ENABLED` is False; hosted site needs OpenAI approval) | — | `CHATGPT_PLAN_PROVIDER_PLAN.md` built 2026-10-11, "never run against a real account"; OPEN_WORK same line |
| Mobile app (React Native / Expo, `mobile-native/`) | Yes — built and bundling 2026-11-12/13 (parity pass 2026-11-13) | No — not yet run on a device | No | Not recorded (no store release recorded; `eas init` open) | — | `MOBILE_APP_PLAN.md` status: built and bundling, not yet run on a device; OPEN_WORK mobile line |
| Frontend web pages (Connections, pane, office apps, UX overhaul, recent pages, keyboard shortcuts) | Partial — office suite phases A–F 2026-09-26; preview pane 2026-11-17; UX overhaul phases 0–11+13 2026-11-19; recent pages R1–R5 and shortcuts K1–K4 built 2026-11-26 (later phases open) | No — preview pane not checked in a real browser; UX overhaul not on a real phone; recent pages R1–R5 not yet checked in a browser; Sheets `=1+1` browser check still listed open | No | No for preview pane and UX overhaul (undeployed); Not recorded for the rest | — | Dates from `OFFICE_SUITE_PLAN.md`, `PREVIEW_PANE_AND_BROWSER_PLAN.md`, `UX_OVERHAUL_PLAN.md`, `RECENT_PAGES_PLAN.md` R1–R5, `KEYBOARD_SHORTCUTS_PLAN.md` K1–K4; OPEN_WORK built-not-checked lines |
| Deploy pipeline (Phases 2–3 code) and dev setup | Partial — deploy script (`scripts/deploy.sh`) built 2026-12-10, code only, not yet run against the server; Phase 1 (off-server backups) owner-gated; dev setup Phases 1–3 built 2026-12-10 (`check_env`, `seed_world`, `dev up/down`), Phase 4 mock mode deferred | No — deploy script dry-run tested only, no real deploy; `dev up` end-to-end on a fresh clone not run (tests + parse checks) | No | No — production unchanged (existing single server, manual checklist) | — | Deploy: `c454918` merged `2ee15c4`, 11 passed. Dev setup: `e95a8e3` merged `e7fc54a` into develop 2026-12-10, `test_dev_setup.py` 18 passed; H-199-dev-setup. Phase 1 + server `.env`/SECRET_KEY rotation awaiting owner |

## Contradictions and stale lines found while filling this

These are recorded, not resolved — resolving them is the parent session's
reconciliation pass (this change does not edit `CLAUDE.md` or `OPEN_WORK.md`):

- `Backend/docs/README.md` lists keyboard shortcuts and recent pages as
  "Proposed … Not built", but `KEYBOARD_SHORTCUTS_PLAN.md` says K1–K4 were
  built 2026-11-26 and `RECENT_PAGES_PLAN.md` says R1–R5 were built
  2026-11-26 (web, not checked in a browser). The table above follows the
  plan files.
- `CLAUDE.md`'s platform-capabilities summary still says "P0+P3 committed,
  the rest in the working tree", while `PLATFORM_CAPABILITIES_PLAN.md` and
  the docs index record P0–P10 built 2026-09-21. The table follows the plan.
- Connector catalogue tail phases: `OPEN_WORK.md` says phases "1–8 and
  11–14 not started"; `CLAUDE.md` says "11–13". Built phases (0, 9, 10)
  agree; the count of unstarted tail phases does not.
- Preview pane hand-check wording: `CLAUDE.md` says "checked by hand locally
  without a real browser engine"; `OPEN_WORK.md` says "Not checked in a real
  browser". Both are recorded as *not checked in a real browser* above.
- Mobile tab list: `CLAUDE.md` overview names tabs "Chat, Activity, Agents,
  Files, More", while `MOBILE_APP_PLAN.md` (2026-11-12/13) names four tabs
  then a full parity pass. Which tab set is current is not reconciled here.
- Undo date: `OPEN_WORK.md` and the docs index say "built 2026-11-25";
  `UNDO_PLAN.md` and `CLAUDE.md` say 2026-11-23 to 2026-11-25. The range is
  used above.

## Sources

`OPEN_WORK.md` (last reviewed 2026-12-09), `IMPROVEMENT_SPRINT_2026_12.md`,
`PROOF_RUNS_PLAN.md`, `FLOW_TESTS_PLAN.md`, `DEPLOY_PIPELINE_PLAN.md`,
`DEV_SETUP_PLAN.md`, the plan status lines in `Backend/docs/README.md`, the
individual plan docs named in **Proof**, `CLAUDE.md`, and `DESIGN_HISTORY.md`
titles (grepped, not read whole).
