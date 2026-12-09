# A deploy that cannot half-fail, with backups off the server

Status: proposed 2026-12-09. **Phases 2–3 code done 2026-12-10** (branch
`feature/deploy-pipeline`, not merged, not deployed, no production change):
`scripts/deploy.sh` implements the fixed order below with `--dry-run`, the
backend image ships `pg_dump` so step 1's `backup_db` works on Postgres,
`boot` keeps its migrate (see Phase 2 note), the tracked prod compose pins
`DEBUG`/`CORS_ALLOW_ALL_ORIGINS` to `False`, and `.env.example` is labelled
local-only. **Phase 1 (off-server backups, bucket, cron, disk snapshots,
restore test) is awaiting the owner's go-ahead** and nothing in it has been
touched. Phase 3's `check_env` command itself lands via `feature/dev-setup`;
this branch only calls it (step 0 locally, again in the step-3 one-off
container against the production env). Every step that touches production
still needs the owner's go-ahead at the time it is done.

## Why

Production is one small server (GCP e2-medium, 2 vCPU, 4 GB, shared with
another project). Its database dumps and uploads never leave that disk, and the
dumps are world-readable. A deploy is a manual checklist (`DEPLOYMENT.md` §2–§4).
A bad disk loses everything; a migration that fails half-way leaves the app
down until someone restores by hand. The pattern below comes from
`learning/17_learnings_from_examsetu.md` §4.

## What exists

- `manage.py backup_db` can already upload to S3 when `BACKUP_S3_BUCKET` is set
  (`BACKUP_S3_PREFIX`, `BACKUP_KEEP`), and needs `boto3`.
- `~/aiaas/pg_backup.sh` runs nightly from cron and writes to the VM's disk.
- Images are built on the dev machine and pushed (`kaushaljainai/aiaas-backend`);
  `manage.py boot` migrates and seeds on container start.
- A deploy gate (benchmark smoke run) on the dev machine, `DEPLOYMENT.md` §2.

## Phases

### Phase 1: backups that leave the server (do first)

1. Pick the bucket: a GCS bucket in the same project (the VM is on GCP), read
   through the S3-compatible API or with a small GCS path in `backup_db`.
   Lifecycle rule: keep 30 dailies.
2. Make the nightly dump call `manage.py backup_db` (or upload after
   `pg_backup.sh`), and copy `backend_media` (uploads) with `gsutil rsync`.
3. `chmod 600` the dumps and `700` the folder (OPEN_WORK: "Backups are
   world-readable").
4. A weekly disk snapshot schedule on the boot disk.
5. **A restore test**: restore the latest off-server dump into a local Postgres
   and sign in. Write the date in `DEPLOYMENT.md` §7. A backup never restored
   is not a backup.

### Phase 2: immutable images and a fixed deploy order

- Tag each image with the git commit (`<sha>`), never only `latest`. Record the
  deployed tag in a file on the VM.
- Deploy order, as one script (`scripts/deploy.sh`, run from the dev machine):
  1. Dump the database (off-server, Phase 1) and print the backup id.
  2. Pull the new image.
  3. Run migrations as a one-off container (`manage.py migrate`), not inside
     `boot`. Stop here if it fails; the old app is still running.
  4. Start the new app container.
  5. Health check (`/api/health/` or the existing checks in §9) until it
     passes, with a time limit. If it fails, start the previous tag again.
- Rollback = run the script with the previous tag. A migration is undone only
  by restoring the dump (keep migrations forward-only).

Built (2026-12-10, code only): `scripts/deploy.sh` from the dev machine —
step 0 `check_env` (local call), step 1 `backup_db` in the running backend
printing the backup id, step 2 pull the three images by SHA tag and write a
compose override pinning them (the server compose file is never edited, and
the repo prod file with its own TLS service is never run on the shared VM),
step 3 `check_env` + `migrate` as one-off containers (stop on failure, old
app still running), step 4 start backend/frontend/sandbox only, step 5 health
check with a timeout and automatic rollback to the previous tag, then record
the tag in `~/aiaas/.deployed-tag`. `--dry-run` prints every command and
executes nothing. The pure tag logic (`valid_tag`, `parse_tag_file`,
`resolve_tags`) is sourceable and tested (`workflow_backend/tests/
test_deploy_script.py`, plus `bash -n` and a manual dry-run; shellcheck was
not available on the dev machine). `manage.py boot` was **not** stripped of
its migrate: local compose has no other migrate step and a crash restart
must never serve against an unexpected schema, so boot's migrate stays as
the safety net and the step-3 one-off is the deploy-time source of truth
(DEPLOYMENT.md §4). One transition note: step 1 needs `pg_dump` in the
*running* backend image (now installed by the Dockerfile); an older running
image stops at step 1, safely, and is deployed past by hand once (DEPLOYMENT.md §3).

### Phase 3: settings checked before start

- A `manage.py check_env` that reads every setting the deployment needs and
  reports **every** missing or malformed value at once, then exits non-zero.
  Run it as step 0 of the deploy script and in CI against `.env.example`.
- Fix the leftovers in OPEN_WORK "Production": `.env` still sets `DEBUG` and
  CORS to True (compose overrides them; fix the file), and plan the
  `SECRET_KEY` rotation (it logs everyone out: do it in a quiet hour, announce
  it).

Built here (2026-12-10, tracked files only): `docker-compose.prod.yml` now
pins `CORS_ALLOW_ALL_ORIGINS: "False"` in `environment:` next to the existing
`DEBUG: "False"` pin — the settings default alone did not win, because the
server `.env` arrives via `env_file` and set it `True` (see DEPLOYMENT.md §5).
`Backend/.env.example` is labelled a local-development template, not the
production env. The server's real `.env` is **not** edited by any of this; it
remains an owner step, as does the `SECRET_KEY` rotation, whose quiet-hour
plan is now written in DEPLOYMENT.md §5. Nothing has been rotated.

### Phase 4: previews per pull request (optional)

Build the web app per pull request and publish it to a bucket prefix, with the
URL posted on the PR, removed on close. Pairs with the filmed flows
(`FLOW_TESTS_PLAN.md`). Only worth it once there are reviewers other than the
owner.

### Phase 5: CI deploys (later)

Move the build and push into GitHub Actions with short-lived credentials
(workload identity federation, no long-lived keys in secrets). Keep the deploy
itself a manual trigger.

## Rules

- No production change without the owner saying go, each time.
- Never restore into `aiaas-db` except to undo a migration, after a fresh dump.
- The other project on the VM (`ngu-*`, `edge-caddy`) is never restarted by a
  deploy script.

## Done when

Off-server dumps and uploads exist and one restore has been tested; a deploy is
one script that backs up, migrates, starts and health-checks; rollback is one
command; the OPEN_WORK "Production" list is empty.
