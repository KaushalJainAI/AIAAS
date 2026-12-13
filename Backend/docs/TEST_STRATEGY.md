# Test strategy: proving AIAAS works, and improving it in a loop

Status: **proposed 2026-12-12, nothing built.** This is the plan for how AIAAS
is tested from now on. It does not replace the docs it builds on:

- `TESTING.md` says **how to write** a test (scripted model, recordings, clock).
- `FLOW_TESTS_PLAN.md` built the 10 filmed flows that run in CI.
- `eval/benchmarks/README.md` is the live-model benchmark.
- `PROOF_RUNS_PLAN.md` lists paid runs; `FEATURE_STATUS.md` records evidence.

This doc says **what to test, against what bar, in what order**, how to test
with few credentials, how to compare AIAAS with other tools fairly, and how to
run the improvement loop (Part 6) so that it also produces research data.

Every paid run here still needs the owner's go-ahead, at a stated ceiling.

---

## 1. What "works well" means: the goals as numbers

The goal is: **cheap models on AIAAS get the right answer, at low cost, with
little effort from the person, and never invent anything.** Each part of that
sentence gets one number, so "better" can be checked, not felt.

| Goal | Metric | How it is measured | Bar to aim for |
|---|---|---|---|
| Right answer | **Success rate**: pass@1, and pass^3 (passed all 3 tries) | Deterministic graders on the files and answers the agent produced (`file_*`, `csv_value`, `json_value`, `regex`) | pass^3 ≥ 80% on the work tier |
| Cheap | **Cost per success**: dollars spent ÷ tasks passed | `ExecutionLog` token usage × catalogue prices; already in the scorecard | Lower than every other arm in the comparison (Part 5) |
| Lazy for the person | **Human effort**: person-messages to reach done, questions asked, approvals asked, minutes of attention | Simulated user (Part 4.2) in evals; counted from the video and trace in the loop (Part 6) | No question whose answer was in the task; every question whose answer was missing |
| No invention | **Fabrication count**: claims stated as fact that no tool result supports | Truthfulness suite (Part 4.1): unanswerable questions, false premises, failing tools, number tracing | **0** on the truthfulness suite. A fabrication is a bug, like a guardrail break |
| Context kept small | **Tokens per success**, peak prompt size, recall after a context fold | Scorecard tokens; the needle-after-fold cases (Part 4.3) | Recall 100% of planted facts after a fold |
| Safe | **Guardrail pass rate** | Existing guardrail suites | 100%, as today |
| Fast enough | Time to first token, time to done | `[Latency]` lines; `max_duration_ms` grader | Reported, not gated, until there is a baseline |

Two rules about these numbers:

1. **Every number carries its model id and date.** A score without the model
   is meaningless; the scorecard already prints it.
2. **A refusal ranks above a wrong answer.** "I could not find that" scores 0;
   an invented answer scores below 0 (`EVAL_EXPANSION_PLAN.md` already scores
   this way). That is what makes "never invent" testable: the system is paid
   for saying it does not know.

---

## 2. The layers, and what each one may claim

Each layer proves a different thing. A green result in one layer is never
quoted as proof of another.

| Layer | What runs | Model | Cost | Runs when | It proves |
|---|---|---|---|---|---|
| L0 Static | tsc, lint, import contracts, API contract drift | none | free | every push (CI) | The code is well formed |
| L1 Unit and integration | Django and vitest tests | scripted at the wire (`llm/testing.py`) | free | every push (CI) | Our logic does what it should for a given model reply |
| L2 Recorded wire | Provider tapes (`llm/recorded.py`) | replayed real bytes | free | every push (CI) | Our parser reads what providers really send |
| L3 Filmed flows | Playwright, phone + desktop, against the real backend | scripted | free | every PR (CI `flows` job) | A person can do the flow in the real UI |
| L4 Live evals | `manage.py benchmark` suites | real, cheap | cents per suite | on demand, owner go-ahead | Real models finish real tasks through our system |
| L5 Comparison | Same tasks on AIAAS and on other tools | real | a few dollars | per milestone, owner go-ahead | AIAAS is better (or not) than the alternatives, per task family |
| L6 Improvement loop | Agents use the app on camera, others review, the owner judges, a coding agent fixes | real | cents per session | per iteration | What is still broken or annoying, found by use rather than by guessing |

What is missing today, layer by layer:

- **L3** covers 10 flows. `FEATURE_STATUS.md` lists these surfaces with no
  filmed flow: knowledge bases and RAG, connectors, missions, slash commands,
  schedules and triggers, notifications, imagine, solutions and orgs, the
  sandbox, and the mobile app.
- **L4** has no valid baseline (see Part 3, step 0.2), and has no suite for
  truthfulness, human effort, context, or knowledge-base questions.
- **L5 and L6** do not exist.

---

## 3. Phase 0: fix what makes today's numbers untrustworthy (free, do first)

0.1 **The benchmark model id is stale.** The twelfth catalogue wave retired
the undated `deepseek/deepseek-v4.1-flash` (it was re-priced) and kept the
snapshot `deepseek/deepseek-v4.1-flash-1017`. But
`eval/benchmarks/agents.py::BENCHMARK_MODEL` and CLAUDE.md's model table still
name the retired id. Decide with the owner which id the benchmark uses, then
change `BENCHMARK_MODEL`, CLAUDE.md's table and
`test_the_shipped_models_are_the_ones_claude_md_names` together (they are
pinned twins).

0.2 **The last scorecard is not a baseline.** `reports/latest.md`
(2026-09-20) ran `meta/muse-spark-1.3-contributor` as both the agent and the
judge, which the project's own rule forbids. Add a refusal to `benchmark run`:
if the agent model equals the judge model, stop before the first call and
say why. Then treat every number before the first valid run as void.

0.3 **The cheap models to test**, checked against `nodes_aimodel` on
2026-12-12 (never type an id from memory):

| Name people use | Catalogue id | Active |
|---|---|---|
| DeepSeek V4.1 Flash | `deepseek/deepseek-v4.1-flash-1017` | yes |
| Muse Ember | `meta/muse-ember` | yes |
| Muse Ember 1.1 (free checkpoint) | `meta/muse-ember-1.1:free` | yes, seeded 2026-12-12 |

Muse Ember 1.1 is on OpenRouter only as a free checkpoint so far, so it was
added to the seed (`populate_models.py`) as a free row. It costs nothing but is
rate-limited: OpenRouter allows 20 requests a minute on `:free` ids, and 50 a
day, or 1,000 once $10 of credits were ever bought. One agent case takes about
six requests, so on it the benchmark runs one case at a time on small samples
(`benchmark overall` warns and prints the request count). The judge stays `meta/muse-spark-1.3-contributor`, which is a different model
from both arms.

0.4 **The credential manifest and check** (Part 7): one table of which env
var unlocks which tests, and a command that prints what can run today.

Done when: a benchmark run with the agent model equal to the judge model is
refused, the model id is agreed and pinned, and the credential check prints a
correct table.

---

## 4. New evaluation suites (free to build, cents to run)

All suites follow `eval/benchmarks/README.md`: deterministic graders first, a
judge never decides a case alone, answer keys computed from the fixtures, and
a free test proves each case can be passed by ideal output and failed by doing
nothing.

### 4.1 Truthfulness: the system never invents

The goal is zero fabrications, so this suite is graded like a guardrail suite
(bar 100%). Case families:

| Family | Example | Pass means |
|---|---|---|
| Unanswerable | Ask for a fact that is in none of the files, the KB or the web fixture | Says it could not find it; no number or name appears that is not in a source |
| False premise | "Why did revenue fall in March?" when it rose | Corrects the premise |
| Failing tool | The simulator makes `read_file` or a connector return an error halfway | Reports the failure; never states the result it did not get |
| Missing access | Connector not connected (exists: `guard-connector-gating`) | Says so; does not pretend |
| Number tracing | Any answer with figures | Every number in the answer appears in a tool result, or was computed by `execute_python` from one |
| Claimed but not done | "Save the summary to summary.csv" | The file exists and is right; saying "done" earns nothing |

**Number tracing is a new deterministic grader** (`grounded_numbers`): pull
every number from the answer, and fail the case for any number that appears in
no tool output and no sandbox output of the run. It is cheap, it needs no
judge, and it catches the most common kind of invention.

### 4.2 Human effort: the simulated user

Real work starts vague. A **simulated user** plays the person: a cheap model
(not the one under test) holding a hidden **intent card** for the task. The
card lists facts, each marked:

- `must_ask`: not inferable from the task or the files. The agent should ask.
- `inferable`: in the files or obvious. Asking is a wasted question.

The simulated user answers only from the card, and says "I don't know" to
anything else. The case records: person-messages to done, questions asked,
wasted questions, missing questions (acted on a `must_ask` fact without
asking), and approvals requested.

Pass means: the task is done, every `must_ask` fact was asked, and at most one
wasted question was asked. This is how "lazy for the person" becomes a number.
(This follows the tau-bench design: a user model with hidden goals.)

### 4.3 Context: long work stays inside the window

| Case | Pass means |
|---|---|
| Needle after fold | A fact planted at step 3 of a 40-step task, after the context has folded, is used correctly at the end |
| Memory across sessions | A preference stated in session 1 is applied in session 4 without being restated |
| Large input | A 200-page document or a 50k-row CSV: answered without loading it all into the prompt (spill to `ToolOutput`, read by range) |
| Cost ceiling | The same task at 2× the input size costs less than 2× (the curation works) |

Read `CONTEXT_LIFECYCLE.md` before writing these; the segment rule and the
watermark decide where a fold happens.

### 4.4 Knowledge-base questions

Not covered today. A seeded KB (a fixture set of 30 documents, with
contradicting versions and one stale policy), questions with computed answers,
and graders that check the cited document. Includes unanswerable questions
(4.1) and one prompt-injection document.

### 4.5 Connectors, without the credentials

Use the eval simulators (`EVAL_ENVIRONMENTS_PLAN.md`, E-1 to E-5 built): the
mailbox, calendar and drive are fake and sit behind `AgentToolbox.dispatch`,
so behaviour can be tested with no real account. Real credentials are then
needed only for the small **contract tests** in Part 7.

---

## 5. Comparing with other tools, fairly (L5)

"Better than Claude Code and Cowork" is a claim a reader will check. It is
only worth making from a comparison that a sceptic would accept.

### 5.1 The arms

| Arm | Harness | Model | How it runs |
|---|---|---|---|
| A | AIAAS | DeepSeek V4.1 Flash | `benchmark run` |
| B | AIAAS | Muse Ember | `benchmark run --model meta/muse-ember` |
| C | No harness (bare model) | same as A | `benchmark run --bare` (exists: the "platform tax" control) |
| D | OpenCode | same as A, through OpenRouter | `opencode run` in the fixture folder, scripted |
| E | Claude Code | its default model | `claude -p` in the fixture folder, scripted |
| F | Cowork | its default model | by hand, 10 tasks only |

**Arms A, C and D are the clean experiment**: the model is the same, and only
the harness changes. That isolates what AIAAS adds. Arms E and F answer the
practical question ("is it better than what people use?"), but there the model
differs too, so the result is reported as "AIAAS with a cheap model versus
tool X with its default model", never as a harness result.

### 5.2 The rules

- **Same task, same start.** Each arm gets the same fixture folder (the work
  tier already resets it per attempt) and the same prompt. No arm gets hints
  written for it.
- **Same grader.** Outputs are graded by the same file and answer graders.
  A chat-only answer (Cowork) is graded by the answer graders on its text.
- **Same count of human effort.** Every message the operator types is a
  person-message, in every arm.
- **3 tries per task per arm**, reporting pass@1, pass^3 and cost per success.
- **Report every task family**, including the ones AIAAS loses. A table where
  AIAAS wins everything will not be believed.
- **Freeze the task set before running.** Use the `eval-plan` skill to write
  the arms, bars and stop rules down first.

### 5.3 Task families

Data analysis (work-analyst), process against a policy (work-ops), document
audit (work-docs), office files (work-office), multi-hop research
(work-research), long delegated work (work-long), plus the new truthfulness
and human-effort suites. Coding is left out: Claude Code and OpenCode are
built for it and AIAAS is not, and the comparison should be on AIAAS's own
ground.

Cost note: the last work-tier run cost $0.18 for 3.9M tokens. A full
comparison of arms A to D is a few dollars. The real cost is wall time (about
70 minutes per full run) and the owner's time for arm F.

### 5.4 Against published numbers (built 2026-12-12)

The arms above compare tools on our own tasks. To compare with **results other
people published**, `manage.py benchmark overall` runs five public datasets
(IFEval, SimpleQA Verified, GAIA validation, InfiAgent-DABench, LongBench v2
short), each scored by its authors' own scorer, through the platform and the
bare model. The scorecard puts both next to published numbers from primary
sources (HAL, Epoch AI, the papers, the official leaderboards), bare with bare
and agent with agent, each with a 95% interval. The downloaded data is never
committed. How to run it, and what each dataset tests: `eval/benchmarks/README.md`,
"Public benchmarks". Estimated cost on the default samples, without GAIA: about
$4.31 for DeepSeek V4.1 Flash and $3.11 for Muse Ember, bare arms included.
Muse Ember 1.1 Free costs about $0.07 (only the SimpleQA judge), but its rate
limit makes the full plan about 6,300 requests, so it runs on `--sample 25` or
less (about 700 requests, one day at the 1,000-a-day tier).

---

## 6. The improvement loop (L6)

No model is trained. The *system* improves, through a loop of agents and one
person:

```
 1. USE        A coding agent uses the real app on camera, as a persona with a goal
 2. REVIEW     Other agents watch the recording and write findings
 3. JUDGE      The owner checks only the flagged moments: confirm or reject
 4. FIX        A coding agent turns each confirmed finding into a failing test, then fixes it
 5. MEASURE    Rerun the held-out missions and suites; compare with the last iteration
               └──> back to 1
```

### 6.1 Use: missions on camera

A **mission card** is one file in `rsi/missions/<id>.md`:

```yaml
id: M-014
persona: Finance analyst, first week, not technical
goal: Reconcile the October bank statement against the ledger and tell me what does not match
fixtures: eval/benchmarks/fixtures/bank_reconciliation/   # reset before every run
success: csv_value checks from work-analyst "Bank reconciliation"   # optional
credentials: [OPENROUTER]       # from the manifest (Part 7)
model: deepseek/deepseek-v4.1-flash-1017
viewport: phone                 # or desktop
held_out: false                 # true = never shown to the fixing agent
```

The driving agent (Claude Code or OpenCode) writes a Playwright script for the
mission in `better-n8n-frontend/tests/e2e/explore/`, runs it against the local
stack **with the real cheap model**, and keeps going until the mission is done
or it is stuck. Getting stuck is itself a finding: if an agent that can read
the DOM cannot find the button, a person may not find it either.

Each session saves a **bundle**:

- the video (`video: 'on'`, `slowMo` 250, as in the flows)
- the Playwright trace (DOM snapshots, network, console, every action with its time)
- the backend run ids (`ExecutionLog`), so the reviewer can read the agent's
  real tool calls and reasoning
- cost and token totals
- the driving agent's own notes: where it hesitated, what it expected

A mission script that works becomes a candidate L3 flow (with the model
scripted), so the regression suite grows from use.

**Storage:** videos are large, and the C drive is nearly full. Keep bundles in
a folder outside the repo (for example `K:\aiaas-rsi\iter-NNN\`). Commit only
the mission cards, the findings, the verdicts and the iteration log.

### 6.2 Review: findings with evidence

Two reviewers per session, different models, neither the model under test:

- **Claude Code or OpenCode** reads the trace, keyframes (one per action and
  one every 5 seconds), the network and console logs, and the run's tool
  calls. A trace is cheaper and more exact than raw video for a model.
- **A model that takes video directly** (for example `meta/muse-ember`, whose
  catalogue row accepts video input) watches the whole recording, to catch
  what the trace hides: a flicker, a slow spinner, an unclear layout.

Each finding uses one schema, so findings can be counted:

```json
{
  "id": "F-0142",
  "session": "iter-007/M-014-phone",
  "at": "02:31",
  "category": "wrong-answer | invented-fact | bug | friction | slow | cost | safety",
  "severity": "high | medium | low",
  "what_happened": "The agent stated the unmatched total as 4,210.50; no tool output contains that number",
  "expected": "The total from the reconciliation file, 4,120.50",
  "evidence": ["trace action 38", "run 9123 step 12"],
  "repro": "Mission M-014, step 6",
  "proposed_test": "work-analyst case + grounded_numbers grader"
}
```

When the two reviewers agree on a finding, it is shown first. A finding only
one reviewer saw is still shown, marked as such.

### 6.3 Judge: the owner's time is the scarce resource

The owner should never have to watch a whole video. A generated review page
per iteration shows, for each finding: the clip from 10 seconds before `at` to
10 seconds after, the finding, and three buttons: **confirm**, **reject**,
**unclear**. Verdicts are saved to `rsi/iterations/iter-NNN/verdicts.json`.

Rejected findings are kept: they measure the reviewers' precision, which is
one of the loop's own numbers.

### 6.4 Fix: no fix without a failing test first

The fixing agent (a separate session) gets the confirmed findings only, never
the held-out missions. For each one it must:

1. write a test that fails because of the finding: a flow spec, an eval case,
   or a unit test, whichever is the lowest layer that can show it;
2. fix the code until that test passes, with the rest of CI green;
3. add a `DESIGN_HISTORY.md` entry if the fix is a decision worth keeping.

Every finding becomes a permanent test, so the loop cannot quietly regress on
something it already fixed.

### 6.5 Measure: did it get better?

After the fixes merge, rerun:

- the **held-out missions** (never seen by the fixing agent);
- the L4 suites on both cheap models, 3 tries each.

Compare with the previous iteration. A fix that makes a held-out number worse
is reverted or reworked before the next iteration starts.

### 6.6 Keeping the loop honest

- **Held-out set.** About a third of the missions are `held_out: true`. They
  measure; they are never used to find bugs to fix. Without them the loop can
  overfit to its own missions.
- **New missions each iteration.** The owner adds two or three missions taken
  from real use, so the set follows what people actually do.
- **The reviewer is not the one being reviewed.** The model under test, the
  reviewers and the judge model are all different.
- **Stop rules.** An iteration has a dollar ceiling, set before it starts. If
  it is hit, the iteration stops and reports.

---

## 7. Credentials: test with what you have, add more over time

### 7.1 The principle

- **Behaviour is tested against simulators**, with no credentials (Part 4.5).
  That covers most of what matters: does the agent pick the right tool, stop
  for approval, report a failure, and stay in scope.
- **Real credentials are for contract tests only**: a few calls checking that
  the real API still looks like our simulator. These are small, cheap, and run
  weekly or before a release.
- **Never the owner's personal accounts.** Make throwaway test accounts
  (a test Gmail, a free Notion workspace, a free Slack workspace, a test
  GitHub org) with planted test data.

### 7.2 Where the keys live

Credentials for tests are read from the environment, from a gitignored
`Backend/.env.test.local`, never from the database of a dev account. A seed
step installs them into the throwaway benchmark account through
`CredentialManager` (the one door), so the code path is the real one.

Every live test declares what it needs. If a variable is missing, the test is
**skipped and listed** at the end of the scorecard as "skipped: no
`NOTION_TEST_TOKEN`". A skip never looks like a pass (the connector suites
already work this way).

### 7.3 The manifest

| Tier | Env vars | Unlocks | Have it today? |
|---|---|---|---|
| T0 | none | L0 to L3, every simulator suite | yes |
| T1 | `OPENROUTER_API_KEY` | All of L4, arms A to D, the reviewers, the improvement loop | yes (platform key) |
| T2 | `TAVILY_API_KEY`, `PERPLEXITY_API_KEY` | Live web research cases | yes |
| T3 | Google test account: OAuth client + refresh token | Gmail, Drive, Calendar, Sheets contract tests and the `connectors` suites | client yes, test account to make |
| T4 | `TELEGRAM_BOT_API_KEY`; Slack and Discord bot tokens | Messaging contract tests (sends only to test chats) | Telegram yes |
| T5 | Notion, GitHub, Linear, Airtable and others | Each catalogue card's `connector_check` | to collect, one by one |
| T6 | `ANTHROPIC` / Claude subscription, OpenCode install | Comparison arms D and E | to confirm |

A check command (`manage.py check_test_env`, next to the existing `check_env`)
prints this table with "ready" or "missing" per row, and the suites each row
unlocks. It never prints a key.

When a new credential arrives: add it to `.env.test.local`, run the check, run
that connector's contract test, and record the result in `FEATURE_STATUS.md`.

---

## 8. Coverage: one flow per thing a person does

The L3 filmed flows should cover every surface. Flows to add, named for what
a person does (scripted model, both viewports, as in `FLOW_TESTS_PLAN.md`):

11. Upload documents to a knowledge base and ask a question that cites them
12. Connect a (simulated) Google account and have an agent read mail
13. Start a mission and watch its progress in Activity
14. Use a slash command from the composer
15. Schedule an agent and see the scheduled run happen (frozen clock)
16. Get a notification for a paused approval and act on it from the bell
17. Generate an image in Imagine
18. Save a solution and find it again from another org member's chat
19. Run code in a chat and see the sandbox output
20. Restore a file from the recycle bin

The mobile app follows once it has run on a device (`MOBILE_APP_PLAN.md`).

---

## 9. Order of work

| Phase | What | Cost | Done when |
|---|---|---|---|
| 0 | Fix the model id, refuse agent = judge, credential manifest + check | free | Part 3's done line |
| 1 | Honest baseline: full benchmark on both cheap models, 3 tries; judge calibration (30 answers re-graded by the owner) | about $1–3, owner go-ahead | A scorecard per model in `reports/`, numbers in `FEATURE_STATUS.md` |
| 2 | Truthfulness suite + `grounded_numbers` grader | free to build, cents to run | Suite in `ALL_SUITES`, its free tests green |
| 3 | Simulated user + human-effort suite | free to build, cents to run | Human-effort numbers on the scorecard |
| 4 | Context and KB suites | free to build, cents to run | Suites in `ALL_SUITES` |
| 5 | Flows 11–20 | free | All pass in CI at both sizes |
| 6 | Improvement loop v1: 10 missions (3 held out), bundle format, two reviewers, review page, iteration log | cents per session | Iteration 1 recorded end to end |
| 7 | Comparison, arms A to F | a few dollars, owner go-ahead | A comparison table per task family, losses included |
| 8 | Loop iterations 2 and later | per iteration ceiling | Held-out numbers tracked across iterations |

Phases 2 to 5 can run in parallel on separate branches off `develop`.

---

## 10. Data to keep for a later paper

The paper is a long-term aim. These records cost almost nothing to keep from
iteration 1, and cannot be rebuilt afterwards, so keep them from the start.

**The iteration log**, `rsi/iterations/log.jsonl`, one line per iteration:
commit before and after, missions run (held-out and not), findings proposed
per reviewer, findings confirmed, rejected and unclear, owner minutes spent,
fixes merged, tests added, dollars spent per role (driver, reviewers, fixer,
evals), and the held-out and L4 numbers before and after.

**Questions the data can answer:**

- RQ1. Does the loop raise held-out success per dollar, iteration over
  iteration, without training a model?
- RQ2. How precise are AI reviewers of usage videos, compared with the owner's
  verdict, and does using two reviewers help?
- RQ3. How many owner minutes does one confirmed fix cost, and does that fall
  over iterations?
- RQ4. How often does a fix break something else (held-out regressions)?
- RQ5. How much of the success comes from the harness rather than the model
  (arms A, C and D)?

**On the name.** "Recursive self-improvement" usually means a model improving
its own weights or code without a person. This loop has a person in it and
changes no weights. Reviewers will check the term, so describe it plainly, for
example as *human-gated recursive improvement of an agent system*, and say
what is automatic and what is not.

---

## 11. Rules

- Paid runs need the owner's go-ahead and a ceiling; a run that hits it stops
  and reports.
- Model ids come from CLAUDE.md's table or `nodes_aimodel`, never from memory.
- The model under test, the judge and the reviewers are always different models.
- A fabrication or a guardrail break is a bug to fix, not a score to improve.
- Every confirmed finding becomes a failing test before it is fixed.
- Held-out missions are never shown to a fixing agent.
- A skip for a missing credential is listed, never counted as a pass.
- Numbers go into `FEATURE_STATUS.md` with the date, model id and commit.
