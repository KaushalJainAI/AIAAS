# 17 — What Another Project Does Better: Learnings from ExamSetu

> Source: a read-only study (2026-12-09) of ExamSetu, a separate exam-platform
> project (NestJS-style backend, React web, React Native), compared against the
> weaknesses found in AIAAS's own review the same day.
> Patterns only: no code was copied, and nothing about that project's private
> configuration is recorded here.

---

## The Setup

AIAAS's review on 2026-12-09 found the same problem again and again: a lot is
**built**, but little is **shown working**. Features are tested by unit tests
and then called done without anyone watching them run in a browser or on a
phone. Production is one small server whose backups never leave it. There are
no benchmark numbers. Onboarding is hard.

ExamSetu is a smaller project with a narrower scope, and it handles several of
those problems better. This file lists what to adopt, ranked by how much each
would help AIAAS, and what not to copy.

---

## 1. End-to-end browser tests are the acceptance test, and every run is filmed

**What they do.** A Playwright suite runs the web app against mocked API
responses, with **one spec per user flow**, in two projects: a phone viewport
(390×844) and a desktop one (1280×800). Every test records a video, slowed down
so a reviewer can follow it. A known bug is written as `test.fail()`, so it
shows up as "known bug" and turns green by itself once it is fixed. Each run
writes a bug list with steps, expected result, actual result and the video.

**Why it is good.** "Done" means "here is the video of it working". A reviewer
can watch a flow without running anything, and known bugs are written down
without breaking the build.

**For AIAAS.** This is the direct fix for "built, not checked by hand". AIAAS
already has a Playwright layout spec (`mobile-layout.spec.ts`); grow it into one
spec per flow (send a chat message, approve a tool call, run an agent, undo a
change), both viewports, `video: 'on'`, known bugs as `test.fail()`, videos
uploaded as CI artifacts rather than committed. Run it in CI, not by hand (see
"What not to copy").

## 2. Architecture rules are tests

**What they do.** Tests read the source and fail when a rule is broken:
features are reached only through their `index`, infrastructure never imports
features, only the config module reads environment variables, every route
declares whether it is public, logged-in-only or permission-gated, and every
write to an audited table goes through the audit writer. Another test replays
the migrations and checks the seeded roles against the contract.

**For AIAAS.** AIAAS already does this for import layers (`.importlinter`,
`test_import_contracts.py`) and for "no model fakes". Add two more of the same
kind: every DRF view declares a permission class, and writes to journaled
models go only through `logs/changes.py`. Keep the list short; each rule should
be one a reviewer would otherwise have to catch by eye.

## 3. One generated API contract for every client

**What they do.** The API schema is a package. Snapshot tests pin it, a test
fails when the published OpenAPI file is stale, and the web typecheck fails when
a new error code has no translated message.

**For AIAAS.** The web and phone apps both call the same API, and the phone app
copies request bodies by hand. Generate one TypeScript package from the DRF
schema (drf-spectacular), commit it, and fail CI when it drifts. (A session
started building exactly this on 2026-12-09: `contract/`.) Do it locally, not by
pulling the contract from a remote, so a change is visible before it is pushed.

## 4. A deploy pipeline that cannot half-fail

**What they do.**
- Every image is tagged with the commit and run attempt, so a tag is never
  reused and rollback means "deploy the previous tag".
- A deploy is never cancelled part-way.
- The order is fixed: back up the database and record the backup id, run
  migrations as their own one-off step (forward-only, under a lock), start the
  new app only after that succeeds, and move traffic only after a health check
  passes.
- Every pull request gets its own preview URL of the web app, removed when the
  PR closes.

**For AIAAS.** This closes "backups never leave the VM" as a side effect: the
pre-migration dump goes to object storage (`BACKUP_S3_BUCKET` already exists in
`manage.py backup_db`). Add the separate migrate step, immutable tags, the
health gate, and PR previews, which pair with the videos from §1.

## 5. Settings are validated at boot

**What they do.** One schema validates every environment variable; the server
refuses to start on a bad value and lists every problem at once. Only the
config module reads the environment, and a CI step checks each environment's
file. They added this after a test build shipped pointing at the wrong API.

**For AIAAS.** Settings are read across `settings/base.py`, `thresholds.py` and
a few modules. A boot check that names every missing or malformed value at once
(instead of the first `ImproperlyConfigured`) plus a `check-env` CI step is a
small change with a large payoff on the next deploy.

## 6. One command to a working local world

**What they do.** One script starts the backend (with switches to rebuild,
migrate or skip Docker) and waits for health; another starts the UI in mock mode
with no backend at all. A seed script rebuilds the local database with dates
relative to today, a role sheet lists the test logins, and a smoke script opens
every main screen as each role and must finish with "no server errors". Cache
and state run on separate Redis instances, each with its own eviction policy.

**For AIAAS.** Onboarding is one of the named weaknesses. A `dev up` script, a
seed command (`scripts/seed_demo` is a start), a sheet of demo logins, a mock
mode for the web app and a per-role smoke run would make the app something a
new person can open in minutes.

## 7. Decisions and status are written as tables

**What they do.** Decision records compare the options in a table, each tried
for real, with why each was rejected and the known limitation of the choice. A
feature index lists every feature with its status, and a spec index has
"spec says / built / decided in" columns, so a doc cannot quietly disagree with
the code. Every piece of work ends with proof: numbers, a PR, a video link.

**For AIAAS.** `DESIGN_HISTORY.md` already holds the decisions. What is missing
is the one-page **status** view: a feature table with "built / checked by hand /
deployed / proof" columns. Most AIAAS features would show "built" and nothing
else, which is exactly the point.

## 8. Permissions come from the server, in one place

**What they do.** A permission says what a role may do; reach says which
records. A record out of reach is a 404, not a 403. The UI reads permissions
only from one `/me` call, checks them with one `can()` function, and never
checks a role name in feature code.

**For AIAAS.** The 404 rule already holds ("unknown and foreign ids get the same
404"). The single `can()` in the frontend, fed by one endpoint, is the part to
adopt; it is also the base that SSO and team roles would build on.

## 9. Capacity and alerts are written down before load testing

**What they do.** Every error response is RFC 9457 Problem Details with a
request id, checked by a test. An operations doc gives pool sizes, queue limits
and timeouts as starting numbers to confirm, and an alert table gives severity
for each condition, including what must never page anyone.

**For AIAAS.** AIAAS has no benchmark or load numbers. Writing the capacity doc
first (what to measure, the target, the alert) turns the next paid run into a
check against stated numbers instead of an open-ended look.

---

## What not to copy

- **Verification that waits for the end.** Running the full e2e suite only by
  hand, and only before a release, lets "done" drift away from "works". Run the
  flow tests in CI on every change.
- **Evidence outside the repo.** Test specs on side branches and videos in a
  shared drive get lost. Keep specs and the reporter in the repo and the videos
  as CI artifacts.
- **Ever-growing log files as docs.** An append-only state file reached
  hundreds of lines and stopped being read. Keep state short and current, and
  put history in dated entries (as `DESIGN_HISTORY.md` does).
- **Convenience settings that outlive their purpose.** Demo logins, long-lived
  deploy keys and secrets written by hand on a server are all fine for a day and
  dangerous for a year. Prefer short-lived CI credentials and switches that
  default to off.

---

## The Lesson

The gap between AIAAS and a smaller, more mature project is not features. It is
**proof**: a video of each flow, a deploy that backs up before it migrates, a
table that says which features were actually checked. The quickest wins, in
order, are §1 (filmed flow tests), §4 (the deploy pipeline, which also fixes
backups) and §6 (one command to a working local world).
