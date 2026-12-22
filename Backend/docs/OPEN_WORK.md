# Open work

Everything still not done, in one list. Each line links to the doc with the
detail. When an item is finished, delete its line here and update the source
doc. Last reviewed 2026-12-14.

## Built, not yet checked

- **OpenCode free-models provider** (built on `feat/opencode-free-provider` 2026-12-13/14, undeployed, not checked by hand in a browser). Completion-only v1; the sidecar is opt-in (`opencode-free` compose profile) and the provider is off in deployment settings by default. Open: re-record the success fixture after a free-bucket reset; verify the usage convention against a live successful capture. [OPENCODE_FREE_PROVIDER_PLAN](OPENCODE_FREE_PROVIDER_PLAN.md)
- **Undo** (built 2026-11-25, undeployed). Checked by the filmed flow tests at phone and desktop sizes (2026-12-10, H-201); not checked by hand. Open: an adapter refusal (for example the WhatsApp 24-hour window) shows about 20 seconds late as a failed hold; Google reversals, redo, code-workspace changes and calendar holds are out of scope. [UNDO_PLAN](UNDO_PLAN.md) §10.
- **Preview pane and browser** (built 2026-11-17, undeployed). Not checked in a real browser. Production has no browser engine, so the browser tools stay hidden there. [PREVIEW_PANE_AND_BROWSER_PLAN](PREVIEW_PANE_AND_BROWSER_PLAN.md)
- **Team knowledge K0–K7** (built 2026-11-11, undeployed). Not checked in a browser. [ORG_KNOWLEDGE_PLAN](ORG_KNOWLEDGE_PLAN.md)
- **Security review fixes S1–S11** (built, undeployed). S10 is a housekeeping step for the owner. [SECURITY_REVIEW_FIX_PLAN](SECURITY_REVIEW_FIX_PLAN.md)
- **ChatGPT plan provider** (built 2026-10-11). Never run against a real account. Also open: a per-user concurrent-call cap, the `reasoning.encrypted_content` round trip, 503 retry, and the hosted-site consent screen. [CHATGPT_PLAN_PROVIDER_PLAN](CHATGPT_PLAN_PROVIDER_PLAN.md)
- **UX overhaul** (Phases 0–11 and 13 built 2026-11-19, undeployed). Not checked on a real phone or with a live agent run. [UX_OVERHAUL_PLAN](UX_OVERHAUL_PLAN.md)
- **Agent config, specialists, schedules, tool configuration.** Browser click-throughs and acceptance checks are not recorded. [AGENT_CONFIG_IMPROVEMENT_PLAN](AGENT_CONFIG_IMPROVEMENT_PLAN.md), [SPECIALIST_AGENTS_PLAN](SPECIALIST_AGENTS_PLAN.md), [SCHEDULES_SIMPLIFICATION_PLAN](SCHEDULES_SIMPLIFICATION_PLAN.md), [TOOL_CONFIGURATION_PLAN](TOOL_CONFIGURATION_PLAN.md)
- **Approval and cost UX** (built 2026-12-09, undeployed): edit a request before approving it (B3), the running turn's cost (B12), a cost breakdown on each reply, and "Waiting for a slot" on queued runs. Checked by the filmed flow tests at phone and desktop sizes (2026-12-10); not checked by hand. The mobile app draws all of it since 2026-12-10 (chat + Inbox editors, live cost, breakdown, queued runs; typechecked and linted, not run on a device). [UI_REDESIGN_PLAN](UI_REDESIGN_PLAN.md), [mobile-native/PARITY.md](../../mobile-native/PARITY.md)
- **Sheets formulas.** Check in a browser that `=1+1` shows 2 without a reload. [OFFICE_SUITE_PLAN](OFFICE_SUITE_PLAN.md)
- **Orchestrator latency** (built 2026-12-09, undeployed): the prompt-cache fix (OpenRouter `session_id`, frozen first-pass notes), speculative read dispatch, and on-demand connector tools (off). Open: confirm `cached>0` on a live call, decide the connector switch from a measured run, read the `[Latency] speculative` gain in production. [ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN](ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md)
- **Mobile app.** Not yet run on a device. Also open: voice input and read-aloud, the "Allow for this chat" approval scope, `eas init`, the DeviceToken route, and Google connect (needs the website deployed). [MOBILE_APP_PLAN](MOBILE_APP_PLAN.md), [mobile-native/PARITY.md](../../mobile-native/PARITY.md)

## Not built yet
- **Page redesign.** Agent, Activity, Connections, Tools and Evals rebuilt around one question each, plus smaller page fixes. Proposed 2026-12-22. [PAGE_REDESIGN_PLAN](PAGE_REDESIGN_PLAN.md)
- **Buzz learnings.** Hash-chained audit for runs (B1), agent presence / "agents in this room" (B2), unified incident-memory search over solutions + chat + runs + changes (B3), mission room read-model (B4). B0's design rules are docs-only. B1/B3 need the owner's exact schema approval (§10 of the plan) before any code. [BUZZ_LEARNINGS_PLAN](BUZZ_LEARNINGS_PLAN.md)
- **Code tab.** `/code` opens a placeholder page (`better-n8n-frontend/src/pages/Code.tsx`). The real tab needs a workspace engine, and `Backend/workspaces/engine.py` raises on every call. [CODING_AGENTS_PLAN](CODING_AGENTS_PLAN.md)
- **Run-view upgrades** (live view, P8). [PLATFORM_CAPABILITIES_PLAN](PLATFORM_CAPABILITIES_PLAN.md)
- **Evals.** Remove chat from the agent page so evals are owned by the orchestrator; starter-kit coverage for every agent type; the create-dataset wizard. [EVAL_EXPANSION_PLAN](EVAL_EXPANSION_PLAN.md)
- **Solution memory.** The S5 benchmark suite; a per-org choice of capture model. [SOLUTION_MEMORY_PLAN](SOLUTION_MEMORY_PLAN.md)
- **Team knowledge, later items.** Share agents with an org, topic owners, export before deleting an org. [ORG_KNOWLEDGE_PLAN](ORG_KNOWLEDGE_PLAN.md)
- **Vision agent.** `ask_vision` on a PDF page is built (2026-12-10: `page=` renders the page with pypdfium2, and vector-drawn pages are rendered for OCR too, `inference/ocr.py`); chart pages and lifting `chat/vision/` into a shared `perception/` package remain open. [VISION_AGENT](VISION_AGENT.md)
- **Agent config.** The draft switch needs a data migration. [AGENT_CONFIG_IMPROVEMENT_PLAN](AGENT_CONFIG_IMPROVEMENT_PLAN.md)
- **Specialists.** Screenshots to `ask_vision`; charts inside `.docx`. [SPECIALIST_AGENTS_PLAN](SPECIALIST_AGENTS_PLAN.md)
- **Schedules.** Optional Phase 5 (the same claim-then-run fix for the other sweeps). [SCHEDULES_SIMPLIFICATION_PLAN](SCHEDULES_SIMPLIFICATION_PLAN.md)
- **Connector catalogue.** Phases 1–8 and 11–14 not started (0, 9 and 10 are built). Each of the 23 API cards needs a live `connector_check` with a test key. Cal.com's per-operation `cal-api-version` values are declared in `calcom.json` (from Cal.com's reference, 2026-11-25) and still need that live check. [CONNECTOR_CATALOGUE_PLAN](CONNECTOR_CATALOGUE_PLAN.md), [DESIGN_HISTORY.md](../../DESIGN_HISTORY.md) (H-179)

## Found in the 2026-11-25 reviews

- **Vision injection check and scanned-PDF reading: accuracy unmeasured.** The labelled runs (clean and planted screenshots; real scans) are paid model runs and need the owner's go-ahead. [INJECTION_GAPS_PLAN](INJECTION_GAPS_PLAN.md) Phases 3 and 4

## Production

- **Backups stay on the VM.** The nightly dump and uploads are not copied off the VM, and there is no disk snapshot schedule. [DEPLOYMENT.md](../../DEPLOYMENT.md) §7
- **Backups are world-readable** on the VM.
- **`SECRET_KEY` is short.** Rotating it logs everyone out. The quiet-hour rotation plan is written (DEPLOYMENT.md §5); doing it is still an owner step, and it has not been done.
- **Server `.env` still sets `DEBUG` and CORS to True.** The tracked prod compose now pins both `False` in `environment:`, so they do not reach the app, but fix the server file itself so it is not wrong. [DEPLOYMENT.md](../../DEPLOYMENT.md) §5

## Paid runs (needs the owner's go-ahead)

- The prompt-cache check: a two-turn chat on `deepseek/deepseek-v4.1-flash`, reading `cached=` and `kept=` on `it>=1`. [ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN](ORCHESTRATOR_LATENCY_OPTIMIZATION_PLAN.md)
- Eval baseline, judge calibration, and proof that the smoke deploy gate works. [EVALUATION_PRODUCTION_PLAN](EVALUATION_PRODUCTION_PLAN.md)
- E-6 proof runs of judge-built test worlds. [EVAL_ENVIRONMENTS_PLAN](EVAL_ENVIRONMENTS_PLAN.md)
- The `work-code-team` benchmark (also needs the workspace engine). [CODING_AGENTS_PLAN](CODING_AGENTS_PLAN.md)
- τ²-bench (deferred: needs a simulated-user loop). [EVALUATION_PRODUCTION_PLAN](EVALUATION_PRODUCTION_PLAN.md)
- Eval scoring on real traffic (Phase 7) and the open decisions (deploy-gate tolerance, smoke retry rule, first data-analysis dataset, AgentDojo, a second model under test). Defaults are proposed; the owner confirms. [EVALUATION_PRODUCTION_PLAN](EVALUATION_PRODUCTION_PLAN.md), [EVAL_EXPANSION_PLAN](EVAL_EXPANSION_PLAN.md)
- The browser proof run (preview plan Phase 6). Needs a browser provider. [PREVIEW_PANE_AND_BROWSER_PLAN](PREVIEW_PANE_AND_BROWSER_PLAN.md)

## Decisions still open

- **Compute isolation:** which provider runs a private machine per user (D1), and the owner questions in §6. [COMPUTE_ISOLATION_PLAN](COMPUTE_ISOLATION_PLAN.md)
- **Concurrency:** Phase 6 (more than one process), only if measurements call for it. Phase 5 helps only after the server is resized. [CONCURRENCY_LAG_FIX_PLAN](CONCURRENCY_LAG_FIX_PLAN.md)

## Next round

The next steps are written as plans (proposed 2026-12-09): [DEPLOY_PIPELINE_PLAN](DEPLOY_PIPELINE_PLAN.md), [DEV_SETUP_PLAN](DEV_SETUP_PLAN.md), [PROOF_RUNS_PLAN](PROOF_RUNS_PLAN.md), [SPRINT_FOLLOWUPS_PLAN](SPRINT_FOLLOWUPS_PLAN.md), [GAP_REGISTER_TRIAGE_PLAN](GAP_REGISTER_TRIAGE_PLAN.md). [NEXT_WORK_PROMPT](NEXT_WORK_PROMPT.md) starts them. ([FLOW_TESTS_PLAN](FLOW_TESTS_PLAN.md) Phases 1–4 were built 2026-12-10, H-201.)

**Conversation versions** (proposed 2026-12-22, not built): edits and retries keep the old version, and going back can undo file changes. Waits for the owner's approval of the schema. [CONVERSATION_VERSIONS_PLAN](CONVERSATION_VERSIONS_PLAN.md)

## Gaps register

The app-flow review's gaps have a status column: [APP_FLOW_GAP_REVIEW](APP_FLOW_GAP_REVIEW.md). On 2026-12-10 all 26 Highs were re-checked and closed out on `feature/gap-triage`: 22 fixed, 3 partly (A1 chat-tool echo, A2 by design, U2 Settings UI), 1 blocked with a precise reason (A16). Phase 3 re-checked the Med/Low rows on 2026-12-10 (`feature/gap-phase3`): Med 6 fixed / 19 partly / 44 still open; Low 3 fixed / 7 partly / 39 still open. See [GAP_REGISTER_TRIAGE_PLAN](GAP_REGISTER_TRIAGE_PLAN.md).
