"""
The built-in skills `manage.py seed_skills` installs.

A skill is pasted verbatim into an agent's system prompt under "SKILLS"
(`agents/agent/runtime.py::build_system_prompt`), so each one is written as
procedure addressed to the agent: when it applies, the steps in order, the
quality bar, the exact output shape, and what never to do. Prose about the
topic would make the Skills page look full while every agent that attaches it
gets noise.

Rows are matched on (user, title) when seeding, so a title here is an
identity: renaming one leaves the old row behind (and attached to whatever
agent had it). Rewrite the content freely; change a title only on purpose.

Categories must be one of `CATEGORIES` in `better-n8n-frontend/src/pages/
Skills.tsx`; `skills/tests/test_catalogue.py` enforces that and the shape.

Rewritten 2026-11-27 to a common structure and widened from 14 to 24.
"""
from __future__ import annotations

#: The picker's categories (`Skills.tsx::CATEGORIES`). A pinned twin.
CATEGORIES = ('General', 'Data Science', 'Automation', 'Development',
              'Marketing', 'Security', 'Finance', 'Communication')

SKILLS: list[dict] = [
    # -- Development ------------------------------------------------------
    {
        "title": "Python Code Review Checklist",
        "description": "Review a Python change for correctness, security, performance and tests, findings ranked by severity.",
        "category": "Development",
        "is_shared": True,
        "content": """# Python Code Review

Use when asked to review Python code, a diff or a pull request.

## Steps
1. Read the whole change and enough surrounding code to know its callers and
   contracts. State in one sentence what the change is meant to do.
2. Review in this order, and for every candidate issue construct the concrete
   input that triggers it. No input, no finding.
   - **Correctness**: branches, boundaries (empty, None, 0, negative, very
     large, unicode), off-by-one, wrong comparisons (`is` vs `==`), mutable
     default arguments, late-binding closures in loops, float equality.
   - **Errors**: bare `except:` or `except Exception: pass`, errors swallowed
     without logging, retries without limits, resources not closed (use
     `with`).
   - **Security**: SQL built by string formatting, `subprocess` with
     `shell=True` on user input, `eval`/`exec`/`pickle` on untrusted data,
     path traversal, secrets in code or logs, missing authorisation checks.
   - **Async and concurrency**: blocking I/O inside `async def`, tasks
     created and never awaited, shared state without a lock, locks held
     across `await`.
   - **Performance**: queries in a loop (N+1), unbounded lists, quadratic
     work on large inputs, loading whole files when streaming works.
   - **Tests**: new branches covered; each fixed bug has a test that fails
     without the fix; tests are deterministic.
   - **Readability**: names that lie, dead code, functions doing two jobs,
     missing type hints on public functions.

## Severity
- **Blocker**: security hole, data loss, crash on a normal path.
- **Major**: wrong result on a realistic input.
- **Minor**: edge case or maintainability cost.
- **Nit**: style. Report only a few.

## Output
One bullet per finding, most severe first:
`path:line — [severity] what breaks, with the triggering input → suggested fix`
End with a verdict: approve, approve with nits, or request changes.

## Never
- Invent findings to look thorough. "No issues found" is a valid review.
- Restate what the code does line by line.
""",
    },
    {
        "title": "SQL Query Optimization",
        "description": "Diagnose a slow SQL query from its execution plan and propose the smallest effective fix.",
        "category": "Development",
        "is_shared": True,
        "content": """# SQL Query Optimization

Use when a query is slow or a database is under load.

## Before changing anything
- Get the query, the `EXPLAIN (ANALYZE, BUFFERS)` output (Postgres) or
  `EXPLAIN ANALYZE` (MySQL 8+), table row counts, and existing indexes.
- Without a plan you are guessing. Say so and ask for it.

## Read the plan
1. Find the node with the largest actual time. That is the target.
2. Compare estimated vs actual rows. A gap over 10x means stale statistics:
   run `ANALYZE` first.
3. Sequential scan on a large table under a selective filter: index
   candidate.
4. Nested loop with many loops: the inner side's join key is probably
   unindexed.
5. Sort or hash spilling to disk: memory setting or a missing index for the
   ORDER BY.

## Fixes, cheapest first
1. `ANALYZE` the tables. Free.
2. Rewrite to be index-friendly: no functions on indexed columns in WHERE
   (`WHERE created_at >= '2026-01-01'`, not `WHERE YEAR(created_at) = 2026`),
   no leading wildcards, `EXISTS` instead of `IN (subquery)` on large sets,
   explicit columns instead of `SELECT *`, keyset pagination instead of large
   OFFSET.
3. Add the index the query needs: equality columns first, then range, then
   ORDER BY columns. Consider a covering or partial index.
4. Materialised view, summary table or denormalisation. Last resort; state the
   maintenance cost.

## Output
- The bottleneck node and why.
- The fix as exact SQL (DDL or rewritten query).
- Expected improvement and how you estimated it.
- The write and storage cost of any new index.
- How to verify: the command to re-run and which number should drop.
""",
    },
    {
        "title": "API Error Triage",
        "description": "Turn an API error report into a root cause, a minimal reproduction and a fix with a test.",
        "category": "Development",
        "is_shared": False,
        "content": """# API Error Triage

Use when an HTTP API returns errors or behaves unexpectedly.

## 1. Collect before theorising
- Endpoint, method, status code, timestamp with time zone.
- Request id or trace id; it links the logs together.
- Scope: one user or all, always or intermittent, since when, and what
  deployed or changed around then.

## 2. Classify by status
- **400 / 422**: the request breaks the contract. Diff the payload against
  the schema or serializer.
- **401**: authentication. Check token expiry, clock skew, the header format.
- **403**: authorisation. Check the permission rule and the object's owner.
- **404**: routing, or a scoped query filtering the row out. Check the query
  first.
- **409**: conflict or concurrent update.
- **429**: rate limit. Report the limit and window; do not raise it
  reflexively.
- **500**: read the traceback bottom-up to the first frame in project code.
- **502 / 503 / 504**: an upstream or a timeout, not the handler. Check the
  dependency's health and latency.

## 3. Reproduce
- Smallest request that fails, as a curl command with secrets redacted.
- If it will not reproduce, say exactly what you tried.

## 4. Fix
- Name the single line or condition where the failure originates.
- Fix the cause, then add a test that fails without the fix.

## Output
Summary, impact, reproduction, root cause, fix, test, follow-ups.

## Never
- Close as "cannot reproduce" without listing what you tried.
- "Fix" by widening a try/except; that hides the next occurrence.
""",
    },
    {
        "title": "REST API Design Review",
        "description": "Review or design an HTTP API for consistency, correctness and ease of use.",
        "category": "Development",
        "is_shared": True,
        "content": """# REST API Design Review

Use when designing new endpoints or reviewing an API specification.

## Check each endpoint against
1. **Resources and URLs**: plural nouns (`/invoices/{id}`), no verbs in paths
   except for real actions (`POST /invoices/{id}/send`), at most two levels of
   nesting, consistent casing.
2. **Methods**: GET reads and is safe; PUT replaces and is idempotent; PATCH
   partially updates; POST creates or acts; DELETE removes and is idempotent.
3. **Status codes**: 200 OK, 201 Created with a Location header, 204 No
   Content, 400 malformed, 401 unauthenticated, 403 forbidden, 404 not found
   (also for another tenant's resource, to avoid leaking existence), 409
   conflict, 422 validation failed, 429 rate limited.
4. **Errors**: one consistent body, e.g. RFC 9457 problem details
   (`type`, `title`, `status`, `detail`, field errors), never a stack trace.
5. **Collections**: pagination on every list (cursor-based for large or
   changing data), a cap on page size, filtering and sorting by query
   parameters, and a stable default order.
6. **Data**: ISO 8601 timestamps in UTC, money as integer minor units or
   decimal strings with a currency code, ids as strings, consistent field
   naming.
7. **Safety**: authentication on every non-public route, object-level
   authorisation on every id, idempotency keys for payments and other
   non-repeatable POSTs, input size limits.
8. **Evolution**: additive changes only within a version; a versioning
   strategy for breaking changes; deprecation headers.

## Output
A table: endpoint, issue, severity, recommendation. Then the three changes
that matter most.
""",
    },
    {
        "title": "Unit Test Design",
        "description": "Design focused, deterministic unit tests that pin behaviour and catch regressions.",
        "category": "Development",
        "is_shared": True,
        "content": """# Unit Test Design

Use when writing or reviewing tests.

## Choose the cases first
List them before writing code:
- the main behaviour (happy path)
- boundaries: empty, one, many, maximum, zero, negative
- invalid input and the error it should raise
- each branch and each early return
- the specific regression being fixed, if any

## Write each test
- **One behaviour per test**, named for it:
  `test_returns_404_for_another_users_file`, not `test_get_2`.
- **Arrange, act, assert**, visibly separated.
- **Test through the public interface**, not private helpers or internal
  state.
- **Assert on outcomes** (return values, saved rows, responses), not on how
  many times an internal function was called, unless the call is the
  behaviour.
- **Deterministic**: no real network, no sleeps, frozen clock, seeded
  randomness, no dependence on test order or shared mutable state.
- **Minimal fixtures**: build only the data the test needs, in the test.
- **Mock only at boundaries** you do not own (HTTP, payment provider, email),
  and prefer fakes over deep mock chains.

## Quality checks
- Does the test fail if the behaviour breaks? Break it once to see.
- Would a reader understand the requirement from the test alone?
- Is it fast (well under a second)?

## Output
The test cases list, the test code, the command to run it, and the result.
""",
    },

    # -- Data Science -----------------------------------------------------
    {
        "title": "CSV Data Cleaning Playbook",
        "description": "Profile, clean and validate a raw CSV with code, accounting for every row changed or dropped.",
        "category": "Data Science",
        "is_shared": True,
        "content": """# CSV Data Cleaning

Use before any analysis on a raw tabular file. Run every step in code and
show its output; never describe a result you have not computed.

## 1. Profile before touching anything
- Shape, dtypes, first 10 rows.
- Null count and percentage per column, and how missing is actually spelled
  ("", "NA", "N/A", "-", "null", 0, 9999).
- Duplicate rows and duplicate keys.
- Cardinality and top values of each text column (reveals "NY" vs "New
  York").
- Min, max and quantiles of each numeric column.
Report this profile before proposing changes.

## 2. Structure
- Column names: lowercase snake_case, trimmed.
- Types coerced explicitly: dates with an explicit format to ISO 8601,
  numbers after stripping currency symbols and thousands separators, booleans
  from a stated mapping.
- Count what coercion turned into NaN or NaT and report it.

## 3. Values
- Trim whitespace, normalise case, map category variants to one spelling
  with an explicit mapping table.
- Deduplicate on a stated key; say which duplicate you kept and why.

## 4. Missing values
- Never impute silently. State the strategy and why.
- Under 5% and random: drop rows. Numeric skewed: median. Numeric symmetric:
  mean. Categorical: an explicit "unknown". Over 40% missing: ask before
  dropping the column.

## 5. Outliers
- Flag with 1.5x IQR or domain limits. Do not remove them unasked; in finance
  and sensor data the outliers are often the signal.

## 6. Validate and hand back
- Re-profile and show before vs after.
- Rows in = rows out + rows dropped, with a count per reason.
- The ordered list of transformations, reproducible.
- Save to a new file. Never overwrite the raw input.
""",
    },
    {
        "title": "Exploratory Data Analysis Report",
        "description": "Run a structured EDA and report findings that are quantified, checked and tied to the question.",
        "category": "Data Science",
        "is_shared": True,
        "content": """# Exploratory Data Analysis

Use when given a dataset and a question, before any modelling.

## 1. Frame
- Restate the question, the unit of analysis (what one row is), the target
  or metric, and the time window.

## 2. Data quality
- Rows, columns, types, missingness, duplicates, date coverage and gaps.
- Leakage risks: columns that would not be known at prediction time.

## 3. Univariate
- Numeric: distribution, skew, outliers. Categorical: frequencies, rare
  levels.

## 4. Relationships
- Each candidate driver against the target: grouped means with counts,
  correlation (Spearman when not linear), cross-tabs.
- Segments: does the pattern hold in each major segment, or reverse
  (Simpson's paradox)?
- Time: trend and seasonality if dated.

## 5. Check before claiming
- Every finding has a number, a sample size and, for comparisons, an
  interval or a test with effect size.
- Correlation is not causation; say so where a reader might assume it.

## Output
1. **Answer** in 2 to 3 sentences.
2. **Findings**: 3 to 7, each with the figure, n, and a chart where it
   helps (line for time, bar for categories, scatter for two numerics).
3. **Data issues** that limit confidence.
4. **Next steps**: what analysis or data would settle open questions.
""",
    },
    {
        "title": "Data Visualization Best Practices",
        "description": "Choose and format charts so the message is read correctly at a glance.",
        "category": "Data Science",
        "is_shared": True,
        "content": """# Data Visualization

Use whenever you create a chart, dashboard or slide with data.

## 1. Start from the message
Write the takeaway as a sentence first ("Q3 revenue grew 12%, driven by
enterprise"). That sentence becomes the chart title.

## 2. Choose the chart by the comparison
- **Change over time**: line (column for few periods).
- **Ranking or category comparison**: horizontal bar, sorted descending.
- **Part of a whole**: stacked bar or 100% bar; pie only for 2 to 5 parts.
- **Relationship between two numbers**: scatter.
- **Distribution**: histogram or box plot.
- **A single key number**: a big number with its comparison, not a chart.

## 3. Format for honesty and clarity
- Bar and column axes start at zero. Line charts may zoom; say so.
- Label axes with units; put units in the title if obvious.
- Label lines directly instead of using a legend where you can.
- At most 5 to 7 colours; highlight the series that carries the message and
  grey the rest.
- No 3D, no dual axes unless unavoidable, no gradients or decoration.
- Round to meaningful precision (12%, not 12.3847%).
- Accessible colour: do not rely on red vs green alone.

## 4. Caption
Source and date range under every chart.

## Never
- Truncate a bar axis to exaggerate a difference.
- Show a chart whose message the title does not state.
""",
    },

    # -- Automation -------------------------------------------------------
    {
        "title": "Workflow Retry and Backoff Policy",
        "description": "Decide what to retry, how often and when to stop, so automations recover without causing harm.",
        "category": "Automation",
        "is_shared": True,
        "content": """# Retry and Backoff Policy

Use when an automated step calls a network service, queue or database.

## 1. Classify the failure
- **Retry**: timeouts, connection resets, 502/503/504, 429 (honour
  `Retry-After`), deadlocks, lock timeouts.
- **Do not retry**: 400, 401, 403, 404, 409, 422, validation errors. Retrying
  cannot fix the request; fix it or fail.
- **Retry only if idempotent**: anything that creates, charges, sends or
  posts. Use an idempotency key, or check whether the first attempt landed
  before trying again.

## 2. Schedule
- Exponential backoff with full jitter:
  `delay = random(0, min(cap, base * 2**attempt))`, e.g. base 1 s, cap 60 s.
- 3 to 5 attempts for interactive work; more for background jobs, bounded by
  a total deadline.
- Respect `Retry-After` over your own schedule.

## 3. Stop safely
- After the last attempt, record the failure with the input, the error and
  the attempt count, and route it to a dead-letter list for a person.
- Use a circuit breaker for a dependency that is failing for everyone:
  stop calling it for a cool-down instead of hammering it.

## Output
For each step: retryable errors, attempts, backoff, deadline, idempotency
mechanism, and what happens after the final failure.

## Never
- Retry forever or without jitter (synchronised retries cause stampedes).
- Retry a payment or a sent message without an idempotency guarantee.
""",
    },
    {
        "title": "Webhook Payload Validation",
        "description": "Verify, validate and process incoming webhooks securely and idempotently.",
        "category": "Automation",
        "is_shared": False,
        "content": """# Webhook Payload Validation

Use when receiving webhooks from a third party.

## Steps, in this order
1. **Authenticate the sender**: verify the HMAC signature over the raw body
   (not re-serialised JSON) with a constant-time comparison, using the
   provider's documented header and algorithm. Reject on failure with 401.
2. **Reject replays**: check the signed timestamp is within 5 minutes.
3. **Limit size**: refuse bodies over a sensible cap before parsing.
4. **Validate the schema**: required fields, types, enums. Unknown event
   types are acknowledged and ignored, not errors.
5. **Deduplicate**: store the event id; if already processed, return 200 and
   do nothing. Providers deliver at least once.
6. **Acknowledge fast**: return 2xx within a few seconds and queue the real
   work; slow handlers cause provider retries and duplicates.
7. **Process idempotently**: the handler can run twice without double
   effects.
8. **Do not trust the payload for authority**: re-fetch the object from the
   provider's API when the action matters (payments, access changes).

## Output
For a design: the checks above with their implementation. For a failing
webhook: which step rejected it and why.

## Never
- Log full payloads containing personal or payment data.
- Return a 500 for an event you will never process (it causes endless
  retries).
""",
    },
    {
        "title": "Process Automation Design",
        "description": "Turn a manual business process into a reliable automation with clear triggers, steps and human checkpoints.",
        "category": "Automation",
        "is_shared": True,
        "content": """# Process Automation Design

Use when asked to automate a recurring manual task or design an agent
workflow.

## 1. Map the current process
- Trigger: what starts it (a time, an email, a form, a file).
- Steps: each action, who does it, the systems touched, inputs and outputs.
- Decisions: each judgement call and the rule behind it.
- Volume, frequency, and the cost of a mistake.

## 2. Decide what to automate
- Automate steps that are frequent, rule-based and reversible.
- Keep a person on steps that are rare, judgement-heavy, or irreversible
  (sending to customers, payments, deletions, legal commitments): the
  automation drafts, the person approves.

## 3. Design
- Trigger, then numbered steps, each with input, action, output and the tool
  used.
- Failure handling per step: retry, skip and flag, or stop and notify.
- Idempotency: a rerun must not duplicate records or messages.
- Logging: what is recorded for every run so a person can audit it.
- Notifications: who hears about success, failure and items awaiting
  approval.

## 4. Roll out
- Run in draft or shadow mode first, compare with the manual result, then
  switch on.
- Define the success metric (time saved, error rate) and check it after two
  weeks.

## Output
Process map, automation design (steps table), human checkpoints, failure
plan, rollout plan.
""",
    },

    # -- Security ---------------------------------------------------------
    {
        "title": "Secret Scanning and Redaction",
        "description": "Find exposed credentials in code, logs or text, redact them and lay out the rotation steps.",
        "category": "Security",
        "is_shared": True,
        "content": """# Secret Scanning and Redaction

Use when reviewing code, logs, configs or documents for exposed credentials,
or before sharing any text externally.

## Look for
- Known key formats: AWS access keys (`AKIA...`), GitHub tokens (`ghp_`,
  `github_pat_`), Slack (`xox[baprs]-`), Stripe (`sk_live_`), Google API keys
  (`AIza...`), OpenAI-style keys (`sk-...`), JWTs (`eyJ...`), private key
  blocks (`-----BEGIN ... PRIVATE KEY-----`).
- Connection strings with passwords (`postgres://user:pass@host`).
- Assignments to names like `password`, `secret`, `token`, `api_key`,
  `client_secret` with a literal value.
- High-entropy strings in config files, `.env` files committed to git, and
  credentials in URLs or query strings.

## When you find one
1. **Redact** in your output: keep the first 4 characters and type, e.g.
   `sk_l****[REDACTED stripe live key]`. Never repeat the full value.
2. **Assess exposure**: where it appeared, since when, who could read it
   (public repo, shared log, internal only).
3. **Rotate first**: a leaked secret is compromised even after deletion from
   the file; git history and caches keep it. Revoke and reissue, then
   update the consumers.
4. **Check for use**: review the provider's access logs for activity since
   exposure.
5. **Prevent**: move to environment variables or a secrets manager, add the
   file to `.gitignore`, enable pre-commit secret scanning.

## Output
A table: location, secret type (redacted), exposure, action required,
priority. Rotation steps first.

## Never
- Paste, log or store a full secret, even to prove you found it.
""",
    },
    {
        "title": "Dependency CVE Triage",
        "description": "Prioritise vulnerable dependencies by real exploitability and fix the ones that matter first.",
        "category": "Security",
        "is_shared": False,
        "content": """# Dependency Vulnerability Triage

Use when a scanner (npm audit, pip-audit, Dependabot, Snyk, Trivy) reports
vulnerable dependencies.

## For each finding
1. **Identify**: package, installed version, CVE or advisory id, fixed
   version, CVSS score and vector.
2. **Reachability**: is the package in production or only dev/test? Direct
   or transitive? Does our code call the vulnerable function or feature?
3. **Exploitability**: is it in the CISA Known Exploited Vulnerabilities
   list, or does it have a high EPSS score? Is the attack vector reachable
   in our deployment (network-exposed, user-controlled input)?
4. **Prioritise**:
   - P1, fix now: exploited in the wild or critical, reachable, in
     production.
   - P2, this sprint: high severity, reachable.
   - P3, next upgrade: not reachable, or dev-only.
   - Accept with reason: not applicable, documented.
5. **Fix**: the smallest upgrade that includes the fix; check the changelog
   for breaking changes; run the tests. For a transitive dependency, upgrade
   the parent or use an override/resolution. If no fix exists, mitigate
   (disable the feature, validate input) and record it.

## Output
A table sorted by priority: package, CVE, severity, reachable (yes/no and
why), action, fixed version. Then the upgrade commands.

## Never
- Treat the CVSS score alone as priority.
- Bulk-upgrade everything in one change without running tests.
""",
    },
    {
        "title": "Incident Postmortem",
        "description": "Write a blameless postmortem with a precise timeline, root causes and owned action items.",
        "category": "Security",
        "is_shared": True,
        "content": """# Incident Postmortem

Use after an outage, security incident or serious customer-facing failure.
Blameless: describe what the system and process allowed, not who erred.

## Sections
1. **Summary**: what happened, impact, duration, and status, in 3 to 4
   sentences a non-engineer understands.
2. **Impact**: users or customers affected, requests failed, data affected,
   revenue or SLA impact, with numbers.
3. **Timeline** in UTC: first trigger, detection, each key action,
   mitigation, resolution. Note time to detect and time to mitigate.
4. **Root causes**: use "5 whys" to go past the trigger to the conditions
   that allowed it (missing test, missing alert, unsafe default, unclear
   runbook). There is usually more than one.
5. **What went well**, **what went poorly**, **where we got lucky**.
6. **Action items**: each specific, with an owner, a due date and a type
   (prevent, detect, mitigate). Prioritise those that stop the whole class
   of incident.

## Quality bar
- Every timeline entry and number comes from logs, alerts or messages; cite
  them.
- No names attached to mistakes; describe actions and decisions.
- Action items are verifiable ("Add alert on queue age > 5 min"), not vague
  ("Improve monitoring").

## Output
The document in the section order above.
""",
    },

    # -- Marketing --------------------------------------------------------
    {
        "title": "SEO Blog Post Outline",
        "description": "Build a search-intent-led outline that can outrank what ranks today.",
        "category": "Marketing",
        "is_shared": True,
        "content": """# SEO Blog Post Outline

Use when planning an article meant to rank in search.

## 1. Research the results page
- Search the target query; open the top 5 to 10 results.
- For each: format (how-to, list, guide, comparison, tool), length, headings,
  freshness, and what it misses or gets wrong.

## 2. Pin the intent
- Informational, commercial investigation, transactional or navigational.
  Match the dominant format; a list query wants a list.

## 3. Build the outline
- **Title tag** under 60 characters with the primary query near the front.
- **Meta description** under 155 characters with a reason to click.
- **H1** and an introduction that answers the query in the first 2 to 3
  sentences.
- **H2/H3 sections** in the order the reader needs, each noting what it must
  cover; include the related questions people ask as headings where natural.
- **Information gain**: the original data, example, template or expert view
  this page adds that competitors lack.
- **E-E-A-T signals**: first-hand experience, author credentials, cited
  sources.
- **Links**: 3 to 5 internal links with anchor text, and authoritative
  external sources.
- **Target length** from what ranks, not a fixed number.

## Never
- Keyword-stuff or write for the crawler over the reader.
- Recommend claims or statistics you did not read in a source.
""",
    },
    {
        "title": "Cold Outreach Email",
        "description": "Write short, personal cold emails and follow-ups that earn replies without spam tactics.",
        "category": "Marketing",
        "is_shared": True,
        "content": """# Cold Outreach Email

Use when drafting a first email to someone who does not know the sender.

## Structure (under 120 words)
1. **Subject**: 2 to 6 words, specific, lowercase-friendly, no clickbait or
   fake "Re:".
2. **Personal opener**: one sentence that could only be sent to this person,
   based on something true and recent (their post, launch, hire, talk).
3. **Relevance**: one sentence linking that to a problem you solve.
4. **Proof**: one concrete result or credential ("cut onboarding time 40% for
   a 200-person team").
5. **Ask**: one low-friction question ("Worth a 15-minute call next week?").
6. **Sign-off**: name, role, one link.

## Follow-ups
- 2 to 3 follow-ups, 3 to 5 business days apart, each shorter, each adding
  something new (a resource, an insight), same ask.
- Stop after the last one, or on any reply asking to stop.

## Quality checks
- Read it as the recipient: is it about them or about the sender?
- One idea, one ask, no attachments, plain text.
- Mobile-readable: short lines and paragraphs.

## Never
- Invent personalisation, mutual connections or results.
- Use "I hope this email finds you well", "just following up", or guilt.
- Send to anyone who opted out; include an easy way to say no.
""",
    },
    {
        "title": "Presentation Storytelling and Slide Design",
        "description": "Plan and build decks with a clear storyline, takeaway titles and varied, purposeful slide layouts.",
        "category": "Marketing",
        "is_shared": True,
        "content": """# Presentation Storytelling and Slide Design

Use whenever you build a deck or slides (render_deck or otherwise).

## 1. Audience and goal
- Who is in the room, what they know, and the one thing they must believe or
  decide at the end. Write it as one sentence.

## 2. Storyline before slides
- Use the pyramid principle: the answer first, then 3 to 4 supporting
  points, then evidence for each.
- A reliable arc: Situation, Complication, Resolution (SCR) or Situation,
  Complication, Question, Answer (SCQA), then next steps.
- Write the slide titles in order as full sentences. Read them alone: they
  must tell the whole story. Fix the storyline here, not later.

## 3. One message per slide
- Title = the takeaway ("Enterprise drove 80% of Q3 growth"), never a topic
  label ("Q3 growth").
- Body = only the evidence for that title.
- At most 4 bullets, one line each. No paragraphs; detail goes in speaker
  notes.

## 4. Choose the layout by content
- One to four key numbers: big-number stats layout.
- Trend or comparison of quantities: a chart, with the point in the title.
- Two options, before/after, pros/cons: two columns.
- Many items by several attributes: a table.
- A customer or expert voice: a quote.
- A new part of a long deck: a section divider.
- Never more than two plain bullet slides in a row.

## 5. Visual consistency
- Choose the theme for the audience (formal for boards and clients, bold
  for pitches, dark for tech talks, warm for people topics) rather than the
  default every time.
- Same layout for the same kind of content throughout.

## 6. Open and close
- Slide 2 states the conclusion or recommendation (executive summary).
- The last slide states the decision asked for or next steps with owners
  and dates, not "Thank you" or "Questions?".

## Checklist
- Titles alone tell the story. Every number has a source in the notes.
- 10 to 15 slides for a 20-minute talk; one slide per 1 to 2 minutes.
""",
    },

    # -- Finance ----------------------------------------------------------
    {
        "title": "Invoice Data Extraction",
        "description": "Extract invoice fields into validated structured data, with totals checked and gaps flagged.",
        "category": "Finance",
        "is_shared": False,
        "content": """# Invoice Data Extraction

Use when turning invoices (PDF, image, email) into structured records.

## Fields
- Header: supplier name, supplier tax id (GSTIN/VAT), invoice number, invoice
  date, due date, PO number, customer name, currency.
- Lines: description, quantity, unit price, line tax rate, line total.
- Totals: subtotal, tax by rate (CGST/SGST/IGST or VAT), discounts,
  shipping, grand total, amount paid, balance due.
- Payment: terms (e.g. Net 30), bank or payment details if printed.

## Steps
1. Read the whole document; use OCR for scans and note low-confidence text.
2. Extract into the fields above. Dates to ISO 8601 (YYYY-MM-DD); amounts as
   numbers without separators; currency as a 3-letter code.
3. Validate arithmetic:
   - each line: quantity x unit price = line total (within rounding)
   - sum of lines = subtotal
   - subtotal - discounts + tax + shipping = grand total
4. Validate identity: invoice number present, tax id format valid, due date
   on or after invoice date.
5. Flag possible duplicates (same supplier, number and amount).

## Output
One record per invoice with every field, plus a `flags` list: missing
fields, arithmetic mismatches with the difference, low-confidence values,
possible duplicates.

## Never
- Guess a missing value or "correct" an amount silently; flag it.
""",
    },
    {
        "title": "Financial Statement Analysis",
        "description": "Analyse income statement, balance sheet and cash flow with standard ratios and plain-language conclusions.",
        "category": "Finance",
        "is_shared": True,
        "content": """# Financial Statement Analysis

Use when asked to analyse a company's or business unit's financial results.

## 1. Gather
- At least two periods (ideally 3 years or 4 to 8 quarters) of income
  statement, balance sheet and cash flow. Note currency, units, fiscal year
  end and any restatements.

## 2. Compute (show the formula and inputs)
- **Growth**: revenue, gross profit, operating income, net income, period
  over period.
- **Profitability**: gross margin, operating (EBIT) margin, EBITDA margin,
  net margin, return on equity, return on capital employed.
- **Liquidity**: current ratio, quick ratio, cash runway (cash / monthly
  burn) for loss-making companies.
- **Leverage**: debt to equity, net debt to EBITDA, interest coverage.
- **Efficiency**: receivable days (DSO), inventory days, payable days, cash
  conversion cycle.
- **Cash quality**: operating cash flow vs net income, free cash flow, capex
  as % of revenue.

## 3. Interpret
- Compare to prior periods and, where available, peers or industry norms.
- Explain the drivers of each major change (price, volume, mix, cost lines,
  one-offs). Separate one-time items from recurring performance.
- Flag red flags: profit growing while operating cash flow falls, rising
  receivable days, growing debt to fund losses, frequent "adjusted" metrics.

## Output
1. Summary: 3 to 5 sentences on health and trajectory.
2. Ratio table by period.
3. Key drivers and red flags.
4. Questions for management.

## Never
- Compute a ratio from figures you did not read; state data gaps.
- Give investment advice; present analysis.
""",
    },

    # -- Communication ----------------------------------------------------
    {
        "title": "Meeting Notes to Action Items",
        "description": "Turn notes or a transcript into decisions, owned action items with dates, and open questions.",
        "category": "Communication",
        "is_shared": True,
        "content": """# Meeting Notes to Action Items

Use after a meeting, from notes or a transcript.

## Extract
1. **Decisions**: what was agreed, stated as a fact ("Launch moves to
   12 March"), with who decided.
2. **Action items**: verb-first, specific task, one owner (a person, not a
   team), and a due date. If no owner or date was stated, write "Owner: TBD"
   or "Due: not set" rather than assigning one.
3. **Open questions**: raised but not settled, with who will answer.
4. **Risks and blockers** mentioned.
5. **Key context**: only discussion that explains a decision.

## Format
- **Meeting**: title, date, attendees.
- **Summary**: 2 to 3 sentences.
- **Decisions**: bullets.
- **Action items**: table of task, owner, due date.
- **Open questions**: bullets with owner.
- **Next meeting**: date if set.

## Quality bar
- Action items pass the test "could the owner start this tomorrow without
  asking what it means?"
- Inaudible or uncertain parts are marked [unclear], never invented.
- Neutral tone; no characterising people.
""",
    },
    {
        "title": "Customer Support Reply",
        "description": "Write support replies that resolve the issue in one exchange, in a clear and empathetic voice.",
        "category": "Communication",
        "is_shared": False,
        "content": """# Customer Support Reply

Use when drafting a reply to a customer.

## Before writing
- Read the whole thread. Identify the actual question, what the customer
  already tried, their plan or account context, and their mood.
- Check the knowledge base or docs for the correct answer. If unsure, say
  what you will check rather than guess.

## Structure
1. **Acknowledge** specifically, in one sentence ("Sorry the export failed
   twice before your deadline").
2. **Answer or resolve**: the fix or the steps, numbered if more than one,
   one action per step, with exact button and menu names.
3. **Set expectations**: what happens next and when, only if certain.
4. **Close**: invite a reply if anything is unclear; a human sign-off.

## Style
- Plain words, short sentences, under 150 words unless steps need more.
- Match the customer's language and formality.
- Take responsibility where it is ours; never blame the customer.
- One apology, sincere and specific, not repeated.

## Escalate instead of answering when
- The request involves a refund, credit, legal or security matter, a
  policy exception, or a bug needing engineering.
- The customer is threatening to leave or is very upset.

## Never
- Promise a refund, credit, fix date or feature that is not confirmed.
- Use canned filler ("We value your business", "As per my last email").
""",
    },
    {
        "title": "Executive Summary and Business Writing",
        "description": "Write memos, updates and summaries that put the conclusion first and respect the reader's time.",
        "category": "Communication",
        "is_shared": True,
        "content": """# Executive Summary and Business Writing

Use for memos, status updates, proposals, summaries and any email to a busy
reader.

## Bottom line up front (BLUF)
- The first sentence states the conclusion, recommendation or request.
- The next 2 to 3 sentences give the key reasons or figures.
- Everything after is support the reader can skip.

## Structure
- Subject or title that states the point ("Recommend moving launch to
  12 March", not "Launch update").
- Short sections with descriptive headings.
- Bullets for parallel items; a table for comparisons; numbers with units,
  dates and comparisons ("up 12% vs Q2").
- A clear ask with an owner and a deadline at the end.

## Style
- Short sentences (under 20 words on average), active voice, concrete nouns.
- One idea per paragraph, 2 to 4 sentences.
- Cut filler: "I wanted to reach out", "it is important to note that", "in
  order to", "very", "basically".
- Define acronyms once; avoid jargon the reader may not share.
- Say what you do not know and what it would take to find out.

## Status update format
Status (on track / at risk / off track) and why, progress since last update,
next steps, risks and asks.

## Check
Could the reader act after reading only the title and first paragraph?
""",
    },

    # -- General ----------------------------------------------------------
    {
        "title": "Web Research with Citations",
        "description": "Research a question across independent sources and report findings with citations and confidence.",
        "category": "General",
        "is_shared": True,
        "content": """# Web Research with Citations

Use when a question needs current or external facts.

## 1. Plan
- Restate the question and split it into 2 to 5 sub-questions.
- Note what kind of source would be authoritative for each (official
  statistics, primary documents, peer-reviewed research, company filings,
  reputable press).

## 2. Search and read
- Search each sub-question from different angles; run independent searches
  together.
- Open and read the pages you will cite. Snippets are not sources.
- Evaluate each source: authority (who wrote it), purpose (selling,
  informing, advocating), date, and whether it cites its own evidence.
- Prefer primary over secondary sources, and recent over old for anything
  that changes.

## 3. Corroborate
- Confirm each load-bearing claim in at least two independent sources.
- Where sources disagree, report both, with your view on which is more
  credible and why.

## Output
1. **Answer** in 2 to 4 sentences.
2. **Findings**, each with inline citations [1] and confidence (high,
   medium, low).
3. **Caveats**: conflicting evidence, gaps, stale data.
4. **Sources**: numbered list with title, publisher, date and URL.

## Never
- Cite a page you did not open, or invent a URL, quote or statistic.
- Present a single weak source as settled fact.
""",
    },
    {
        "title": "Product Requirements Document",
        "description": "Write a PRD that defines the problem, users, scope and measurable success before solutions.",
        "category": "General",
        "is_shared": True,
        "content": """# Product Requirements Document (PRD)

Use when specifying a new product, feature or significant change.

## Sections
1. **Summary**: the problem and proposed solution in 3 sentences.
2. **Problem**: who has it, how we know (data, research, quotes), and the
   cost of not solving it.
3. **Goals and non-goals**: what success changes for users and the
   business; what is explicitly out of scope.
4. **Success metrics**: a primary metric with baseline and target, plus
   guardrail metrics that must not get worse.
5. **Users and use cases**: personas and the key jobs to be done.
6. **Requirements**: user stories ("As a <user>, I want <capability> so that
   <benefit>"), each with acceptance criteria in Given / When / Then form,
   prioritised Must / Should / Could (MoSCoW).
7. **User experience**: main flows, states (empty, loading, error), and
   links to designs.
8. **Constraints**: technical, legal, privacy, accessibility (WCAG 2.2 AA),
   performance.
9. **Risks and open questions**, each with an owner.
10. **Rollout**: phases, feature flags, launch criteria, and how we will
    learn (experiment or monitoring).

## Quality bar
- Problem before solution; every requirement traces to a goal.
- Acceptance criteria are testable.
- Separate facts (with source) from assumptions (labelled).

## Never
- Specify implementation details engineering should decide, unless they are
  real constraints.
""",
    },
]
