# Follow-ups from the December 2026 sprint

Status: built 2026-12-10 on `feature/sprint-followups` (items 1–8; item 9
deferred by the owner's decision; item 10 blocked on this branch — see its
note). Code-only; no paid runs.

Outcomes, item by item:

1. **Done.** Calendar invites that email attendees are sends: content/daily-cap
   floor + eval allowlist + the send window (`chat/tools/google/calendar.py`,
   `messaging/holds.py`). The generic API caller is not a send (no recipient
   to check); an eval may not write through it. Tests:
   `chat/tests/test_eval_sends.py::EvalCalendarTests`, `EvalApiCallerTests`.
2. **Done.** Chat Stop stops the chat's delegated runs through the Run view's
   door (`chat/views.py::_stop_delegated_runs`). Tests:
   `chat/tests/test_stop_stops_workers.py`.
3. **Done.** The stop comparison uses when the tool began queueing
   (`PendingSend.queued_at`) and is re-checked after the hold's claim. Tests:
   `messaging/tests/test_holds_stop.py::StopDuringQueueingTests`.
4. **Done.** pypdfium2 renders PDF pages: vector pages are read for OCR, and
   `ask_vision` takes a `page`. Tests: `inference/tests/test_scanned_pdf_ocr.py`
   (vector/blank/render), `chat/tests/test_vision.py::PdfPageVisionTests`.
   NOTE: `pypdfium2==5.15.2` added to `Backend/requirements.txt` — environments
   need it installed before deploy.
5. **Decided and built** (owner: fail closed in `full` only). Tests:
   `chat/tests/test_image_injection_check.py` (`*_fails_closed_*`,
   `test_full_taints_when_the_image_check_cannot_answer_but_auto_does_not`).
6. **Done.** Mobile: edit-before-approving (chat + Inbox), live turn cost,
   cost breakdown, "Waiting for a slot". Gates: mobile `tsc --noEmit` + lint
   clean; no mobile test runner exists. See `mobile-native/PARITY.md`.
7. **Done.** Steps panel marks `edited: true` steps "edited by you". Tests:
   `chatPieces.test.tsx` ("marks an edited step…").
8. **Done.** `edited_arguments` declared on `AgentApproveSerializer`
   (`agents/views/runs.py`); read from validated data. Test:
   `agents/tests/test_approval_match_doors.py::EditedArgumentsDoorTests.
   test_edited_arguments_is_declared_on_the_approve_serializer`.
9. **Deferred** (owner's decision): pending `PROOF_RUNS_PLAN.md` run 1 (paid,
   not authorised). No code change.
10. **Blocked on this branch, ready at merge.** This branch has no
    `contract/` tooling (`contract/sync_contract.py` does not exist here), so
    there is nothing to regenerate into. The serializer now declares
    `edited_arguments` (item 8) and a generated schema proves it appears
    (`manage.py spectacular` → `edited_arguments` in the approve component);
    the parent regenerates the contract when the contract work and this
    branch meet.

## Why

The improvement sprint (`IMPROVEMENT_SPRINT_2026_12.md`, H-192..H-195) left
small, known gaps behind each of its four workstreams. They are cheap to close
now, while the code is fresh. Each item names the entry it follows from.

## Items

### Safety (H-192)

1. **Calendar invites and the API caller skip the send rules.**
   `calendar_create_event` sends invites at once and `call_api` can reach any
   messaging API, so neither the 20-second hold nor `EVAL_SEND_ALLOWLIST`
   covers them. Decide which count as sends; route those through
   `core/safety/outbound.py` and `messaging/holds.py`.
2. **Stop does not stop the workers.** Stopping a chat cancels its workers'
   held sends but the workers keep running. Stop should stop the chat's
   delegated runs too (through the same door the Run view's stop uses).
3. **The small race.** A send whose database write lands just after Stop, with
   a new turn on the same chat within 20 seconds, can still go out. Compare
   against `stopped_at` at delivery time as well as at queue time.

### Scanned files (H-193)

4. **`ask_vision` cannot look at a PDF page.** Add page rendering (a pip-only
   rasteriser such as pypdfium2, Apache-licensed; never pymupdf, which is AGPL)
   so vector-drawn pages can be read and `ask_vision` can take a page number.
5. **Image check fails open** on a provider timeout. Decide with the owner
   whether a timed-out check should taint the turn (fail closed) in `full`
   mode.

### Approval and cost UX (H-194)

6. **Mobile parity.** Edit before approving, the live cost, the cost breakdown
   and "Waiting for a slot" are web only (`mobile-native/PARITY.md`). Copy the
   web request bodies exactly.
7. **The steps panel ignores `edited: true`.** Show "edited by you" on a step
   whose arguments the person changed.
8. **`edited_arguments` is not on the approve serializer**, so the API docs and
   the generated contract do not show it. Declare it.

### Latency (H-195)

9. **Effort step-down between passes** (`iteration_effort`) changes the
   request and can cost the cached prefix on models that put effort in the
   system header. Decide after `PROOF_RUNS_PLAN.md` run 1.

### Shared

10. **Regenerate the API contract** (`contract/`, `python
    contract/sync_contract.py`) once the sprint and the contract work are both
    in `develop`: the approve route, the Inbox and the run list changed.

## Rules

Each item: a failing test first, the fix, the docs it touches
(`SAFETY_AND_GUARDRAILS.md`, `API.md`, OPEN_WORK.md), a `DESIGN_HISTORY.md`
entry for any decision. Items 1, 2 and 5 change behaviour a person can see;
state the decision in the entry.

## Done when

Items 1–4 and 6–8 are built and tested, 5 and 9 are decided, and 10 is done.
