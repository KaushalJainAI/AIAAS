# Improvement sprint, December 2026

A record of the parallel improvement sprint started 2026-12-09: why it was run,
how the work was split, what each branch changed, and what is still open. Read
this to find out what landed in `develop` from the sprint and where its detail
lives.

## Why

A review on 2026-12-09 compared AIAAS with similar products. Its main findings
were that a lot is built but never checked end to end, production is one small
server with no off-server backups, there are no benchmark numbers, and the
product is very broad. The owner chose four code-only workstreams to improve the
system now. None of them needed paid model runs or production changes.

## How the work was split

- **Four lead agents (Opus)**, one per workstream. Each worked in its own git
  worktree on its own branch off `develop`, and could hand small jobs to helper
  agents (Haiku).
- **Rules every lead followed:** CLAUDE.md's core rules; a failing test first for
  each bug; the model scripted at the wire (`llm/testing.py`), never patched; no
  paid model calls; no merge, push or production access; docs updated with the
  code. Each lead wrote a `DESIGN_HISTORY.md` entry with a placeholder number
  (`H-XXX-<topic>`), renumbered when merged.
- **Merging:** done by the parent session, one branch at a time, onto an
  integration branch (see the merge log), with conflicts resolved and the full
  backend suite run on the result before it goes into `develop`. `main` is not
  touched.
- **Interruption:** all four leads hit the account's 5-hour usage limit at the
  same moment (2026-12-09, shortly before 23:10 IST) and stopped mid-work with their
  changes uncommitted. Their worktrees kept the changes; each lead was resumed
  after the limit reset at 23:10 and finished from where it stopped.

## Workstreams

| Workstream | Branch | Status | Design history |
|---|---|---|---|
| Safety bug fixes (2026-11-25 reviews) | `feature/safety-review-fixes` | `b8199d9`, merged | H-192 |
| Reading scanned files | `feature/scanned-files` | `a25d195`, merged | H-193 |
| Approval + cost UX | `feature/approval-cost-ux` | `394a01f` + `8c89fb0`, merged | H-194 |
| Speed under load | `feature/orchestrator-latency` | `dcc0b5d` + `a8e181d`, merged | H-195 |

### Safety bug fixes (`feature/safety-review-fixes`)

- **Stop is kept on the chat.** `ChatSession.stopped_at` (migration
  `chat.0023_chatsession_stopped_at`) records when Stop was pressed. A held
  send queued before that time is cancelled, so a new turn on the same session
  key or a restart cannot hide the stop. It also covers the chat's workers'
  sends.
- **Workers started from a watched turn hold their sends.** A worker delegated
  from a chat turn, or from a run a person started, counts as attended, so its
  sends wait in the hold window (`OUTBOUND_HOLD_SECONDS`). Schedules, triggers,
  missions and evals still send at once.
- **A dying chat turn closes its change set** on every exit path once the user's
  message exists. A pause for approval still leaves it open, by design.
- **Evals send only to an allowlist.** `EVAL_SEND_ALLOWLIST` (empty by default,
  so evals send nothing real) and the AI disclosure is always added to eval
  messages.
- **Extra fix:** `run_agent` started its worker as a chat run even when a
  schedule called it, which skipped the `allow_unattended` check, the recipient
  allowlist and the disclosure. It now starts an unattended worker. A scheduled
  agent that delegates through `run_agent` to an agent without
  `allow_unattended` is now refused.
- **Tests:** chat + core 1852 passed, 4 skipped; messaging + logs + agents +
  eval 1447 passed, 1 failed (an old test that assumed evals send freely, then
  updated).
- **Open:** calendar invites and `call_api` are not send tools, so the hold and
  the eval allowlist do not cover them. A small race remains (a send written
  just after Stop, with a new turn within 20 s). Stopping the chat cancels its
  workers' held sends but does not stop the workers.

### Reading scanned files (`feature/scanned-files`)

- **Scanned PDFs are read.** `inference/ocr.py::read_pdf` takes the picture out
  of each page with no text layer and has a vision model transcribe it, through
  `llm/access.py` (the user's key first, else the platform key as credits).
  Used by chat uploads, knowledge-base indexing and `ocr_document`.
- **Settings:** `SCAN_OCR_PROVIDER`, `SCAN_OCR_MODEL` (default `openrouter` /
  `meta-llama/llama-4-scout`; blank model turns it off), `SCAN_OCR_DAILY_PAGES`
  (200). Caps in `thresholds.py`: 20 pages per document, 45 s per document.
- **Fails closed:** any page left unread keeps the upload `scan_incomplete`, so
  its turn still starts tainted. The transcribed text is third-party text and
  goes through the injection checks.
- **Images:** `INJECTION_CHECK_MAX_IMAGES` 4 → 8, every image up to the cap is
  checked, and a turn with more images is tainted without a model call.
- **No new dependency.** Tesseract (a system binary) and pymupdf (AGPL) were
  rejected.
- **Tests:** chat + inference + core + office 2567 passed, 4 skipped.
- **Open:** accuracy on real scans is unmeasured (needs a paid run); pages
  drawn as vector outlines and JBIG2 images stay unread and taint; uploads of
  long scans can take up to 45 s, not checked in a browser.

### Approval + cost UX (`feature/approval-cost-ux`)

- **Edit before approving (B3).** The chat approval card and the Inbox have an
  "Edit" button (`components/content/ArgumentsEditor.tsx`). The edit is stored
  in checkpoint metadata (`edited_tool_args`) next to the approval, so it
  survives the `interrupt()` rerun. `tools_node` swaps in the edited arguments
  before the gates, so both dispatch doors and each tool's scope checks see
  only the edit: an edit cannot widen access. `chat/turn/edits.py::checked_edit`
  allows only known keys, the same types, required keys kept, at most 64 KB,
  latest turn only, never `ask_user`/`answer_subagent`. An edit always means
  "approve once". The model is told what the person changed.
- **Live turn cost (B12).** The chat stream sends a `turn_usage` frame after
  every model call (a running total, priced like the saved message); the status
  panel shows "est. so far". Chat only.
- **Cost breakdown per message.** `metadata.cost_breakdown` (answer,
  follow_ups, tools, side_calls) always sums to `cost_usd`; the receipt's cost
  opens the list.
- **Queued runs.** `logs/queued.py` keeps a cache mark while a run waits for an
  admission slot (the `workflow_queued` frame usually goes out before the
  browser's socket opens). Run list, run detail and Activity report `queued`;
  the web shows "Waiting for a slot".
- **Tests:** backend 2599 passed, 4 skipped; frontend `tsc -b --force` clean,
  lint 0 problems, vitest 1164 passed.
- **Open:** the mobile app shows none of the four (listed in
  `mobile-native/PARITY.md`); the steps panel does not show the `edited` flag;
  `edited_arguments` is not declared on the approve serializer (missing from
  the OpenAPI docs); a turn's final cost can be a little above its last live
  figure. Not checked by hand in a browser.

### Speed under load (`feature/orchestrator-latency`)

- **Why prompt-cache hits were zero.** Our own prefix was already stable
  (system prompt and tool list byte-identical on every call). Two causes were
  ours to fix:
  1. OpenRouter serves a model from several upstreams, each with its own
     cache, and keeps a conversation on one only after a cache hit. Every
     request now sends `session_id` (OpenAI: `prompt_cache_key`), an opaque
     hash of the conversation id (`llm/access.py::cache_key_for`). The likeliest
     cause; **not confirmed on a live call**.
  2. On pass two the question moved one slot, so it was read uncached again.
     The first pass's trailing notes now stay where they were sent
     (`agent.OPENING_NOTES_KEY`).
  Every `[Latency]` log line now ends `head=<digest> kept=<k>/<n>`, so a log
  shows whether a miss was our prefix moving or the provider.
  `chat/tests/test_prompt_prefix.py` pins the stable prefix over three turns.
- **Speculative reads** (`chat/turn/speculation.py`,
  `SPECULATIVE_TOOL_DISPATCH`, on). A safe read (declared `read` +
  `parallel`, not sensitive, not gated, not spending, not the browser) starts
  as soon as its arguments finish streaming, through the run's own dispatcher.
  The results are used only if the whole batch was started early; otherwise
  all are cancelled and the batch runs as before, approvals first.
- **Connector tools on demand** (`chat/tools/connections.py`,
  `CHAT_DEFERRED_CONNECTOR_TOOLS`, **off**). Chat sees connections by name and
  loads their tools with `load_tools`. Off because it adds a round trip; decide
  from a measured run. The MCP listing now starts beside the first model call.
- **Tests:** chat + agents + llm + mcp_integration + tools_config 3076 passed,
  11 skipped.
- **Open (paid runs, owner's go-ahead):** confirm `cached>0` on a two-turn
  chat on `deepseek/deepseek-v4.1-flash`; measure the speculative gain; decide
  the connector switch.

## Merge log

`develop` could not be merged into in the main folder: another session had
uncommitted work there (the generated API contract, `contract/`). So the
branches were merged, in this order, into `integration/sprint-2026-12` in a
separate worktree (`../AIAAS-integration`), cut from `develop` at `b762a7b`:

1. `feature/safety-review-fixes` → `70c5efb`. Clean.
2. `feature/scanned-files` → `555b9c1`. Conflicts in `OPEN_WORK.md` (each
   branch removed different lines; kept both removals, merged the two
   "accuracy unmeasured" lines into one) and `DESIGN_HISTORY.md` (both entries
   kept).
3. `feature/approval-cost-ux` → `6c11942`. Conflicts in `OPEN_WORK.md` (the
   vision-agent line from scanned-files, the agent-config line from this
   branch) and `DESIGN_HISTORY.md`.
4. `feature/orchestrator-latency` → `12ee476`. Conflicts in `OPEN_WORK.md`
   and the latency plan's Open list: the latency line and the admission-wait
   line both went, since this sprint built both. `DESIGN_HISTORY.md` entries
   renumbered H-192..H-195 in the same commit.

Then the docs pass: the new settings (`SCAN_OCR_*`, `SPECULATIVE_TOOL_DISPATCH`,
`CHAT_DEFERRED_CONNECTOR_TOOLS`; `EVAL_SEND_ALLOWLIST` came with its branch)
and a model-table row for scanned-PDF reading went into CLAUDE.md; the docs
index rows for the latency, injection-gaps and UI-redesign plans were updated
and this file added.

Checks on the combined branch: import contracts 4 kept, 0 broken;
`makemigrations --check` no changes; the full backend suite 5736 passed, 47 skipped, 0 failed (11 min) (the one new migration is
`chat.0023_chatsession_stopped_at`); the frontend changed only on the
approval-cost-ux branch, where tsc, lint and vitest passed.

## Not done in this sprint

The other weaknesses from the 2026-12-09 review still stand: production is one
small server with backups that never leave it, no benchmark numbers (paid runs
need the owner's go-ahead), the Code tab and the per-user compute machines, and
a browser engine for production. A separate study of another project's
practices suggested video-recorded Playwright tests per user flow, a deploy
pipeline that backs up before migrating and checks health before moving
traffic, and a one-command local setup as the next steps.
