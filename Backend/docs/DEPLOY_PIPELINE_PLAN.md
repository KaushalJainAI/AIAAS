# A deploy that cannot half-fail, with backups off the server

Status: proposed 2026-12-09. Nothing built. Every step that touches production
needs the owner's go-ahead at the time it is done.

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

### Phase 3: settings checked before start

- A `manage.py check_env` that reads every setting the deployment needs and
  reports **every** missing or malformed value at once, then exits non-zero.
  Run it as step 0 of the deploy script and in CI against `.env.example`.
- Fix the leftovers in OPEN_WORK "Production": `.env` still sets `DEBUG` and
  CORS to True (compose overrides them; fix the file), and plan the
  `SECRET_KEY` rotation (it logs everyone out: do it in a quiet hour, announce
  it).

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
