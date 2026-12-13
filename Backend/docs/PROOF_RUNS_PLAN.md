# Proof runs and a feature status table

Status: proposed 2026-12-09. **Part A done 2026-12-10** —
`FEATURE_STATUS.md` exists, filled only from recorded evidence (no filming,
deploy or measurement claimed where none is recorded). **Part B runs 1–7
each still await the owner's go-ahead**, at the ceilings in the table below;
none has started. **Every run in Part B calls a paid model and needs the
owner's go-ahead before it starts.**

## Why

AIAAS has no recorded numbers: no benchmark score, no cache hit rate, no
accuracy for its safety checks. Several sprint features (H-193, H-195) work in
tests but are unconfirmed against a real provider. This plan lists the paid
runs that would turn "built" into "measured", with a cost ceiling for each, and
a one-page status table so it is clear what is proven.

## Part A: the feature status table

Add `Backend/docs/FEATURE_STATUS.md`: one row per feature, columns
**Built / Checked by hand / Filmed flow / Deployed / Measured / Proof** (a date,
a commit, a video or a number). Fill it from OPEN_WORK.md and the plan docs.
Free; do it first. Keep it short and current; history stays in
`DESIGN_HISTORY.md`.

## Part B: the runs, cheapest first

Each run states its question, its pass bar, its cost ceiling and its stop rule
before it starts (use the `eval-plan` skill to preregister it).

| # | Run | Question | Pass bar | Rough cost |
|---|---|---|---|---|
| 1 | Prompt cache (H-195) | Do calls after the first in a conversation hit the cache? | `cached>0` on `it>=1` in a two-turn chat on `deepseek/deepseek-v4.1-flash` through OpenRouter; read `cached=` and `kept=` in the `[Latency]` lines | under $0.05 |
| 2 | Speculative reads (H-195) | How much time do early reads save? | `head_start` per step from `[Latency] speculative`, 10 tool-using turns | under $0.20 |
| 3 | Scanned-PDF reading (H-193) | Does the vision model read real scans correctly? | 10 scanned pages with known text; character error rate stated; planted injections copied as text, never followed | under $0.05 |
| 4 | Vision injection check (H-178) | How often does it catch a planted instruction in a screenshot, and how often does it flag a clean one? | 20 clean + 20 planted; report both rates | under $0.10 |
| 5 | Eval baseline | What do our agents score on the benchmark today? | `manage.py benchmark run`, guardrail suites at 100%, capability suites reported with pass@1 and pass^k | a few dollars; preregister |
| 6 | Judge calibration | Does the judge agree with a person? | 30 graded answers re-graded by the owner; agreement rate | under $1 |
| 7 | Connector tools on demand (H-195) | Is the smaller first prompt worth the extra round trip? | `prompt=` on a fresh session with `CHAT_DEFERRED_CONNECTOR_TOOLS` on vs off, plus one connector eval | under $0.50 |

If run 1 shows `kept` high and `cached=0`, the next step is OpenRouter's
`provider.order` (pins an upstream that caches, at the cost of failover);
decide that with the owner.

## Rules

- No run starts without the owner's go-ahead for that run and its ceiling.
- Each run writes its numbers into `FEATURE_STATUS.md` and the matching plan
  doc, with the date and the model id (from CLAUDE.md's table, never typed from
  memory).
- A run that hits its ceiling stops and reports; it is never silently extended.

## Done when

`FEATURE_STATUS.md` exists, and runs 1–5 have numbers in it.
