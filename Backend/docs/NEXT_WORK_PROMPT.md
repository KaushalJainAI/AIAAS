# Prompt for the next round of work

Written 2026-12-09, after the December sprint. Paste the block below into a new
Claude Code session at the repo root to start the next round. It runs the six
plans as separate workstreams, each on its own branch, the same way the sprint
did (`IMPROVEMENT_SPRINT_2026_12.md`).

**Already started (2026-12-10):** `GAP_REGISTER_TRIAGE_PLAN.md` on
`feature/gap-triage` and `FLOW_TESTS_PLAN.md` on `feature/flow-tests`, both
branched from `integration/sprint-2026-12`. Drop them from the list below
unless they were abandoned.

Before pasting, check:
- the sprint (`integration/sprint-2026-12`) and the API contract work are
  merged into `develop`;
- the main folder is clean (`git status`), or start the session in a worktree;
- you have usage left: four Opus leads at once hit the 5-hour limit in the
  sprint. Two at a time is safer.

---

```text
Read CLAUDE.md, Backend/docs/OPEN_WORK.md and Backend/docs/IMPROVEMENT_SPRINT_2026_12.md.

Run the next round of work from these plans, each as its own workstream:

1. Backend/docs/SPRINT_FOLLOWUPS_PLAN.md   (code only)
2. Backend/docs/FLOW_TESTS_PLAN.md         (code + CI; no paid model calls)
3. Backend/docs/DEV_SETUP_PLAN.md          (code only)
4. Backend/docs/DEPLOY_PIPELINE_PLAN.md    (Phases 2-3 code only now; Phase 1 and
                                            anything that touches the server: ask me first)
5. Backend/docs/PROOF_RUNS_PLAN.md         (Part A only; Part B runs are paid: ask me
                                            before each one, with its cost ceiling)
6. Backend/docs/GAP_REGISTER_TRIAGE_PLAN.md (code only; Phase 1 re-check first)

How to run it:
- Start at most two lead agents at a time (model: opus), one per workstream, each with
  isolation "worktree" on its own branch off develop:
  feature/sprint-followups, feature/flow-tests, feature/dev-setup,
  feature/deploy-pipeline, feature/feature-status, feature/gap-triage.
- Suggested order: 6 (Phase 1 re-check) and 1 first, then 2 and 3, then 4 and 5.
- Leads may hand small, well-defined jobs to helper agents with model "haiku".
- Each lead: read its plan and the DESIGN_HISTORY.md entries for the files it touches
  (grep, never read the whole file); write a failing test first for each bug; script the
  model at the wire (llm/testing.py), never patch llm.access; run the affected test suites
  and lint-imports; for frontend use `npx tsc -b --force`, `npm run lint` (zero problems)
  and vitest from C:\ via PowerShell; update the docs it touches and its plan's status;
  add a DESIGN_HISTORY.md entry headed `## H-XXX-<topic>` for the parent to renumber;
  commit on its branch with the Co-Authored-By line. No merge, no push, no production,
  no paid model calls. If it makes a node_modules junction, remove it with
  `cmd /c rmdir` before finishing.
- If a lead stops on a usage limit, resume it with SendMessage after the reset instead of
  starting a new one.
- When leads finish: merge their branches one at a time into an integration branch in a
  separate worktree, resolve doc conflicts, renumber the history entries, run the full
  backend suite, then merge into develop once the main folder is clean. Never touch main.
- Keep a record in Backend/docs/IMPROVEMENT_ROUND_2.md the way the sprint record was kept,
  and update the docs index, OPEN_WORK.md and CLAUDE.md (new settings, new docs) at the end.
- Report to me in plain words after each lead finishes.
```

---

## Smaller prompts

To run one plan only, paste:

```text
Read CLAUDE.md, then carry out Backend/docs/<PLAN>.md on a new branch feature/<name> off
develop, in a worktree. Follow the plan's rules and phases in order, test as CLAUDE.md
says, update the docs and the plan's status, and commit on the branch. Ask me before
anything that touches production or calls a paid model.
```

To decide the product focus (not a plan yet; a conversation):

```text
Read Backend/docs/IMPROVEMENT_SPRINT_2026_12.md "Why" and learning/17_learnings_from_examsetu.md.
AIAAS does too many things. Propose three ways to narrow it to one sharp use case for a
portfolio demo, with what each would cut, keep and show in a two-minute video. Do not
change code.
```
