# One command to a working local world

Status: Phases 1–3 built 2026-12-10 on `feature/dev-setup` (parent-completed after the lead session died on a network error; `core/tests/test_dev_setup.py` 18 passed). Phase 4 (mock mode) deferred — only worth it if UI work needs a backend-free mode. `check_env` is shared with `DEPLOY_PIPELINE_PLAN.md` Phase 3: `scripts/deploy.sh` step 0 calls it.

## Why

Onboarding is one of the weaknesses named on 2026-12-09. Today a new person
reads `START_HERE.md` §3, makes a venv, copies `.env.example`, fills in keys,
migrates, seeds by hand, and starts three or four processes. Settings errors
show one at a time. The pattern comes from
`learning/17_learnings_from_examsetu.md` §5–§6.

## What exists

- `Backend/scripts/seed_demo.py`, `seed_runs.py`, `seed_improve.py`,
  `seed_notion_dev.py`: separate seeds, each for one purpose.
- `docker compose up --build` (SQLite + Redis) and `--profile async`.
- `settings/local.py` reads `Backend/.env.local`; a missing
  `CREDENTIAL_ENCRYPTION_KEY` raises `ImproperlyConfigured` at import.

## Phases

### Phase 1: settings checked all at once

- `manage.py check_env` (shared with `DEPLOY_PIPELINE_PLAN.md` Phase 3): lists
  every required setting that is missing or malformed, with what it is for and
  where to get it, then exits non-zero. Required vs optional comes from one
  table, not from scattered `os.environ` reads.
- A CI step runs it against `.env.example` so the example never drifts.

### Phase 2: `dev up`

One script per platform (`scripts/dev.ps1` and `scripts/dev.sh`):
- `dev up`: make the venv if missing, install, generate the two local keys if
  `.env.local` lacks them (Fernet key, secret key), migrate, seed, start the
  backend and the web app, wait for both to answer, print the URLs and the
  demo logins.
- Switches: `-NoDocker` (no Redis; in-memory channels), `-Fresh` (drop and
  reseed the local database), `-Mock` (web app only, no backend; see Phase 4).
- Writes process ids and log paths so `dev down` stops exactly what it started.

### Phase 3: one seed for a believable world

- `manage.py seed_world`: replaces the scattered seeds for local use. Users per
  role (owner, org admin, curator, member), agents from three template packs,
  a finished run with steps, one paused approval, one scheduled agent, files in
  folders, a knowledge base, one org solution. All dates relative to today.
- `docs/DEMO_LOGINS.md` (local only, generated): who to sign in as to see what.
- A smoke command that opens every main page as each role through the API and
  fails on any 5xx.

### Phase 4: mock mode for the web app (optional)

Run the web app with no backend, using recorded API responses, for UI work and
for screenshots. Only if `FLOW_TESTS_PLAN.md` chose the real-backend route and
UI work still needs a backend-free mode.

## Rules

- No real keys in any seed or script. The local `.env.local` stays ignored.
- The seed never runs against a non-local database (refuse unless `DEBUG` and
  a local DB engine/host).

## Done when

A fresh clone reaches a signed-in, seeded app with one command on Windows, and
`check_env` names every missing setting at once.
