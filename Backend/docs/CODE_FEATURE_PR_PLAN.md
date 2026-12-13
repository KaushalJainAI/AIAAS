# Final Plan — Code: Repo → PR → Grouped Review → Gated Merge

**Status:** Plan only. Nothing in the repo has been modified. Schema needs the owner's explicit approval before any migration (standing rule in `CLAUDE.md`), and building starts when the owner switches out of plan mode.

**Decisions locked in:** GitHub only · AIAAS merges via API · review inside a dedicated **Code** window · built/tested against the local docker workspace · redo = new commit on the same PR · comments at group + finding + overall level · "Request fixes" auto-runs the coding agent · max 5 rounds.

---

## What exists today (verified in the repo)

- `workspaces.CodeProject` (`repo_url`, `github_secret_ref`, test/lint `commands`), per-file `CodeChange` diffs per run, `CodeLease` file locks — `Backend/workspaces/models.py`
- `shell` grant tools: `ws_list/read/search/write/edit/apply_patch/run`, `git_status/diff/commit/push`, `open_pull_request` — `Backend/agents/grants.py`, `Backend/chat/tools/code.py`
- Coding-agent roster in the gallery, HITL approvals, plan panel, ChangeSet/undo journaling
- A GitHub credential type (`slug: github`, PAT field) in the vault — `credentials/management/commands/seed_connector_credentials.py:372`

**Two blockers found:**

1. **No workspace engine.** `Backend/workspaces/engine.py` is all stubs raising `WorkspaceError`; `WORKSPACE_ENGINE` defaults to `none` (`workflow_backend/settings/base.py:450`). The `/code` page is a placeholder for exactly this reason.
2. **Broken PR creation.** `open_pull_request` (`chat/tools/code.py:525`) ignores its `title`/`body` and runs bare interactive `gh pr create`. Also, nothing yet creates a `CodeProject` from a repo link (no API/UI).

---

## Phase 0 — Docker workspace engine

Implement the stubbed door in `workspaces/engine.py` behind `WORKSPACE_ENGINE=docker`: one container per user — `ensure`, `exec`, `read`, `write`, `listdir`, `hibernate` (stop), `destroy`. Reuse the hardened patterns from `sandbox_service/`; no platform secrets inside; the GitHub token is injected into a single command's environment only, resolved through `CredentialManager` after approval.

## Phase 1 — Feature 1: repo link → plan → implement → PR

1. User submits a GitHub repo URL + feature intent → validated (`github.com` only) → cloned into the workspace → `CodeProject` row.
2. Read-only scout agent reads README, `AGENTS.md`/`CLAUDE.md`, docs, and code structure → drafts a plan: sub-features, files to touch, test commands. **User approves the plan (HITL) before any code is written.**
3. Existing coding roster implements via the `shell` tools, runs the repo's own test/lint commands, commits to a feature branch.
4. Branch pushed (token per-command), PR created via GitHub API (replacing the broken `gh` path) — still approval-gated as a sensitive tool.

## Phase 2 — Feature 2: grouped review, comments, redo loop, merge gate

1. **Grouping:** agent groups the diff by sub-feature/sub-logic (not by file). Each group carries: intent summary, linked plan item, linked doc/section it serves, and its files/hunks.
2. **Agent review per group**, checked against: stated intent · repo docs (citations required) · existing code patterns · tests · security. Findings have severity (`blocking / warning / info`), category, `file:line`, and evidence.
3. **Manual review per group:** approve / request-changes, plus comments anchored to a group, a finding, or overall. Commenting on an approved group reopens it.
4. **Redo:** "Request fixes" compiles open comments + changes-requested groups + un-overridden blocking findings into a fix brief → coding agent auto-runs on the same branch (existing spend caps and push/PR approvals apply) → tests → new commit → same PR updates → new review round. Prior rounds stay read-only; comments resolve-by-commit or stay open. Cap: 5 rounds (`max_rounds`).
5. **Merge gate — all must hold:** current round only · PR head SHA unchanged since review · every group human-approved · no open un-overridden blocking findings. Only then AIAAS calls GitHub's merge API. Branch-protection rejections are surfaced, never bypassed. Approvals from earlier rounds never carry over.

## Phase 3 — Dedicated Code window (mirroring Imagine)

One window at `/code` (replaces the placeholder; sidebar label "Code"), two tabs over the same backend — the Imagine Agent/Studio pattern:

- **Build tab:** repo-link + intent form → plan-approval card → run progress, test results, PR link.
- **Review tab:** review queue → grouped diff view (groups · diff + findings · comment threads) → Request fixes → merge-gate checklist (groups approved ✓ / blockers clear ✓ / SHA match ✓) → Merge button, enabled only when the gate passes.
- Imagine's supporting machinery, copied: sidebar entry with pending-count badge · `CodeGlobalTracker` toasts (fix finished / PR ready / review needed) · notification deep-links (`/code?feature=<id>`) · `GET /api/workspaces/capabilities/` so the page shows an honest unavailable state when no engine is configured · typed client `src/api/codeFeatures.ts` (the only backend caller, per frontend rules) · `components/code/` + `useCodeFeatures`/`useCodeReview` hooks · apps-card and SEO entries · page tests.
- Mobile parity (nav entry + read views) as a follow-up, matching Imagine's rollout shape.

---

## Schema (additive only, in `workspaces`; existing rows untouched)

| Model | Fields |
|---|---|
| `CodeFeature` | `user`, `project` FKs · `title`, `intent` · `plan` (JSON) · `status` (`planning → awaiting_approval → implementing → reviewing → ready → merged/failed`) · `branch`, `pr_number`, `pr_url`, `pr_head_sha` · `max_rounds` (default 5) · `current_round` FK · timestamps |
| `ReviewRound` | `feature` FK · `number`, `head_sha` · `status` (`collecting / fixing / awaiting_review / gated / merged / superseded`) · `agent_run` FK nullable · `summary` |
| `ReviewGroup` | `round`, `feature` FKs · `title`, `intent_summary`, `plan_ref` · `files` (JSON: paths + hunks) · `agent_summary` · `human_status` (`pending / approved / changes_requested`) · `human_note`, `reviewed_by/at` |
| `ReviewFinding` | `group` FK · `severity`, `category` (`intent/docs/patterns/security/tests`) · `path`, `line`, `message`, `evidence` · `overridden_by/at` |
| `ReviewComment` | `round` FK · `group` FK nullable · `finding` FK nullable (both null = overall) · `author`, `body` · `resolved_at/by`, `resolved_by_sha` |
| `CodeChange` | + `group` FK nullable (links existing per-file diffs into groups) |

No other existing table changes. The circular `CodeFeature.current_round` FK is added in a follow-up field operation in the same migration.

---

## Cross-cutting

- **Rules kept:** one agent-runtime door (`start_agent_run`), tools as single `@tool` declarations, approvals settled before dispatch, detached work via `background.spawn()`, GitHub token only from the encrypted vault (never logged, never in the workspace image), import-layer contracts (`.importlinter`) respected.
- **Tests:** scripted model at the wire (`llm/testing.py`) for plan/group/review agents; fake engine and fake GitHub HTTP at the `httpclient` seam — no real docker or network in CI; gate logic covered as pure tests (SHA drift, reopen-on-comment, override rules, round cap).
- **Contract & docs, same change:** regenerate `contract/openapi.json` + both `generated.ts` copies via `contract/sync_contract.py`; add route rows to `Backend/docs/API.md`; update `workspaces/README.md`; design-history entry.

## Build order & how to start

Phase 0 (engine) → Phase 1 (repo→PR) → Phase 2 (review/rounds/gate) → Phase 3 (Code window), backend + tests before UI at each phase.

**To begin:** approve the schema above explicitly, then switch out of plan mode — build Phase 0 first and verify each phase with its tests before moving on.

## Owner decisions already made (do not re-litigate without cause)

1. GitHub only for v1 (not GitLab / any-git).
2. AIAAS merges via GitHub API once the gate passes (not "merge on GitHub manually", not mark-ready-only).
3. Review surface is the AIAAS UI first (not GitHub PR comments).
4. Build/test against the local docker workspace, being aware the engine is currently a stub (Phase 0).
5. Redo = new commit on the same PR/branch (fresh PR only if the old one was closed).
6. Comments attachable at group, finding, and overall level.
7. "Request fixes" auto-runs the coding agent with the compiled brief.
8. One dedicated window at `/code` ("Code"), two tabs: Build + Review — mirroring Imagine's `/imagine` page patterns.
