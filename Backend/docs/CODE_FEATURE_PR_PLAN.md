# Code: repo → plan → pull request → grouped review → gated merge (v4)

**Status (2026-12-22).** Slice 1 is on `develop` (H-224). The schema in §4 was
**approved by the owner on 2026-12-22** and is migration
`workspaces.0005_code_feature_review`. v4 replaces the OpenCode draft (v3, commit
`6ef4d38`) after a review against the code.

## 1. What it does

1. You give AIAAS a GitHub repo and say what you want.
2. An agent reads the repo and drafts a plan. You approve it before any code is written.
3. The coding team builds it on a branch, runs the repo's tests and opens a pull request.
4. An agent groups the diff by purpose, not by file, and reviews each group.
5. You approve or comment per group. "Request fixes" sends the agent back to the same PR.
6. AIAAS merges only when the gate in §5 passes.

**Decided by the owner:** GitHub only; AIAAS merges through the GitHub API; the
review lives in AIAAS; a redo is a new commit on the same PR; comments on a
group, a finding or the whole; "Request fixes" starts the agent; at most 5
rounds; one `/code` window with Build and Review tabs.

**Defaults taken in v4** (the owner may change any of them):

| Question | Default |
|---|---|
| Where does it run? | Local and self-hosted only, until provider decision C1 in `COMPUTE_ISOLATION_PLAN.md` |
| Which token? | A fine-grained personal token, limited to the repo: contents and pull requests, read and write |
| Does "Request fixes" also approve that round's push? | Yes, to that PR's branch only, recorded as a decision |
| Who may approve, override or merge? | Only the feature's owner |
| Merge method? | Squash |

## 2. Phases

| Phase | What | Needs tables | State |
|---|---|---|---|
| 0 | Dev-only Docker workspace engine | no | Built, H-224 |
| 1a | Create a project from a URL; safe push; PR through the API | no | Built, H-224. No real push or PR yet |
| 1b | `/code` page: connect a repo, see projects | no | Next |
| 1c | GitHub reads and merge call, diff splitting, grouping check, gate logic | no | Next |
| 1d | Plan → approve → build → PR, and the Build tab | `CodeFeature` | Waiting on §4 |
| 2 | Rounds, groups, findings, comments, fix runs, merge, and the Review tab | the other five | Waiting on §4 |
| 3 | "Review ready" through the existing notifications; mobile read views | no | After 2 |

Left out on purpose: a global tracker, sidebar badges, an apps card and SEO entries.

## 3. Rules the build must keep

- **The review reads the real diff.** `CodeChange.diff` holds a label, not a diff.
  A round stores the hunks of `base_sha...head_sha`, each with a stable id.
- **No hunk is hidden.** Every hunk is in exactly one group; whatever the model
  leaves out goes to an "Ungrouped" group. Above a line cap, code groups by
  folder instead of the model, and the page says so.
- **Repo text stays untrusted.** It reaches a model only inside
  `<untrusted_data>`. The fix brief carries the owner's comments as
  instructions; findings go in only as wrapped evidence.
- **A finding must point at something real.** Its cited file and quote are
  checked at `head_sha`. If they do not match it is marked unverified, and an
  unverified finding never blocks.
- **Merge is a button, never an agent tool.**
- Every run goes through `start_agent_run`, with a named caller so the spend cap applies.

## 4. Schema (approved 2026-12-22)

Six new tables in `workspaces`. **No existing table changes and no existing row
is touched.** All run links are `SET_NULL`, so deleting a run never deletes a review.

### 4.1 `CodeFeature`: one thing you asked for

| Field | Type | Why |
|---|---|---|
| `user` | FK User, cascade | Owner |
| `project` | FK `CodeProject`, cascade | The repo |
| `title` | char 200 | |
| `intent` | text | What you asked for, word for word |
| `plan` | JSON, default `{}` | The drafted plan |
| `status` | char 20, default `planning` | `planning`, `awaiting_approval`, `implementing`, `pr_open`, `reviewing`, `fixing`, `merged`, `failed`, `cancelled` |
| `error` | char 500, blank | Why it failed |
| `base_branch` | char 120 | Merge target |
| `base_sha` | char 40, blank | Where the branch started |
| `branch` | char 200, blank | Working branch |
| `plan_run`, `build_run` | FK `logs.ExecutionLog`, null, set null | The runs behind each step |
| `plan_approved_at` | datetime, null | |
| `pr_number` | positive int, null | |
| `pr_url` | char 300, blank | |
| `max_rounds` | positive small int, default 5 | |
| `merge_attempted_at` | datetime, null | Set before calling GitHub, so a timeout is checked, never blindly retried |
| `merged_at` | datetime, null | |
| `merged_sha` | char 40, blank | |
| `created_at`, `updated_at` | datetime | |

Unique (`project`, `branch`) when `branch` is not blank. Unique (`project`) while
`status` is `implementing` or `fixing`: a project has one working folder, so two
builds at once would overwrite each other. Index (`user`, `status`).

### 4.2 `ReviewRound`: one review of one version of the PR

| Field | Type | Why |
|---|---|---|
| `feature` | FK `CodeFeature`, cascade | |
| `number` | positive small int | 1, 2, 3… |
| `base_sha`, `head_sha` | char 40 | Exactly what was reviewed |
| `status` | char 12, default `reviewing` | `reviewing`, `ready`, `failed`, `superseded` |
| `hunks` | JSON, default `[]` | The diff in pieces; refused, not cut, over the size cap |
| `fix_run`, `review_run` | FK `logs.ExecutionLog`, null, set null | The run that made this version; the run that reviewed it |
| `summary` | text, blank | |
| `created_at` | datetime | |
| `finished_at` | datetime, null | |

Unique (`feature`, `number`). Unique (`feature`) while `status` is `reviewing` or
`ready`, so only one round is current.

### 4.3 `ReviewGroup`: changes that serve one purpose

| Field | Type |
|---|---|
| `round` | FK `ReviewRound`, cascade |
| `order` | positive small int |
| `title` | char 200 |
| `intent_summary`, `agent_summary` | text, blank |
| `plan_ref` | char 120, blank |
| `hunk_ids` | JSON, default `[]` |

Unique (`round`, `order`). Its approval state is read from 4.6, not stored twice.

### 4.4 `ReviewFinding`: a problem the agent raised

| Field | Type |
|---|---|
| `group` | FK `ReviewGroup`, cascade |
| `severity` | char 10: `blocking`, `warning`, `info` |
| `category` | char 10: `intent`, `docs`, `patterns`, `security`, `tests` |
| `path` | char 500 |
| `line`, `line_end` | positive int, null |
| `hunk_id` | char 64, blank |
| `message` | text |
| `evidence` | text, blank |
| `cited_path` | char 500, blank |
| `cited_quote` | text, blank |
| `verified` | bool, default false |

### 4.5 `ReviewComment`: something you wrote

| Field | Type |
|---|---|
| `round` | FK `ReviewRound`, cascade |
| `group` | FK `ReviewGroup`, null, cascade |
| `finding` | FK `ReviewFinding`, null, cascade |
| `author` | FK User, cascade |
| `body` | text |
| `created_at` | datetime |
| `resolved_at` | datetime, null |
| `resolved_sha` | char 40, blank |

No group and no finding means the comment is about the whole PR. Check: a
comment on a finding also names its group.

### 4.6 `ReviewDecision`: who decided what, on which version

| Field | Type |
|---|---|
| `round` | FK `ReviewRound`, cascade |
| `group` | FK `ReviewGroup`, null, cascade |
| `finding` | FK `ReviewFinding`, null, cascade |
| `actor` | FK User, cascade |
| `verdict` | char 20: `approve`, `request_changes`, `reopen`, `override`, `request_fixes`, `merge` |
| `sha` | char 40 |
| `note` | text, blank |
| `created_at` | datetime |

Rows are only ever added, so the history of an approval survives a reopening.
Checks: `override` needs a finding and a note; `approve`, `request_changes` and
`reopen` need a group. Index (`round`, `group`, `created_at`).

### Changed from the v3 draft

- `CodeChange.group` dropped: those rows hold no diff.
- `CodeFeature.current_round` and `pr_head_sha` dropped: the latest round gives both.
- `reviewed_by`, `human_status` and `overridden_by` replaced by `ReviewDecision`,
  which keeps history instead of overwriting it.

## 5. The merge gate

All must hold, checked again under a row lock when Merge is pressed:

1. The round is the current one and its status is `ready`.
2. The PR is open and its head is the round's `head_sha`.
3. The latest decision on every group is `approve`. Commenting on an approved
   group adds a `reopen`.
4. No verified blocking finding is left without an `override`.
5. GitHub reports the PR `clean`. An admin token could otherwise bypass branch protection.

The merge call passes `sha=head_sha`, so GitHub refuses if the head moved in
between. After a timeout, read the PR to learn what happened; never resend blindly.

## 6. Tests

A fake engine, GitHub faked at `httpclient`, and a scripted model at the wire.
No Docker and no network in CI. The gate is a pure function with a test for each
condition above. A real end-to-end run spends money and needs the owner's go-ahead.
