# Follow-ups from the December 2026 sprint

Status: proposed 2026-12-09. Nothing built. Code-only; no paid runs.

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
