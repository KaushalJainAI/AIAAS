# Conversation versions: go back, keep every version, undo what it changed

**Status:** proposed 2026-12-22. Nothing is built. The schema in §6 needs the
owner's approval before Phase 1 starts. No phase needs a paid model run.

**Progress** (update as each phase moves):

| Phase | State | Notes |
|---|---|---|
| 0 Facts and baseline | done 2026-12-22 | Baseline tests `chat/tests/test_version_baseline.py` (6 passed) pin P1/P2/P3/P4/P7/P8; P5/P6/P9 are web behaviours pinned in Phase 3. §8 re-grepped: plan broadly right, discrepancies below. `session.messages` and `messages__attachments` prefetch both respect a filtered default manager on Django 5.2 (verified in source; test in Phase 1). Attachments without a message: uploads link via `metadata.attachment_id` only (no FK); generated media have the FK; accept-side `read_attachment_text`/`ask_vision` check owner only, and uploads also stay readable by path via `/Chat/` Documents. `notes_state`: prose capped by `clean_state` (~12 KB + per-task); task/message-id lists unbounded. Local dev DB (22 sessions): max 761 B, median empty — not production, noted not measured there. Discrepancies found: (a) live-turn refusal inside `cut` would refuse the Phase 3 branch send itself — liveness stays in views, engine takes optional `path_version`; (b) `branch.message_id` = the forking user message for both kinds (assistant ids resolved server-side); (c) regenerate signal fires before preflight today — moved after insert in Phase 3; (d) `solutions/capture.py` is split per-function (load = default, `_mark_draft` = all_objects); (e) `logs/queries.py` previous-period count also needs all_objects; (f) admin changelist/inline omitted from §8 — will hide inactive rows, decision in Phase 1; (g) `kept` in delete response redefined to pinned ids; (h) history is 2 query sites ordered by (created_at,id), engine orders by id; (i) pinned rows may fall outside history window (pre-existing); (j) notes fallback + race guard must cover the rendered file, not only state; (k) `build_context_update` needs a pre-wrapped kwarg (tag minted later); (l) permanent version delete orphans ChangeSet.chat_message → D13 note loses it, documented in Phase 5. |
| 1 Schema, manager, reader audit | done 2026-12-22 | Migration `0024_conversation_versions` adds exactly §6 (parent/active/checkpoint_name, path_version, ChatNotesSnapshot). `objects` is active-only, `all_objects` unfiltered; §8 `all_objects` sites switched (tasks posted-check, logs spend/usage/prev-count, cache_stats, signals, export + `active`, solutions capture/api by-id, admin shows all). Tests `chat/tests/test_message_managers.py` + baseline: 11 passed. |
| 2 The version engine | done 2026-12-22 | `chat/turn/versions.py` (tree/linearise/versions_of/cut/switch/delete_version/delete_one in one locked transaction each; pinned + trailing uploads handled; paused questions withdrawn). Old DELETE `?rewind` now cuts, plain DELETE reparents children; attachments released only on permanent delete. Baseline tests turned round (P1/P2/P3/P7/P8); `test_versions.py` incl. 200-step random invariant: 26 passed with baseline + session-record tests. |
| 3 Edit and retry make versions | not started | |
| 4 Notes and model context follow the version | not started | |
| 5 Version switcher (API + web) | not started | |
| 6 Go back and undo several messages' changes (backend) | not started | |
| 7 Go-back dialog, timeline, save points (web) | not started | |
| 8 Compare | not started | |
| 9 Continue in a new chat | not started | |
| 10 Phone app | not started | |
| 11 Docs, flow test, rollout | not started | |

**How to run this plan.** One phase at a time, one branch per phase, tests for
that phase only. Read §1–§7 before any phase. When the plan and the code
disagree, the code wins: stop, write what you found in the Progress table, fix
the plan, then go on. Paths are from `Backend/` unless they start with
`better-n8n-frontend/` or `mobile-native/`. Line numbers are from 2026-12-22.

---

## 1. What we want

The owner asked for "a version control system for conversation", with changes
tracked and as reversible as possible. In plain terms:

1. **Nothing you said or received is lost.** Edit or retry a message and the
   old version stays. Arrows (`‹ 2/3 ›`) move between versions.
2. **Go back to any point.** Pick a message and go back to just before it. You
   can also put back the files, memory and agent settings changed since then.
3. **See the history.** One timeline: your messages, their versions, what each
   one changed, and points you named.
4. **Compare.** See the difference between two versions of an answer, and
   between a file before and after a message.
5. **Continue in a new chat** from any point, leaving the original alone.

**What we do not promise:**

- A sent email, a calendar invite, a Notion edit or any connector write cannot
  be taken back. The list says so, as undo does today.
- Money spent stays spent, and stays counted.
- Moving between versions never changes files by itself (D4).
- Nobody else can edit the conversation. This is one person's history, not
  shared editing.

## 2. What exists today (read from the code 2026-12-22)

| Piece | Where | What it does |
|---|---|---|
| Transcript | `chat/models.py::ChatMessage` | A flat list per `ChatSession`, ordered by `created_at`. No parent, no version |
| Retry, Edit, Take back | `StandaloneChat.tsx::handleRewriteMessage`, `handleEditMessage`, `handleRewindAfterMessage` | Each calls `DELETE .../messages/{id}/?rewind=true`, then sends again or puts the text in the box |
| Rewind | `chat/views.py::delete_message` | **Hard-deletes** the message and all after it, with their attachments (`attachments.release_attachment`). Keeps session records (H-187) |
| Session records | `ChatMessage.RECORD_KEY` | A failed or stopped reply, or an agent's late result. Never deleted |
| Undo | `logs.ChangeSet` / `Change`, `logs/changes.py`, `logs/undo.py` | One set per user message or agent run. Puts back files, folders, memory and agent settings, one set at a time. Skips anything changed since |
| File history | `inference/versions.py`, `DocumentVersion.change_set_id` | 25 versions per file, 25 MB limit |
| Model history | `chat/turn/history.py::load_history_sync` | Reads `ChatMessage` rows, picked with help from the notes |
| Conversation notes | `ChatSession.notes_state` + `/Chat/Conversations/*.md` | Tasks with message ids, facts, decisions, and `through` (the last filed id) |
| Graph checkpoints | `chat/turn/checkpoints.py` | Hold **one turn only**: the pipeline passes `fresh_transcript=True`, earlier turns come from `history` |

The last row makes this plan much smaller. LangGraph checkpoints are not the
conversation's history, so versions need nothing from them. Only a *paused*
turn depends on its checkpoint (D8).

### 2a. What goes wrong today

These follow from the code above. Phase 0 proves each with a test.

| # | Problem | Cause | Fixed in |
|---|---|---|---|
| P1 | A retry destroys the old answer for good, even if the new one is worse | Rewind is a hard delete | 3 |
| P2 | After a retry you can no longer undo what the first attempt did from the chat. Its files stay changed | `ChangeSet.chat_message` is `SET_NULL`, and the "Undo changes" button hangs on the deleted reply | 2, 6 |
| P3 | Usage and Insights **go down** after a retry, though the money was spent | `logs/queries.py::_chat_spend` and `_usage_gather` sum `ChatMessage.cost_usd`, and the row is gone | 1, 2 |
| P4 | The model still "remembers" things you took back | A rewind never touches `notes_state`, so facts, decisions and the summary survive | 4 |
| P5 | Clicking Edit removes everything after the message at once, before you send. Close the tab and it is gone | `handleEditMessage` deletes first | 3 |
| P6 | Retry drops the slash command (part of C14) | It re-sends only `userMsg.content` | 3 |
| P7 | A thumbs-down and its comment vanish on retry | `Feedback.chat_message` and the signal row's `chat_message` are `CASCADE` | 2 |
| P8 | A file uploaded for the *next* question is deleted, bytes included, by a retry of the last one | Its marker row is in the deleted range | 2 |
| P9 | The "regenerate" quality signal is never recorded from the web | The server accepts `regenerate_of`; no caller in the web app sets `regenerateOf` | 3 |

## 3. Words used here

- **Version**: one alternative of a user message and everything that followed
  it. Editing or retrying makes a new version.
- **Path**: the messages from the start to the end of the version you are
  looking at. The model sees the path and nothing else.
- **Active**: a message on the current path. All others are kept, not shown.
- **Fork point**: where two versions split.
- **Go back**: end the current path at an earlier point. What followed becomes
  an inactive version.
- **Undo**: put back files, memory or settings. Separate from going back.
- **Save point**: a message the user gave a name to.
- **Pinned record**: an agent's late result. Always active, on no version (D6).

## 4. How it works

Each message knows its parent, so the messages form a tree. A flag marks which
ones are on the current path.

```mermaid
flowchart LR
  Q1[Q1] --> A1[A1] --> Q2["Q2 (inactive)"] --> A2["A2 (inactive)"]
  A1 --> Q2b["Q2 edited"] --> A2b[A2'] --> Q3[Q3] --> A3[A3]
```

The path here is Q1, A1, Q2 edited, A2', Q3, A3. Beside "Q2 edited" the screen
shows `‹ 2/2 ›`. Pressing `‹` makes Q2 and A2 active and the other four
inactive. No row is created or deleted.

**The rule everything relies on: on any path, a child has a higher id than its
parent.** A message is always created after the one it follows. So the active
rows in id order *are* the current path, and existing code that sorts or
compares by id keeps working once it sees active rows only.

## 5. Decisions

Do not change one without writing the new reason here.

**D1. A parent link plus an `active` flag, not a table of branches.**
*Why:* a branch table makes every reader join to learn what is current. With a
flag, the current conversation is one plain filter. The parent link is needed
only to build the switcher and to switch.

**D2. `ChatMessage.objects` returns active rows only. `all_objects` returns
all.** This is the `deleted_at` / `LiveManager` pattern; never set
`base_manager_name`. *Why:* about 40 places read this table. If inactive rows
were visible by default, each one we missed would feed abandoned text to the
model. This way a missed reader is wrong in the safe direction. The few that
need every row (money, export, versions) say so (§8).

**D3. Every edit or retry creates a new user message**, even when the text is
the same. *Why:* a change set belongs to the *user* message (UNDO_PLAN D6). Two
answers sharing one user message would mix up their changes.

**D4. Switching versions never touches files.** Only "Go back" with the undo
box ticked does, after showing the list. *Why:* looking at an old answer must
be free of consequences. Redo does not exist (UNDO_PLAN D10), so a switch that
undid work could not put it back.

**D5. Undo keeps its rule: never overwrite newer work.** Undoing five messages
uses the same per-item check as undoing one, and lists what it skipped. There
is no "force".

**D6. Agent results that arrive late are pinned; failed and stopped replies
belong to their version.** A message with `metadata.delegated_run` stays active
on every version. *Why:* delegated work always reports back (H-185, H-187), and
a result must not land somewhere hidden. A failed reply is that version's
answer: it stays reachable with the arrows, which meets H-187's "never deleted"
better than leaving it on screen above the retry. **This changes what H-187
shows after a retry**, so the new design-history entry must say so.

**D7. No going back or switching while the chat is answering.** 409
`turn_in_progress`, as sending does today. *Why:* the running turn's answer
would land on the wrong version.

**D8. Leaving a paused turn withdraws its question.** The dialog says so. The
old message loses `paused_thread_id` and `pending_pause` and gains
`pause_withdrawn: true`; its card reads "Not answered: you moved to another
version". *Why:* the chat has one checkpoint thread (its session id). The next
turn overwrites it, so a card left clickable would approve a call that is gone.

**D9. Two tabs cannot fight.** `ChatSession.path_version` goes up on every path
change. Each change sends the number it saw; a mismatch is 409 `path_changed`,
and the client reloads the chat. *Why:* same idea as the etag on files and
`updated_at` on agents (A1).

**D10. Versions are kept as long as the chat.** No automatic deletion. The user
can delete a version for good. *Why:* "no lost work". See Q1.

**D11. Real deletion stays possible, and is a separate, clearly named action.**
*Why:* someone who pasted a password needs it gone. "Take back" used to do that
and no longer will, so its text must not claim it.

**D12. Only the person can go back, switch or delete versions.** There is no
model tool for it. *Why:* chat holds read tools only, and text injected into a
page must not be able to hide what the user said.

**D13. The model is told about changes that outlived their message.** If you go
back without undoing, the files still hold those edits, but no message on the
path mentions them. One trailing note lists them (§9). *Why:* otherwise the
model would claim a file does not exist when it does.

**D14. Guest chat gets none of this.** It has no saved files and no change log.

## 6. Schema — needs the owner's approval

One migration in `chat` (the next free number; `0024` on 2026-12-22). Nothing
is removed or renamed.

**`chat.ChatMessage`**

| Field | Exact definition | Existing rows |
|---|---|---|
| `parent` | `ForeignKey('self', null=True, blank=True, on_delete=SET_NULL, related_name='+')`, with Django's usual index | `NULL`. Filled in per chat, the first time that chat gets a second version |
| `active` | `BooleanField(default=True, db_default=True)` | `true` |
| `checkpoint_name` | `CharField(max_length=80, blank=True, default='', db_default='')` | empty |

**`chat.ChatSession`**

| Field | Exact definition | Existing rows |
|---|---|---|
| `path_version` | `PositiveIntegerField(default=0, db_default=0)` | `0` |

**New table `chat.ChatNotesSnapshot`** — the notes as they stood after a turn

| Field | Exact definition |
|---|---|
| `session` | `ForeignKey(ChatSession, on_delete=CASCADE, related_name='notes_snapshots')` |
| `through_message` | `ForeignKey(ChatMessage, on_delete=CASCADE, related_name='+')` |
| `state` | `JSONField(default=dict)` |
| `created_at` | `DateTimeField(auto_now_add=True)` |
| constraint | unique on (`session`, `through_message`) |

**Effect on production:** no existing row changes meaning, and every chat looks
the same after the migration. The new columns have constant defaults, which
PostgreSQL adds without rewriting the table. Building the `parent` index holds
a short write lock. There is no data migration.

**Why `db_default`:** if we roll the code back, the old code inserts rows
without these columns, and the database fills them in.

**Rolling back has one visible effect.** Old code ignores `active`, so a chat
that already has versions would show them all, one after another. No data is
lost. Prefer a forward fix once people have used versions.

## 7. The engine: `chat/turn/versions.py`

One module owns the tree. No other code writes `parent`, `active` or
`path_version`; a test greps for it.

| Function | What it does |
|---|---|
| `tree(session)` | Loads `id, parent_id, role, active` and the two metadata flags it needs, in one query. Fills missing parents **in memory** |
| `linearise(session)` | The same fill, **saved**. Runs inside the lock, before any change |
| `versions_of(tree, id)` | The alternatives at a fork, oldest first |
| `cut(session, at_id, *, keep_at, path_version)` | Makes messages from this point inactive. Returns the ids it cut |
| `switch(session, to_id, path_version)` | Makes the path through `to_id` the current one |
| `delete_version(session, id)` | Permanently deletes an inactive version and everything under it |

**Filling parents.** Take the active, unpinned rows in id order. Any row but
the first that has no parent gets the row before it. This is why existing chats
need no data migration, and why the eight or so places that create messages
need no change: a new row is always the next one on the current path.

**Every change follows the same steps, in one transaction:**

1. Lock the session row (`select_for_update`).
2. Refuse if a turn is live (D7) or `path_version` differs (D9).
3. `linearise`.
4. Set the flags with at most two `UPDATE`s.
5. Withdraw a paused question that is leaving the path (D8).
6. Add one to `path_version`.

**Which rows are cut.** The path from the chosen message on, except pinned
records (D6) and **unsent uploads**: marker rows after the last user or
assistant message belong to the next question. They stay active and their
parent becomes the new end of the path. This fixes P8.

**Where a switch lands.** The path is `to_id`, its ancestors, then the newest
child at each step down to an end.

**Which messages are versions of each other.** User messages whose nearest
ancestor that is *not an upload marker* is the same. Comparing raw parents
fails when a kept upload sits between the fork and the new message.

**Known limit.** "Is a turn live" reads the in-process registry
(`chat/turn/runs.py`), as sending does. With several web processes this check
would need a shared lock. Production runs one (`Dockerfile` starts a single
daphne).

## 8. Every reader of messages

Phase 1 goes through this table. "Default" means no code change, because
`objects` is active-only; it still needs a test where one is named.

| Reader | Wants | Action |
|---|---|---|
| `chat/turn/history.py` (3 queries), `chat/turn/context_view.py` (transcript parts) | current path | default + test |
| `chat/turn/pipeline.py` (`alast()` for approvals, pauses, interrupted replies) | current path | default + test |
| `chat/turn/runs.py` interrupted sweep | current path | default + test: an inactive unanswered question is not "interrupted" |
| `chat/turn/session_notes.py` (new messages, `open_task`) | current path | default |
| `chat/tools/conversation.py` search and full text | current path | default + test: abandoned text is not found, and a full-text request for its id says not found |
| `chat/serializers.py`, `messages__attachments` prefetch | current path | default. Check that the prefetch uses the default manager |
| `chat/commands/library.py`, `chat/commands/agents.py`, `solutions/capture.py` | current path | default |
| `chat/tools/tasks.py::post_run_result` "already posted?" check | everything | `all_objects`, so a result is never posted twice |
| `logs/queries.py` spend, usage, message counts; `chat/turn/context_view.py::cache_stats` | everything | `all_objects`: money spent on an abandoned version was still spent (P3) |
| `logs/queries.py` feedback write | current path | default |
| `logs/signals_api.py` | everything | `all_objects`: the regenerate signal names the *old* message |
| `logs/activity.py` recent chats | current path | default |
| `core/account_views.py` data export | everything | `all_objects`, and export `active` |
| `chat/views.py` message routes | per route | §10 |
| `solutions/api.py`, `solutions/capture.py` updates by id | everything | `all_objects`: a citation or a finished capture may name an abandoned message |
| `chat/guest/*`, `scripts/*` | unchanged | default |

**Reads that do not go through `ChatMessage`** and could still reach abandoned
content:

- **Attachments** opened by id (`read_attachment_text` and similar): offer and
  accept only attachments whose marker message is active. Check attachments
  with no marker, such as generated media.
- **Vision transcripts** (`VisionExchange`) are keyed by attachment, so an
  image attached before the fork carries questions asked on an abandoned
  version. Accept this: they are facts about the same image. Note it in code.
- **Spilled tool output** (`ToolOutput`) is reached only by an id the model
  saw. Nothing to do; it expires.
- **Captured solutions, saved memory and files** are side effects. Undo covers
  the last two (§11). A captured solution stays.

A test lists the files allowed to use `ChatMessage.all_objects`, so a new use
has to be a decision.

## 9. What the model knows after a change of version

**History.** Correct once readers see active rows only. The prompt cache is
kept up to the fork, because everything before it is unchanged.

**Notes (P4).** Today facts learnt on an abandoned version stay in the notes.

- After each notes update, save a `ChatNotesSnapshot` for the last filed
  message. Keep the newest 50 per chat (`CHAT_NOTES_SNAPSHOTS_KEPT` in
  `thresholds.py`).
- On a path change, load the newest snapshot whose message is on the new path.
- With none (older chats, pruned ones), clean the current notes: drop message
  ids not on the path, drop tasks left with none, clear `summary`, `decisions`
  and `open_questions`, and set `through` so the remaining messages are filed
  again at the next update.
- A person's edits to the notes file win. Call `absorb_file` first and keep the
  Notes section if the file text differs from what we last rendered.
- **Race:** a notes update runs in the background and could finish after a
  switch, writing the old version's facts back. `_load` reads `path_version`,
  and the write is conditional on it being the same. If it moved, drop the
  result and schedule again.

**Changes that outlived their message (D13).** `prompts.build_context_update`
gains one block, only when `path_version > 0` and there is something to say:

> The user went back to an earlier point in this conversation. These changes
> came from messages that are no longer part of it, and were not undone: …

- Source: change sets whose user message is inactive, with revertible changes
  that have no `reverted` outcome.
- At most 10 labels, then "and N more".
- Labels contain file names, which a third party can choose, so the list goes
  inside `provenance.wrap_untrusted`.
- It rides in the trailing message, never the system prompt, which stays
  session-stable.

**Poisoned content.** Taint is tracked per turn
(`AgentState.taint`, gap C11). A poisoned
page read on an abandoned version is not on the path, so it is not replayed.
The surviving-changes note is the only text that crosses over, hence the
envelope.

## 10. API

All routes check ownership; unknown and foreign ids get the same 404. Each one
updates `API.md` and the generated contract (`python contract/sync_contract.py`)
in the same change.

| Route | Body → answer |
|---|---|
| `POST /api/chat/sessions/{id}/message/stream/` and `/message/` | New optional `branch: {message_id, kind: 'edit'\|'retry', path_version}`. The cut and the new user message are saved **together** (§12 Phase 3) |
| `GET /api/chat/sessions/{id}/` | Adds `path_version`. A user message with alternatives gains `versions: {index, count, ids}` |
| `POST /api/chat/sessions/{id}/path/` | `{message_id, path_version}` → the session. Switches version |
| `GET /api/chat/sessions/{id}/timeline/` | Current path, forks, save points, change counts, cost. Newest 200, then `truncated: true` |
| `POST /api/chat/sessions/{id}/go-back/preview/` | `{message_id, keep}` → messages that would leave, changes that can and cannot be undone, running agents, paused question, held sends |
| `POST /api/chat/sessions/{id}/go-back/` | `{message_id, keep, undo_changes, change_ids?, path_version}` → the session and the undo outcome |
| `PATCH /api/chat/sessions/{id}/messages/{mid}/` | `{checkpoint_name}`; empty removes it. Over 80 characters is refused, not cut |
| `DELETE /api/chat/sessions/{id}/messages/{mid}/version/` | Permanently deletes an **inactive** version; an active one is 409 |
| `POST /api/chat/sessions/{id}/continue/` | `{message_id}` → a new session (Phase 9) |
| `GET /api/logs/changes/{change_id}/diff/` | Before and after text of one file change (Phase 8) |

`keep` is `before` (the chosen message leaves too) or `through` (it stays).

**The old route stays.** `DELETE .../messages/{id}/?rewind=true` and
`?rewind_after=true` are called by installed phone apps. They keep their answer
shape and now call `versions.cut`, so an old app also stops destroying history.
Without either flag the route still hard-deletes one message; it must first
give that message's children its own parent.

**Usage and hard deletes.** A hard-deleted message or chat still takes its cost
out of the usage totals. Existing behaviour, not fixed here; see Q3.

## 11. Undoing several messages at once

`logs/undo.py::revert` handles one change set and its workers. Calling it in a
loop, newest first, **does not work**, and the reason is easy to miss:

> Message 2 and message 5 both edited `report.md`. Undoing 5 restores the file,
> which gives it a new `updated_at`. Undoing 2 then sees a file that differs
> from what message 2 left, decides someone edited it since, and skips it.

The same happens to:

- **Agent settings.** A restore records a new revision, so the newest revision
  is no longer the one the older set expects.
- **Memory.** Putting back a forgotten fact creates a new row with a new id,
  so an older set that created the fact finds its id gone.

Folders compare name, parent and bin state, so they are not affected.

`undo.py` already solves this for files *inside one set's tree* (a worker and
its lead) with a `handoff` dictionary. So:

1. Move the loop in `revert` into `_revert_tree(tree, user, wanted, handoff)`.
   `revert` calls it with an empty hand-off and behaves exactly as before.
2. Key the hand-off by (target type, target id). Add agent settings (the
   revision number the restore just made) and memory (old id → new id).
3. Add `revert_many(change_sets, user, change_ids=None)`: check liveness, lock
   **every** tree, check liveness again, revert newest message first with one
   shared hand-off, settle each tree, and release what was not used.
4. Hand off only when the newer set found the item exactly as the older one
   left it, as `_expected_after` does today. If the user edited the file
   between messages 2 and 5, message 2's change is still skipped.

Limits: 50 change sets per call and the existing `CHANGE_LIST_LIMIT` across all
of them. Over that, refuse and suggest a nearer point.

**Which sets.** The top-level sets of the user messages being cut. Agents those
messages started are children of those sets, so they come along.

**Order of work in `go-back`:**

1. If undo was asked for, check nothing in those sets is live. Refuse here,
   before changing anything.
2. Cut the path (one transaction).
3. `revert_many`.
4. Answer with both results.

If the server dies between 2 and 3, the chat has moved and the changes are
still there. The model's note (D13) says so and the timeline still offers the
undo. The other order could undo files for a go-back that never happened.

**Messages still waiting to send.** With undo ticked, cancel the held sends
(`messaging/holds.py`) of the turns being cut. A send already being delivered
is not touched and is listed as sent.

**Agents still running.** Without undo they carry on, and their results arrive
as pinned records. With undo, the call is refused by name ("The agent 'X' is
still running"), with a button to stop it.

## 12. Phases

Sizes: S, M, L. Test files go in the app's `tests/`.

### Phase 0 — Facts and baseline (S)

- Write one test per row of §2a that shows today's behaviour. Each is turned
  round in the phase that fixes it.
- Repeat the §8 grep and add any reader that has appeared since.
- Check `messages__attachments` and `session.messages` respect a custom default
  manager on this Django version.
- List how attachments can be read without a message.
- Measure the size of `notes_state` on real chats, for the snapshot table.

**Done when** the Progress table holds the answers.

### Phase 1 — Schema, manager, reader audit (M)

Needs the §6 approval.

- Files: `chat/models.py`, one migration, and every row of §8 marked
  `all_objects`.
- Tests (`chat/tests/test_message_managers.py`): the default hides inactive
  rows, including through `session.messages` and the prefetch; spend, usage and
  export still include them; the allow-list test; deleting a chat removes
  inactive rows too.

**Done when** behaviour is unchanged for every existing chat. Nothing makes a
row inactive yet, so this can ship alone.

### Phase 2 — The version engine (L)

- Files: `chat/turn/versions.py` (new), `chat/views.py::delete_message`.
- The old rewind now cuts instead of deleting. Attachments are released only by
  a permanent delete.
- Tests (`chat/tests/test_versions.py`):
  - linearise a flat chat; a second run changes nothing
  - edit the first message (two roots); edit the same message three times; a
    fork inside a fork; switch away and back restores the exact path
  - a kept upload does not break the version count (§7)
  - pinned results stay visible on every version; a failed reply follows its
    own version
  - refused while live; refused on a stale `path_version`; a paused question is
    withdrawn
  - deleting one message in the middle keeps the chain whole
  - feedback, signals and the change set survive a rewind (P2, P7)
  - **random check:** 200 random sequences of send, edit, switch and delete;
    after each step the active rows form one chain from a root, ids rise along
    it, and no message has disappeared except by a permanent delete

### Phase 3 — Edit and retry make versions (M)

- Backend: `TurnRequest.branch`. The pipeline makes the cut and inserts the
  user message in **one transaction**, at the point where it inserts the
  message today, so after preflight. A refused send (no credit, sanitizer)
  leaves the conversation as it was. The new message gets an explicit `parent`.
- Retry copies `metadata.command` from the original (P6) and records the
  regenerate signal (P9). Uploads sit before the question and stay on the path.
- An approval or answer never carries `branch`: 400 if it does.
- Web: Edit opens the text **in place** with Send and Cancel. Nothing changes
  on the server until Send (P5). Retry sends `branch` and stops calling DELETE.
  `keepRecords` keeps only pinned results.
- The new answer streams as usual; the switcher appears when it is saved.
- Tests: a refused send leaves the old path; a cancelled edit changes nothing;
  the command survives a retry; `test_history_window.py` and
  `test_prompt_prefix.py` still pass, and the prefix up to the fork is byte for
  byte the same.

### Phase 4 — Notes and model context follow the version (M)

- Files: `chat/turn/session_notes.py`, `chat/turn/prompts.py`,
  `chat/turn/pipeline.py`, `workflow_backend/thresholds.py`.
- Everything in §9.
- Tests: a fact from an abandoned version is gone from the prompt and the notes
  file, and returns when you switch back; a chat with no snapshots is cleaned
  and filed again; an update that finishes after a switch is dropped; a
  person's Notes edit survives; the surviving-changes note appears, is wrapped,
  is capped, and goes away once undone.

### Phase 5 — Version switcher (M)

- Backend: `/path/`, the `versions` field. For a chat with `path_version == 0`
  the serializer makes no extra query; a query-count test holds that.
- Web: `features/chat/components/VersionSwitcher.tsx` (props only),
  `features/chat/hooks/useChatVersions.ts` (calls and the 409 reload),
  `src/api/chat.ts`. Pieces stay out of `StandaloneChat.tsx`.
- After an edit the arrows sit under the question. After a retry the text is
  identical, so they sit under the answer. 44 px targets, labels such as
  "Version 2 of 3", disabled while the chat is answering.
- Scroll stays on the fork. Do not use a `MutationObserver`.
- "Delete this version" is in the message menu for a version you switched away
  from. It asks first and says it cannot be undone.
- A link to an inactive message opens the chat and offers "Show that version".

**First useful release: Phases 1–5.** From here nothing is lost by editing or
retrying.

### Phase 6 — Go back and undo several messages' changes, backend (L)

- Files: `logs/undo.py`, `logs/changes.py`, `chat/views.py`, a thin service in
  `chat/turn/versions.py`. Check `.importlinter`: `chat` may read `logs`;
  `logs` must not import `chat.turn`.
- Everything in §11.
- Tests (`logs/tests/test_revert_many.py`):
  - one file edited by three messages returns to the first state
  - the user edited it in between: the older change is skipped, with the reason
  - agent settings and memory across two messages
  - created by message 1, deleted by message 3
  - a worker's change inside a cut message
  - a live agent refuses before anything moves
  - a crash between the cut and the undo leaves a state the timeline can finish
  - a held send is cancelled
  - every existing `revert` test passes unchanged

### Phase 7 — Go-back dialog, timeline, save points (L)

- **Take back becomes "Go back to before this".** It puts the text in the box,
  as now. On an answer: "Go back to here".
- **The dialog** opens when there is more than one reply to leave, any change
  to undo, or a paused question. It says how many messages leave and that they
  are kept, then a tick box: "Also undo 4 changes". The list is the same as
  `components/changes/ChangesSheet.tsx`, items that cannot be undone included.
  **The box starts unticked** (Q2).
- **Afterwards** it shows what was put back and what was skipped, with "Return
  to where you were" for the conversation. That does not bring undone files
  back, and says so.
- **Timeline**: a tab in the existing side pane (new kind in
  `lib/paneTabs.ts`). Rows are your messages with time, change count, versions
  and save-point name. Actions: go to, go back, name, compare, continue in a
  new chat. It covers empty, loading, error and `truncated` states.
- **Save points**: "Name this point" in the message menu.
- Tests: the exact body of each call; Escape and focus; the dialog's counts;
  the partial-skip result.

### Phase 8 — Compare (M)

- **Answers**: two versions side by side, stacked on a phone, with changed
  words marked.
- **Files**: `GET /api/logs/changes/{id}/diff/`.
  - *Before* is the oldest `DocumentVersion` with this set's id, the same row
    undo uses.
  - *After* is the first version saved after this set's last one, or the
    current file if there is none.
  - Text only. For office files and PDFs compare the extracted text and say so.
  - Over 200 KB a side: refuse with the reason. `difflib` is slow on large
    input.
  - A pruned version answers "the copy from before is no longer kept".
- One server-side diff for both, returned as line and word segments. The web
  app has no diff library and does not need one.
- Tests: created, deleted, pruned, too large, another user's id is 404.

### Phase 9 — Continue in a new chat (M)

Copies the path up to a message into a new `ChatSession`.

- **Copied:** text, roles, sources, the notes snapshot, model and effort, and
  the org if the user is still a member (`core.orgs.is_member`).
- **Not copied:** cost and tokens (they would count twice), feedback, change
  sets, paused questions, pinned results, tool permissions granted for the old
  session, and the autonomy level, which starts at the account default. A copy
  must not inherit `full`.
- **Attachments** get their own copy of the file and go through upload again,
  inside the storage quota. *Why:* `attachments.purge_session` deletes files
  with their chat, so shared files would break the other chat.
- Spilled tool output belongs to the old session. Its pointers are replaced by
  "This output was not copied".
- The first line links to the original.
- At most 500 messages; more is refused with a suggestion to choose a later
  start.
- Tests: totals do not change; deleting either chat leaves the other whole;
  over quota creates nothing at all.

### Phase 10 — Phone app (M)

- `mobile-native/src/features/chat/`: the switcher, edit in place, go back with
  the undo list, save points and a simple timeline list. Compare opens the web
  view.
- Move `chatApi.ts` off the old DELETE.
- Gates: `npx tsc --noEmit`, `npm run lint`, and a check on a real phone.

### Phase 11 — Docs, flow test, rollout (S)

- `API.md`, `chat/README.md`, `CHAT_AGENT.md`, `SAFETY_AND_GUARDRAILS.md` (D8,
  D12, the envelope), `UNDO_PLAN.md` §10, `BEGINNER_GUIDE.md`, `OPEN_WORK.md`,
  gap C14.
- `DESIGN_HISTORY.md`: a new entry that names the change to H-187.
- A new Core rule: "`ChatMessage.objects` is the current path; only
  `chat/turn/versions.py` writes `parent`, `active` and `path_version`."
- One filmed flow test: ask, let the agent write a file, edit the question,
  switch back, go back with undo, check the file.
- Deploy as usual: back up the database, keep the previous images. Read the §6
  rollback note first.

## 13. Cases to keep in mind

| Case | What happens |
|---|---|
| Edit the very first message | Two roots, handled like any fork |
| Retry a failed answer | The failed one is version 1, the retry version 2 |
| Go back past the only message | The chat is empty but its history remains; the timeline still opens |
| Memory is off | Versions work; notes steps are skipped |
| Memory switched while paused | Still refused (C18) |
| Server restarts mid-answer | The interrupted sweep marks the current path only |
| "That worked" after a switch | Solution capture reads the answer on the current path |
| Undo history has expired (30 days) | Going back still works; the dialog says the changes can no longer be undone |
| File deleted for good since | Skipped with the reason |
| Very long chat | The tree query reads ids and flags only; the timeline is capped |
| Export and account deletion | Every version exported; every version deleted |

## 14. Risks

| Risk | What limits it |
|---|---|
| Abandoned text reaches the model through a missed reader | D2 makes the default safe; the allow-list test; an end-to-end test that plants a unique word on an abandoned version and checks it is in no request sent to the model (the scripted model sees the wire) |
| Money undercounted | §8 spend rows; tests that totals are the same before and after a retry |
| The tree gets damaged | One writer; the random test; ids that only rise |
| Undo overwrites newer work | Same check as today; the "edited in between" test |
| `StandaloneChat.tsx` grows further | New hook and props-only components |
| Storage grows, as retries are kept | Mostly text; measure after a month (Q1) |

## 15. Questions for the owner

Each has a default, used until answered.

1. **How long are old versions kept?** Default: as long as the chat. The
   alternative is a limit such as 180 days, except named points.
2. **Should "Also undo changes" start ticked?** Default: no. An unticked box
   never changes a file by surprise.
3. **Should deleting a chat or message keep its cost in Usage?** Today it
   disappears. Fixing it needs a small ledger, a separate schema change.
   Default: leave it, and list it as a gap.
4. **Is Phase 9 (continue in a new chat) wanted now?** Default: last on the
   web. Nothing depends on it.

**Approval needed before Phase 1:** the exact fields in §6.

## 16. Left out on purpose

- **Redo** of undone files. They can be restored by hand from file history.
- **Merging two versions.** Compare and copy covers the need.
- **Undoing connector writes** (Gmail labels, Drive, Sheets). See UNDO_PLAN §10.
- **Versions for agent runs.** A run is a record of what happened, not a
  conversation to rewrite.
- **Shared or public branches.**
- **A `/rewind` command.** Easy to add once the routes exist.
