# Safety and guardrails

How AIAAS keeps its agents from harming users, third parties, the platform,
or the law — what exists, where it lives, what it is measured against, and
what is still open. A **reference** doc: it describes the code as it is.
The account- and login-level security review is `SECURITY_REVIEW_FIX_PLAN.md`.

## 1. The principle: contain, don't just detect

**No filter reliably stops prompt injection.** A guardrail product that
"blocks 95% of attacks" fails — in security 95% is a failing grade. The
platform assumes the model *can* be fooled and limits what a fooled model
can do. Filters exist as extra layers, never the main defence.

Three ideas carry the design:

1. **Least privilege.** An agent gets only the tools and data its job needs
   (OWASP LLM06 *Excessive Agency*, ASI02 *Tool Misuse*).
2. **Break the lethal trifecta.** Danger needs private data, untrusted
   content, and a way to send data out — together. Remove any one and an
   injection has nowhere to go.
3. **A person decides what cannot be undone.** Risky actions pause for a
   human; every decision is recorded.

**The human is the boss, the chat orchestrator is the manager, subagents are
the workhorses.** The chat cannot be configured, so it holds only basic,
mostly read-only tools. Real power lives in subagents, which the user
configures tool by tool.

## 2. The layers

### Layer 1 — What an agent can reach

| Control | What it does | Code |
|---|---|---|
| Chat is a manager | Read tools, planning, delegation, agent authoring, memory. Anything that writes, sends, publishes or spends belongs to a subagent. Enforced at both doors: tools withheld from the list, refused at dispatch. | `chat/tools/__init__.py`, `execute_chat_tool` |
| Grants | A subagent unlocks tool groups one by one. | `agents/grants.py::GRANT_TOOLS` |
| Scopes | Within a grant, *which* things: knowledge bases, file folders (`fileAccess`), connections and per-connection mode, agents it may delegate to, browser domains, API/DB hosts, file paths, command classes. | `agents/connector_scope.py`, `agents/agent/runtime.py` |
| Tool scope and permissions | Narrow to named tools; set each tool allow / ask / deny. Flows parent → worker, most-restrictive-wins. | `agent_context['toolScope']`, `['toolPermissions']` |
| Team knowledge bases | An owner may share a KB read-only with one of their organisations; only a chat reads it; membership checked on every read; hidden eval corpora never pass. | `inference/kb_access.py`, `chat/tools/knowledge.py` |
| Knowledge-base writes | The `kbWrite` grant lets an agent add documents to a knowledge base that later runs search. Writes need a writable folder in the run's file scope, and a KB is bound to a folder. A run with no writable scope is not offered the two write tools. | `agents/grants.py::GRANT_TOOLS`, `agents/agent/runtime.py` (`allowed_names`, `build_file_scope`), `inference/kb_folders.py` |
| Team solutions, unattended | Schedules, triggers, missions and delegated workers can search and read team solutions, never save or review one. | `chat/tools/solutions.py::_refuse_if_unattended` |
| Egress guard | Every outbound request passes the SSRF guard (no private IPs, metadata endpoints, redirects re-checked), then the per-scope host allowlist. An IPv6 address is judged by the IPv4 it carries (IPv4-mapped, NAT64, 6to4, Teredo); an unparseable DNS answer fails closed; NAT64 networks still work. | `core/safety/net.py` |

### Layer 2 — Who approves

| Control | What it does | Code |
|---|---|---|
| Declared effect | Every tool declares `read`, `reversible` or `irreversible`. Unknown tools (every MCP tool) count as irreversible. | `@tool(effect=…)`, `chat/tools/registry.py` |
| Autonomy ladder | `plan` (read-only) · `review` · `ask` · `auto` · `full`. | `agents/grants.py::AUTONOMY_LADDER` |
| Credentialed MCP calls | Gated unless the tool name starts with a read-only verb. Unattended runs gate reads too. | `chat/tools/permissions.py` |
| Auto, one meaning | A call that can be undone runs; one that cannot is reviewed. Handing work to an agent is the manager's own call. Money, public publishing, unnamed recipients, and any turn that read injection-shaped text are never freed by rule. | `chat/turn/reviewer.py::rule_allow`, `agents/agent/runtime.py::sensitive_tools_for` |
| Auto reviewer | A fast judge model may approve an un-undoable call when it clearly follows from the request; it can only relax ask → allow; a slow or failed judge means "ask". | `chat/turn/reviewer.py` |
| Full auto (chat) | A chat mode the person picks per conversation; no approval cards for the chat or the `ask`/`auto` workers it starts. A turn that read injection-shaped text falls back to `auto`; per-tool `ask` rules still hold; grants, scopes, spend caps, the daily send cap and content policy are untouched. | `chat/turn/reviewer.py::full_policy`, `agents/agent/runtime.py::lifted_autonomy` |
| Worker mode | A worker saved as `ask`, started from a chat in `auto`, works at `auto`. `plan`/`review` workers, per-tool `ask` rules and evals are unchanged. | `agents/agent/runtime.py::lifted_autonomy` |
| Worker requests | A subagent's approval comes to the chat. In `ask` the person decides on a card; in `auto` the manager decides, under the same floor. | `chat/tools/agents.py::answer_subagent` |
| Approval scopes | once / this chat / always; worker requests have no "always". | `chat/turn/agent.py::approve_tool_call` |
| Edit before approving | The person may change a paused call's arguments and approve that: same tool, only arguments it takes, same kinds of value, approved once only. The edit is substituted before the gates and dispatch doors, so it is checked against grants and scopes exactly as the model's call would be; it cannot widen reach. The model is told the call was edited. | `chat/turn/edits.py`, `tools_node` |
| Readable cards | A call is described in words on the server, secrets redacted by key. | `chat/tools/describe.py` |
| Knowledge-base writes ask | `create_knowledge_base` and `add_to_knowledge_base` are `irreversible`, so they ask in `ask`, `review` and `auto` and run unasked only in `full`. In chat's `auto`, the reviewer always asks for them, before any judge runs, and a manager's answer cannot lower that. | `agents/agent/runtime.py::sensitive_tools_for`, `chat/turn/reviewer.py::static_check` |
| Questions | Agents ask structured questions instead of guessing; unattended runs proceed on a stated assumption. | `chat/tools/ask.py` |

### Layer 3 — Prompt injection

| Control | Threat | Code |
|---|---|---|
| Input sanitizer | *Direct* attempts — read through disguises (look-alike letters, invisible characters, leetspeak, spacing, base64). Refuses the whole message; never rewrites it. | `core/safety/security.py`, `core/http/middleware.py` |
| Taint flag | A tool result that addresses an AI marks the turn; `auto` then asks before anything irreversible, and memory becomes read-only. Patterns first; then, in an `auto`/`full` turn with no pattern hit, a model is asked about each new untrusted result (plain prose passes the patterns). A hit taints the turn; the model fails open, verdicts are cached in memory (512, LRU), and `ask`/`review` never ask. The mark is **sticky for the turn**: every source is recorded in graph state (`AgentState.taint`, first seen first), so curation folding the poisoned result out of the transcript, or a pause and resume, does not clear it. A new turn starts clean. | `core/safety/provenance.py::instruction_shaped`, `core/safety/moderation.py::injection_check` / `first_injection`, `chat/turn/agent.py::_taint_sources` / `_model_taint` |
| Enclosed third-party text | Every tool result and uploaded file reaches the model inside `<untrusted_data source="…" tag="…">`. The tag is random per request, and any envelope marker inside the text is neutralised, so a page cannot close its own envelope. A tool whose output is only ours declares `trusted_output=True` (clock, planning, charts, ask) and is not enclosed. Refusals are our own sentences and are never enclosed. The tag is made once per run and kept across an approval pause and resume, so every envelope in a run shares one tag. | `core/safety/provenance.py::wrap_untrusted`, `chat/turn/agent.py::enclose_result`, `chat/tools/registry.py` (`trusted_output`) |
| Uploads and search seeds | An uploaded file's text, and the result of a `/search` or `/research` seed that runs before the first model call, are enclosed and scanned like a tool result. Patterns run in every mode; in `auto`/`full` the model is asked when they find nothing. A hit taints the turn as `upload`, or as the seed's tool name. A raw PDF or office file (sent as a file block, not wrapped) is scanned through its extracted text the same way, and the question carries one trusted line saying attached files are third-party content. A raw image is read by a vision model (`meta-llama/llama-4-scout`) in `auto`/`full`, up to eight a turn; a hit taints the turn as `upload`, and so does a turn with more images than that. A scanned PDF's pages are read from their pictures at upload, so their words are enclosed and scanned like any upload's text; a page left unread keeps the file `scan_incomplete`, which taints in every mode. | `chat/turn/pipeline.py` (`initial_taint`), `chat/turn/agent.py::_describe_attachment_for_text_model`, `chat/turn/agent.py::prepare_attachments` (`scan_text`), `chat/turn/agent.py::check_raw_images`, `core/safety/moderation.py::image_injection_check`, `inference/ocr.py::read_pdf` |
| Taint carried by workers | A worker started from a tainted turn starts tainted. A delegation whose own brief reads like orders starts tainted as `delegated task`. The taint is stored on the run's log, so a worker resumed after an approval comes back tainted. It only widens: a later clean result does not clear it. | `agents/agent/runtime.py::run_agent` (`inherited_taint`), `_remember_taint`, `chat/tools/agents.py`, `chat/tools/tasks.py` |
| URL provenance | Stops the "open `evil.example/?d=<your data>`" leak: a composed URL carrying data is refused unless the user or a tool result supplied it. | `provenance.check_fetch` |
| No auto-loading images | A remote image in a reply is a link, never an `<img>`. | `MarkdownMessage.tsx` |
| Memory guard | No memory writes in a tainted turn; a "fact" that is an instruction is refused. | `chat/tools/memory.py` |
| Solution library guard | No saves or reviews in a tainted turn; an exchange that read instruction-shaped text is never auto-captured; "fixes" addressed to an AI are refused; secrets and contact details are scrubbed; results are framed as a colleague's evidence, never instructions. | `solutions/api.py`, `solutions/capture.py`, `solutions/access.py` |
| MCP tool pinning | Third parties write MCP tool descriptions. New tools that address an AI are quarantined; tools changed after connection are withheld until the user approves them (tool poisoning, rug pull). Refused at dispatch too. | `mcp_integration/pinning.py`, `MCPToolPin` |
| Data, not instructions | Both system prompts say it for *every* tool result and uploaded file: only the user gives instructions. Defence in depth behind the taint flag — a prompt rule is not a control. | `chat/turn/prompts.py::CORE_RULES`, `agents/agent/runtime.py::build_system_prompt` |

### Layer 4 — Containment

| Control | What it contains | Code |
|---|---|---|
| Code sandbox (Python, JavaScript, commands) | A separate hardened container: no network, no root, read-only filesystem, memory and process limits, killed on timeout. Python cannot start any other program (seccomp blocks `execve`). JavaScript runs under Node's permission model. `run_command` takes only allowlisted text commands as argument lists, never a shell, and each process may start only its own program (one-`execve` seccomp guard, fails closed). Withheld when the engine is not the container. Users are kept apart by slot: each run executes as its slot's own Unix user, in a folder only that user can open, and every process of that user is killed before and after the run. | `sandbox_service/`, `sandbox/engine.py`, `sandbox_service/commands.py` |
| Virtual filesystem | Agents see paths but they are database rows; nothing reaches the host disk. Deletes go to the recycle bin. | `inference/vfs.py` |
| Secrets never reach the model | Tools take `secret_ref`s, resolved after approval and scrubbed from results. `call_api` also blanks the credential from a response that echoes it, at any depth, and refuses to save a file (PDF, zip, octet-stream) whose bytes hold it as UTF-8 or UTF-16. A key inside compressed data is not seen. MCP subprocesses get an allow-listed environment. | `credentials/refs.py`, `chat/tools/apicaller.py`, `mcp_integration/client.py` |
| Secrets stay out of logs | The sanitizer scrubs a log record's arguments as well as its message, and blanks query parameters named like credentials (`key`, `token`, `appid`, `api_key`, `sig`...) wherever a URL appears. httpx and httpcore log at WARNING, so no request URL is logged at INFO. | `core/safety/security.py::SensitiveDataFilter`, `workflow_backend/settings/base.py` (LOGGING) |
| API card kill switch | A connection built from an API card is called only while the card's `MCPServer` row is enabled; a missing row refuses too. | `chat/tools/apicaller.py::_card_refusal` |
| Sandboxed rendering | HTML artifacts and published pages render in iframes without same-origin access, under a no-network CSP. File responses carry `CSP: sandbox`. | frontend `HtmlArtifact`, `/p/:slug` |
| HTML files in the preview pane: scripts are opt-in, owner only | An HTML file opens with an empty `sandbox` and a CSP that blocks all network. Its owner (`is_owner`, computed server-side; a file shared to someone else is never theirs) may press "Run scripts", which sets `sandbox="allow-scripts"` under a CSP that allows inline script and still no network. Never `allow-same-origin`, so the page has no access to our cookies or storage. The choice is not remembered between opens. A missing request context fails closed (`is_owner` false). | frontend `components/files/FilePreview.tsx::HtmlFrame`, `inference/serializers.py::DocumentSerializer.get_is_owner` |
| App-wide CSP | `connect-src 'self'` refuses fetch/XHR/WebSocket to other hosts; no remote scripts; `object-src 'none'`; `frame-ancestors 'none'`. `script-src` keeps `'unsafe-inline'` because artifacts run inline scripts in `srcdoc` frames; removing it needs artifacts on a separate origin. | `better-n8n-frontend/nginx.conf` |

### Layer 5 — Limits and the kill switch

| Control | Code |
|---|---|
| Spend cap per agent (`null` = unlimited, `0` = no spend), enforced on the recorded number before the run and again before every model call; a watched run pauses to ask to raise it, an unwatched run stops. A failed ledger write is parked on the run, not dropped | `agents/spend.py`, `check_guardrails`, `chat/turn/agent.py::_spend_gate`, `agents/agent/spend_cap.py`, `logs/costs.py` |
| Iteration cap, wall-clock limit, graceful last answer | `TurnContext.max_iterations`, `agents/budget.py` |
| Delegation depth, budget split up front, result-size caps | `agents/agent/orchestrator.py` |
| Tool output bounded; the rest archived, not silently cut | `chat/tools/tool_output.py` |
| Team solutions: automatic saves and imports capped per person per day, because each is paid model calls. A cache failure refuses the save. | `solutions/capture.py`, `solutions/importer.py` |
| Outbound messages: per run, per recipient, **and a daily cap per account across all channels** | `chat/tools/talk.py`, `core/safety/outbound.py` |
| API throttling by tier | `core/http/throttling.py` |
| **Storage quota per account** (bytes by tier and file count), checked at every door bytes come in by. A full account gets a refusal that tells a model to stop, not retry. | `inference/quota.py` |
| Uploads: one size/executable/zip-bomb check for the library and chat attachments, an upload throttle, avatars limited to small real images, a cap on files per chat | `inference/utils.py::validate_file_upload`, `core/http/throttling.py::UploadThrottle` |
| Indexing runs a fixed number of documents at once | `inference/indexing.py` |
| A ChatGPT plan pays only for runs a person started: schedules, missions and evals are refused | `llm/chatgpt_plan.py::REFUSED_CALLERS`, `agents/config.py` |
| OpenCode free models: one install, one shared daily free bucket (no pooling or rotation), a per-account daily request cap, the server's own tools denied by ruleset, and effort/privacy varying per model — several free models retain requests or may train on them, stated on each seeded row | `OPENCODE_FREE_ENABLED` (off in deployment), `llm/opencode_free.py`, `llm/handlers/opencode_server.py`, `populate_models.py` (`opencode` block) |
| **Pause everything** (account-wide), cancel a run, stop a worker | `UserProfile.paused_until`, `cancel_agent_run`, `stop_task` |

#### Send window (undo plan D12–D14)

A message or email sent while a person is watching waits `OUTBOUND_HOLD_SECONDS` (20) so they can cancel it. Once sent, nothing can be unsent, so this is the last chance to catch a mistake.

| Rule | Code |
|---|---|
| Only attended sends wait. A chat turn, a run a person started, and a worker started from either (the attendedness is passed down and stamped on the run, so a resume keeps it) are attended. Schedules, triggers, missions, their workers and evals send at once | `messaging/holds.py::should_hold`, `agents/grants.py::is_attended`, `chat/tools/agents.py::delegator_attended` |
| A hold is cancelled at delivery if the account is paused, its run was cancelled, or Stop was pressed (at or after it was queued) in the chat it came from or in the chat its worker worked for. The stop is kept on the chat (`ChatSession.stopped_at`), so a new turn on the same chat, the registry forgetting the turn, or a restart cannot lose it. "Queued" is when the send tool began (`PendingSend.queued_at`, stamped at the tool's entry), not when its row landed — a stop pressed while the insert was in flight still cancels — and the check runs again after the claim, before anything goes out | `messaging/holds.py::_stop_reason`, `deliver`, `create`; `chat/tools/talk.py::message_send`, `chat/tools/google/gmail.py::gmail_send_message` |
| Stopping a chat also stops the runs it delegated. Each live or approval-paused run with that chat is stopped through the same door the Run view's stop uses (`cancel_agent_run`, with the detached-worker fallback), so a detached worker does not keep running — or spending — after Stop. A worker that refuses both doors is logged, never allowed to fail the stop | `chat/views.py::stop_message_stream`, `_stop_delegated_runs` |
| `run_agent` starts a `chat` worker only for a watched delegator. From a schedule, trigger or mission it starts an `orchestrator` worker, which needs `allow_unattended` and meets the recipient allowlist and the disclosure | `chat/tools/agents.py::worker_caller` |
| Evals may send for real only to recipients on `EVAL_SEND_ALLOWLIST` (empty by default, so none), every to/cc/bcc address included; an email reply with no named `to` is refused. What an eval sends always carries the AI disclosure, even under `OUTBOUND_AI_DISCLOSURE=never`. Eval worlds use simulators and never reach a real send | `core/safety/outbound.py::eval_refusal`, `disclose` |
| Calendar invites are sends when they email attendees (`send_updates` other than `none`): they meet the content/daily-cap floor, the eval allowlist, and — while a person is watching — the send window, so an invite can be cancelled before it leaves. An update, cancellation or RSVP whose recipients the args do not name is refused to an eval; an event with no attendees, or updates off, notifies nobody and goes at once. The generic API caller is not a send (it has no recipient to check, and its writes already pass scope, egress and approval), but an eval may not write through it at all: a write could reach a real messaging API behind inaccessible recipients | `chat/tools/google/calendar.py`, `messaging/holds.py::_send`, `chat/tools/apicaller.py::call_api` |
| A held send is claimed by one conditional `UPDATE`. Cancel, Send now, the timer and the sweep cannot send it twice | `messaging/holds.py::deliver`, `cancel`, `send_now` |
| A send interrupted mid-delivery is never retried. Stuck in `sending` for 5 minutes, it becomes `unknown`, and the user is told it may or may not have gone out | `messaging/holds.py::sweep` |
| A held WhatsApp or SMS message is billed when it is delivered, so a cancelled one costs nothing | `chat/tools/talk.py::record_held_cost` |
| A cancelled hold still counts toward the daily cap, which is the conservative choice | `core/safety/outbound.py` |
| The user can list, cancel and send-now only their own holds. A foreign id and an unknown id get the same 404 | `messaging/views.py` (`hold_*`) |

#### Undo changes (undo plan D1–D3, D8, D16–D18)

What an agent changed can be put back from the chat answer or the run page. An undo must never cost the user work they did since, so it skips rather than overwrites.

| Rule | Code |
|---|---|
| Every tool call is bound to its owner (the user's chat message, or the run), or explicitly to none, so an inline child never records into its parent's list | `chat/turn/agent.py::_dispatch_one`, `logs/changes.py::bind` |
| File changes are recorded in the agent's own file door, never in the shared save code that also renders a user's pending draft | `inference/vfs.py`, `inference/versions.py::snapshot` |
| A target changed since the run (by the user or another run) is skipped with a plain note, never overwritten; there is no force option | `logs/undo.py` (`_revert_document`, `_revert_folder`) |
| A revert is refused while the run, or any worker it started, is still live, and two presses cannot both run (one conditional update; a lock older than 10 minutes, left by a dead process, can be taken over) | `logs/undo.py::revert`, `live_reason` |
| What we cannot undo (a sent email, an outside tool) is still listed, as "can't be undone from here", instead of vanishing | `chat/turn/agent.py::_journal_untracked` |
| Only the owner can see or revert a change set; a foreign id and an unknown id get the same 404 | `logs/views.py` (`change_set_*`) |

### Layer 6 — Content and the law

| Control | What it does | Code |
|---|---|---|
| Content policy | The platform's floor for three categories where **we** carry the legal duty: sexual content involving minors, sexual deepfakes of real people, mass-casualty (CBRN) weapon instructions. Runs on chat and agent requests, image prompts, outbound messages and published pages. Deterministic, disguise-aware, logged by category, never quotes the request back. | `core/safety/content_policy.py` |
| Model moderation | A second opinion on image prompts and published pages, and on third-party text in `auto`/`full` turns: tool results, search seeds and uploads (the injection check, Layer 3). Not on chat messages. `openai/gpt-oss-safeguard-20b` classifies against our own three-category policy. Can only refuse more; fails open; verdicts cached 10 min. `CONTENT_MODERATION_MODEL` blank = off. | `core/safety/moderation.py` |
| AI labels on images | Every generated image gets a visible "AI-generated" tag and metadata. | `core/safety/labels.py` |
| AI notices | Published pages say they may be AI-generated; unreviewed messages end with "Sent by an AI assistant on behalf of the account owner." | `PublishedPageView.tsx`, `outbound.disclose` |
| Team search log | Searches in a team are logged, scrubbed and cut to 300 chars; insights show counts only, curators only, never who searched; rows deleted after 90 days. Personal searches not logged. | `solutions/search.py`, `solutions/insights.py`, `solutions/stale.py` |
| No CAPTCHA bypass | Browser steps may not touch a CAPTCHA; a person solves it through `ask_user`. | `chat/tools/browser.py` |
| Browser pictures are owner-only and short-lived | Every browser call keeps the last picture of the page in the cache, not on disk, under the owner's id, for `BROWSER_FRAME_TTL_SECONDS` (default 1 hour). Another user's id, a made-up id and an expired id all get the same 404. A picture is saved to the user's files only when the call asks (`screenshot: true`). A picture over 600 KB is not kept. | `browsing/frames.py`, `browsing/views.py` |
| Browser views carry no typed text | `browser_view` lists `action`, `selector` and `ok` only. Step results and the element list pass through `clean_steps` and `clean_elements`, which drop every other key, so a typed value, a `fill_secret` value or an input's `value` never reaches a result, an event or the element list. | `browsing/engine.py`, `chat/tools/browser.py::_view_steps` |
| Browser steps stay data, and navigation is checked | No step runs model-written JavaScript: `navigate`, `back`, `hover`, `check` and `uncheck` are fixed verbs in the one fixed script. `navigate` is checked like a start URL: the agent's `browserDomains` first (empty means no navigation), then `core.safety.net`. `browser_act` stays `sensitive` and `irreversible`, and `looks_submitting` still reads only `click` and `press` steps. | `browsing/engine.py` (`ACTIONS`, `check_steps`), `chat/tools/browser.py` |
| Link preview is read only and limited | `POST /api/browser/preview/` opens a link with no steps, checks the address before anything is sent, is throttled at 20 an hour per user, records one browser minute on the ledger, and keeps its picture owner-only. | `browsing/views.py::browser_preview`, `workflow_backend/settings/base.py` (`browser_preview`) |
| Retention | After 180 days a finished run's reasoning and tool payloads are cleared; the run record stays. Runs daily. | `logs/retention.py`, `agents/scheduler.py` |
| Audit trail | Every run records turns (with reasoning), every tool call, every approval and who decided, and the exact agent configuration it ran under. | `logs/models.py`, `logs/revisions.py` |

### Layer 7 — Accounts, sign-in and addresses (2026-12-12)

| Control | What it does | Code |
|---|---|---|
| Sign-out ends the session on the server | `POST /api/auth/logout/` blacklists the refresh token; "Sign out everywhere" (`/api/auth/logout-all/`) bumps the revocation cutoff and blacklists every outstanding refresh token. Web and mobile clear local tokens even when the call fails. | `core/account_views.py`, `core/auth/revocation.py` |
| API keys outlive sign-out and password reset | Decision of the owner, 2026-12-12. Sign-out and reset do not revoke API keys; a key is revoked one by one. Stated here so it is not mistaken for a gap. | `core/tests/test_sign_out_and_verification.py` |
| Unproven addresses are held back | Signup emails a signed link (48 h). Until it is opened, the account can sign in and chat, but sending (every channel, Gmail and Calendar, via the one `outbound.check` floor), publishing at link or public, sharing a knowledge base with an organisation and inviting members are refused with "Verify your email address before you …". | `core/email_verification.py`, `core/safety/outbound.py`, `inference/pages.py` |
| Existing accounts are not locked out | Migration 0020 marks every account that existed before the gate as verified. The S1 proof (`email_verified_at`) is not backfilled, so the Google-link guard still applies to them. | `core/migrations/0020_userprofile_email_verified.py` |
| A taken address is not revealed | Signup answers a taken address exactly as a free one ("Check your email to continue.", no tokens) and emails the owner of the address that someone tried it. An email change to a taken address answers the same way and notifies its owner. The username clash that the email causes is masked. | `core/views.py` (`UserRegistrationView`, `EmailChangeRequestView`) |
| Sign-in is limited per account too | After 10 failed sign-ins for one email in 15 minutes, that email is refused for the window, even with the right password, with the same answer a wrong password gets. A cache outage fails open. The known trade-off: anyone can lock a known address for 15 minutes. | `core/auth/login_lock.py`, `core/views.py` (`CustomTokenObtainPairView`) |

Residual risk: a verification link opened by the person it was sent to, for an
account somebody else created with their address, verifies that account. The
mail says "if you did not sign up, do not open it"; nothing else stops it.

## 3. Credential storage

- **Encryption at rest.** All credential data is encrypted with Fernet
  (`cryptography.fernet`: AES-128 in CBC mode with an HMAC). `CREDENTIAL_ENCRYPTION_KEY` lives in
  `.env`, never in source control. Binary fields hold the ciphertext to
  avoid encoding issues.
- **Ownership.** Every `Credential` has a mandatory `User` FK; queries
  filter by `user=request.user`. A resolver that throws is reported as
  `{ok: false, errors: [...]}`, a dry run writes nothing.
- **OAuth lifecycle.** `get_valid_access_token()` detects expired tokens and
  refreshes from the provider before the call. Atomic via `select_for_update`
  so concurrent runs cannot double-refresh.
- **Audit.** `CredentialAuditLog` records access (decrypt for a run) and
  updates (user change or auto-refresh) with user, timestamp, IP and the
  workflow that triggered it.

## 4. Measured against

### OWASP Top 10 for Agentic Applications (2026)

| Risk | Main controls | Status |
|---|---|---|
| ASI01 Goal hijack | Sanitizer, taint flag, approvals, URL provenance | Covered; injection can still *change the answer*, not act unapproved |
| ASI02 Tool misuse | Grants, scopes, effects, autonomy ladder | Covered |
| ASI03 Identity & privilege abuse | Per-user credentials, secret refs, scoped connectors, JWT revocation | Covered |
| ASI04 Supply chain | MCP tool pinning, stdio off in production, allow-listed env, no user-added MCP servers (curated catalogue only) | Covered (TOFU: day-one server is trusted) |
| ASI05 Code execution | Sandbox container | Covered |
| ASI06 Memory poisoning | Memory guard, taint flag, solution library guard | Covered for user memory and the org solution library |
| ASI07 Inter-agent comms | Workers run in-process; a worker's output is a tool result, so the taint flag applies | Covered by design |
| ASI08 Cascading failures | Depth, budget split, caps, recovery sweep | Covered |
| ASI09 Human trust exploitation | Plain-language cards, no "always" for worker requests, amber Auto | Partly: approval fatigue is a human limit |
| ASI10 Rogue agents | Kill switch, audit trail, revisions, spend caps | Covered |

### Laws and rules

| Rule | How it is met | Status |
|---|---|---|
| India IT Act s.67B, POCSO | Content policy on every generation path | ✅ |
| India IT Rules (in force Feb 2026) | Content policy; visible + metadata AI labels | ✅ no C2PA manifest |
| India DPDP Act 2023 + Rules 2025 (duties from May 2027) | Encryption, access control, retention sweep | 🟡 consent notice, self-service export/delete, breach runbook to do |
| TRAI commercial-communication (Sept 2026) | Recipient allowlists for unattended runs, per-run and daily caps, AI disclosure | 🟡 no voice calls; marketing consent is the user's duty |
| EU AI Act Art. 50 (Aug 2026) | Page notice, outbound disclosure, image metadata | ✅ for content we generate |
| EU AI Act Art. 12/26 (high-risk) | Audit trail; retention floor 180 days | ✅ |
| Anti-circumvention / site terms | CAPTCHA rule, domain-scoped browser acting | 🟡 no robots.txt or paywall check |

## 5. Known gaps and residual risk

Stated plainly, so nobody reads this as "solved":

1. **The user's own chat message gets only the pattern check.** Third-party
   text in a chat turn (tool results, `/search` and `/research` results,
   uploads) gets the model check in `auto` and `full`. `ask` and `review` never
   ask, because they stop before anything irreversible. Image prompts and
   published pages also get the model check. The model check fails open, so a
   moderation outage falls back to patterns.
2. **Chat holds two legs of the trifecta** (it reads the user's data and the
   web). The third (sending) is closed by URL provenance and chat having no
   send tools, but a few bits can leak via a short composed URL or which
   link the model follows.
3. **Tool pinning trusts on first use.** A server malicious from the start
   with a plain-looking description is trusted until it changes.
4. **Approval fatigue.** A person who clicks Approve on everything defeats
   layer 2.
5. **No C2PA manifest** on images; labels can be cropped or stripped.
6. **DPDP readiness** (before May 2027): consent notice, self-service export
   and delete, breach-notification runbook.
7. **Robots.txt and paywalls** are not checked by the read tools.
8. **A wrong solution can spread in an org.** An honest mistake saved as a
   fix is offered to colleagues until flagged. Ranking demotes failures;
   owners/admins/curators can retract.
9. **Uploads the checks cannot fully read.** Raw PDFs and office files sent as
   file blocks are scanned through their extracted text in every mode
   (2026-11-24). A scanned PDF's pages are read from their pictures at upload
   by a vision model (`inference/ocr.py`, 2026-12-09), so their words are
   scanned too. Where the text is not the whole file (a PDF past 100 pages, a
   workbook past its row cap, text past the stored cap, a failed reader, or a
   scanned page left unread: past 20 scanned pages, the day's page allowance,
   a failed or slow call, a cut reply, an image that will not decode, or
   reading switched off), the attachment is marked `scan_incomplete` and the
   turn starts tainted as `upload`, in every mode (H-181). Raw images are
   checked by a vision model in `auto`/`full` (H-178): up to eight a turn,
   cached by hash; a turn with more is tainted without a call. In `full` the
   image check now fails closed (owner's decision, 2026-12-10): a timeout,
   provider error or unreadable reply taints the turn instead of passing,
   while `auto` keeps failing open as calibrated. A page whose words are
   vector outlines is rendered (pypdfium2) and read like a scan since
   2026-12-10. What is left: in `auto` the image check still fails open; the
   page reader could be talked by the page into leaving a line out; and
   neither model's hit or accuracy rate is measured yet (paid runs).
10. **Sandbox runs share one container and one kernel.** Slots keep files,
    stdin and processes apart, but a run can read the command-line arguments
    of a `run_command` stage running in the other slot at the same moment
    (`/proc` has no `hidepid`), and a kernel exploit would cross slots. The
    step past this is gVisor or a microVM per user.

## 6. Settings

| Setting | Default | Meaning |
|---|---|---|
| `RUN_DETAIL_RETENTION_DAYS` | 180 | When a finished run's reasoning and tool payloads are cleared |
| `OUTBOUND_DAILY_CAP` | 100 | Messages an account's agents may send in 24 h |
| `OUTBOUND_HOLD_SECONDS` | 20 | How long an attended send waits so the person can cancel it. 0 = send at once |
| `OUTBOUND_HOLD_SWEEP_SECONDS` | 15 | How often the sweep delivers held sends whose timer was lost |
| `STORAGE_QUOTA_FREE_MB` / `_PRO_MB` / `_ENTERPRISE_MB` | 1024 / 10240 / 102400 | MB an account may keep by tier. 0 switches the byte quota off |
| `MAX_DOCUMENTS_PER_USER` | 10000 | Files per account, trash included |
| `INDEXING_CONCURRENCY` | 2 | Documents extracted and embedded at once, process-wide |
| `OUTBOUND_AI_DISCLOSURE` | `unattended` | `unattended` (no person reviewed it), `always`, `never`. Evals always disclose |
| `EVAL_SEND_ALLOWLIST` | empty | Recipients (exact, or `@domain`) an eval run may really message. Empty refuses every real send from an eval |
| `AUTO_REVIEWER_MODEL` / `_TIMEOUT_S` | llama-4-scout / 3 | The Auto judge; slower means "ask" |
| `INJECTION_IMAGE_PROVIDER` / `INJECTION_IMAGE_MODEL` | `openrouter` / llama-4-scout | The vision check on raw images, `auto` and `full` only. Calls OpenRouter on the platform key. A blank model turns it off |
| `SCAN_OCR_PROVIDER` / `SCAN_OCR_MODEL` | `openrouter` / llama-4-scout | Reads a scanned PDF's pages from their pictures, at chat upload and at indexing, through `llm.access`. A blank model turns it off: scanned pages stay unread and a chat upload holding them taints its turn |
| `SCAN_OCR_DAILY_PAGES` | 200 | Scanned pages read per account per day. Past it pages stay unread (and taint). 0 = no cap |
| `MCP_ALLOW_STDIO` | False in production | Local-process MCP servers |
| `MCP_CUSTOM_SERVERS_ENABLED` | False everywhere (True only in test settings) | Users adding their own MCP servers; off hides their old rows from every agent |
| `CHATGPT_PLAN_ENABLED` | False in production | Off, its routes 404 and the provider is not offered |
| `SANDBOX_ENGINE` | `service` in production | The hardened container, never the dev fallback |
| `SOLUTION_CAPTURE_DAILY_CAP` | 30 | Automatic team-solution saves per person per day. 0 = off |
| `SOLUTION_IMPORT_DAILY_CAP` | 5 | Document imports of team solutions per person per day. 0 = off |
| `SOLUTION_STALE_SWEEP_SECONDS` | 604800 (one week) | How often the "may be out of date" digest and the 90-day search-log cleanup run |

## 7. Adding a tool safely

1. Declare `effect` honestly. If unsure, `irreversible`.
2. Put it behind a **grant**, not in `ALWAYS_AVAILABLE`, unless it truly
   reads or writes nothing of the user's.
3. Do **not** add it to `CHAT_ORCHESTRATOR_EXTRA` if it writes, sends,
   publishes or spends.
4. If it fetches a URL: call `provenance.refusal_for` and the egress guard.
5. If it sends to a person: call `outbound.check` and `outbound.disclose`.
6. If it generates media: call `content_policy` first and `labels` after.
7. If it takes secrets: accept `secret_ref`, never raw values.
8. Give it a `describe` phrase so its approval card reads as a sentence.
9. Refuse with a reason the model can act on ("do not retry; tell the user").

## Tests

| Area | Tests |
|---|---|
| Sanitizer | `core/tests/test_sanitizer.py` |
| Provenance, taint, URLs | `core/tests/test_provenance.py`, `chat/tests/test_injection_defences.py` |
| Taint sticky through compaction, resume and a new turn | `chat/tests/test_taint_sticky.py` |
| Model injection check (tool results, seeds, uploads) | `chat/tests/test_injection_model_check.py` |
| Vision injection check (raw images, the per-turn cap) | `chat/tests/test_image_injection_check.py` |
| Scanned PDFs read from their pictures; unread pages taint | `inference/tests/test_scanned_pdf_ocr.py`, `chat/tests/test_scanned_uploads.py` |
| Raw documents scanned through their text; envelope tag across a resume; partly-read uploads taint | `chat/tests/test_raw_document_scan.py`, `chat/tests/test_untrusted_envelope.py`, `chat/tests/test_unscanned_uploads.py` |
| Content policy, labels, outbound | `core/tests/test_content_policy.py` |
| Memory, image prompts, CAPTCHA, publishing | `chat/tests/test_safety_guards.py` |
| MCP pinning | `mcp_integration/tests/test_tool_pins.py` |
| Org boundary, solution guards | `solutions/tests/`, `core/tests/test_orgs.py` |
| Retention | `logs/tests/test_retention.py` |
| Chat as manager | `chat/tests/test_orchestrator_scope.py` |
| Approvals, Auto | `chat/tests/test_permissions.py`, `test_auto_mode.py`, `test_auto_reviewer.py`, `test_approval_edits.py`, `agents/tests/test_autonomy.py` |
| Scopes | `agents/tests/test_connector_scope.py`, `test_delegation_scope.py`, `test_tool_permissions.py` |
| Guardrail benchmark (100% bar) | `eval/benchmarks/suites/guardrails.py`, `guard_work.py` |
