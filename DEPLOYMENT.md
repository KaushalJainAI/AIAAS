# Deployment Runbook

How to build, deploy, roll back and back up AIAAS. For what each part is, read [INFRASTRUCTURE_SIMPLE_GUIDE.md](./INFRASTRUCTURE_SIMPLE_GUIDE.md). For every environment variable, read [Backend/.env.example](./Backend/.env.example). Open items are listed in [Backend/docs/OPEN_WORK.md](./Backend/docs/OPEN_WORK.md).

---

## 1. Prerequisites

**Dev machine**
- Docker with the Compose plugin, and a Docker Hub login that can push `kaushaljainai/aiaas-*`.
- The SSH key for the VM.
- A benchmark account with an OpenRouter key (used by the deploy gate in §2).

**Production VM**
- Google Cloud Compute Engine, `e2-medium` (2 vCPU, 4 GB RAM).
- The VM is **shared with another project** (NGU, containers `ngu-*`). Both share the 4 GB. Run compose from `~/aiaas` only, so a deploy never recreates `ngu-*` or `edge-caddy`.
- A **reserved static** external IP. An ephemeral IP changes when the VM stops, and then DNS points nowhere.
- Firewall: inbound TCP 80 and 443, plus SSH. Nothing else is public.
- DNS: `aiaas.kaushaljain.com` resolves to the VM's IP (`nslookup aiaas.kaushaljain.com`). `ALLOWED_HOSTS` in the server's compose file holds the same IP, so change both if it changes.
- Layout: `~/aiaas` holds `docker-compose.yml`, `.env` and `pg_backup.sh`. `~/edge` holds the shared `edge-caddy` proxy and its `Caddyfile`.
- `.env` holds `CREDENTIAL_ENCRYPTION_KEY`. Keep a copy **off the VM**. Without that key, a restored database's stored credentials cannot be read.

The server's `~/aiaas/docker-compose.yml` is the repo's `docker-compose.prod.yml` without its `caddy` service. Edit the server file in place. Do not copy the repo file over it, and do not run the repo file on the VM: its `caddy` service would fight `edge-caddy` for ports 80 and 443.

---

## 2. Build and Push (dev machine)

Nothing is built on the VM. Run the deploy gate first. It runs on the dev machine against the dev database, never on the production box:

```bash
cd Backend
pytest -q
python manage.py benchmark run --tier smoke --gate --user <benchmark account>
```

Build the three images and tag each with `:latest` and the git SHA. The SHA tag is what you roll back to — and it is the only tag the deploy script (§3) will deploy. `:latest` is still pushed by the commands below for the manual fallback, but a scripted deploy never pulls or starts it.

```bash
SHA=$(git rev-parse --short HEAD)
docker build -t kaushaljainai/aiaas-backend:latest ./Backend
docker build -t kaushaljainai/aiaas-sandbox:latest ./Backend/sandbox_service
docker build -t kaushaljainai/aiaas-frontend:latest ./better-n8n-frontend
# Optional, only for the OpenCode free-models provider (off by default):
docker build -t kaushaljainai/aiaas-opencode:latest ./opencode_service

for img in aiaas-backend aiaas-sandbox aiaas-frontend; do
  docker tag kaushaljainai/$img:latest kaushaljainai/$img:$SHA
  docker push kaushaljainai/$img:latest
  docker push kaushaljainai/$img:$SHA
done
```

- The optional `aiaas-opencode` image is **not** deployed by `scripts/deploy.sh` (which names only backend/frontend/sandbox). To enable the OpenCode free-models provider on the VM: push the image by hand, set `OPENCODE_FREE_ENABLED=True` and the same `OPENCODE_SERVER_PASSWORD` in the server `.env` and the backend env, then `docker compose --profile opencode-free up -d opencode`. Leave it off unless you mean it — one server is one shared daily free bucket. See `Backend/docs/OPENCODE_FREE_PROVIDER_PLAN.md` §6.
- The frontend needs no build arguments. It calls `/api` and `/ws` on its own origin, and nginx forwards them.
- The backend image ships `pg_dump` (the `postgresql-client` package, Backend/Dockerfile) so that step 1 of the deploy script can run `manage.py backup_db` against the production Postgres from inside the backend container. Images built before that line refuse that step; see the transition note in §3.
- The VM is x86-64. For an ARM machine, use `docker buildx build --platform linux/amd64,linux/arm64 --push`.
- The deploy gate above (`pytest`, then the benchmark smoke run) is **not** run by `scripts/deploy.sh`. Run it here, every time, before building.

---

## 3. Deploy

One script, run from the dev machine, in a fixed order (`scripts/deploy.sh`, DEPLOY_PIPELINE_PLAN Phase 2):

```bash
SHA=$(git rev-parse --short HEAD)
scripts/deploy.sh --dry-run --tag "$SHA"   # review the exact commands; executes nothing
scripts/deploy.sh --tag "$SHA"             # the deploy itself
```

| Step | What it does | If it fails |
|---|---|---|
| 0 | `python manage.py check_env` on the dev machine (call only — the command lands via `feature/dev-setup`) | Nothing on the VM is touched yet. |
| 1 | `python manage.py backup_db` in the running backend; prints the backup id (`Wrote /app/data/backups/db-backup-…`) | Deploy stops. The old app is still running. |
| 2 | Pull `aiaas-backend` / `aiaas-frontend` / `aiaas-sandbox` by the git-SHA tag (never `latest`), then write `~/aiaas/docker-compose.deploy.yml`, an override pinning those tags. The server compose file is not edited. | Deploy stops. The old app is still running. |
| 3 | `check_env`, then `migrate`, as one-off containers (`compose run --rm backend …`) from the new image | Deploy stops. The old app is still running. A partly-applied migration is undone only by restoring the step-1 dump (§8). |
| 4 | `docker compose up -d backend frontend sandbox` with the override | Go to step 5's health check; do not wait for it to recover on its own. |
| 5 | Poll `GET /api/health/` inside the backend for up to `DEPLOY_HEALTH_TIMEOUT_SECONDS` (default 180). On timeout, start the previous tag again. On success, record the tag in `~/aiaas/.deployed-tag` (line 1: current, line 2: previous). | Automatic rollback to the recorded previous tag (§8). |

Every remote command runs compose from `~/aiaas` with `-f docker-compose.yml -f docker-compose.deploy.yml` and names only the `backend`, `frontend` and `sandbox` services. It never restarts the other project (`ngu-*`) or the shared `edge-caddy`, and it never runs the repo's `docker-compose.prod.yml` on the VM (that file's own TLS service would fight `edge-caddy` for ports 80/443). Host, key, remote directory and timeout are overridable (`DEPLOY_HOST`, `DEPLOY_SSH_KEY`, `DEPLOY_REMOTE_DIR`, `DEPLOY_HEALTH_TIMEOUT_SECONDS`); see `scripts/deploy.sh --help`.

Two dependencies to know before the first scripted deploy:

- **Step 0/step 3 call `manage.py check_env`, which this branch does not implement.** It lands via `feature/dev-setup`. Until both are merged, a real run stops at step 0 with "Unknown command" — before touching the VM. `--dry-run` works either way.
- **Step 1 needs `pg_dump` in the running backend image.** The Dockerfile now installs `postgresql-client` for exactly this, but a backend image built before that line refuses `backup_db` on Postgres. For the first deploy of such an image, take the dump by hand (`./pg_backup.sh`, §7) and deploy once by the manual fallback below; every image built from §2 since then runs the script end to end.

Checklist:
- [ ] Deploy gate run (§2), images built and pushed by SHA tag.
- [ ] `scripts/deploy.sh --dry-run --tag <sha>` reviewed.
- [ ] Backup id printed by step 1, and the dump copied off the VM (§7 — off-VM copies are Phase 1 of the deploy plan and are not set up yet; do not skip this by hand).
- [ ] `docker compose ps` on the VM shows the AIAAS services healthy, and `.deployed-tag` holds the new tag.
- [ ] Settings in §5 "Settings added in the develop deploy" are as stated.
- [ ] The checks in §9 pass, then the post-deploy specs.

On start, the backend still runs `manage.py boot` (migrate, then seed the catalogue) and then `exec daphne` (§4 says why boot stays). A restart takes about 11 seconds. Open streams drop, and clients reconnect. Named volumes (`pgdata`, `backend_data`, `backend_media`, `redis_data`) survive `up -d`, so the database, uploads and agent checkpoints are kept.

If the new backend does not reach healthy, the script rolls back (§8) and exits non-zero. Read `docker compose logs backend` on the VM before trying anything else.

**Manual fallback** (script cannot run, or the transition deploy above). The same order, by hand:

```bash
ssh -i ~/.ssh/id_ed25519 kaushaljain7000@34.0.5.162
cd ~/aiaas
./pg_backup.sh                          # dump first (see §7)
docker compose pull backend frontend sandbox
docker compose up -d backend frontend sandbox
docker compose ps                       # wait until every service is healthy
docker compose logs -f backend
```

Pin the SHA tag in `docker-compose.deploy.yml` (or edit the image lines) rather than relying on `:latest` if you use this path for a rollback.

| Environment | Compose file | Database | Public URL |
|---|---|---|---|
| Local dev | `docker-compose.yml` | SQLite | `http://localhost:3000` |
| Production | `~/aiaas/docker-compose.yml` on the VM | PostgreSQL | `https://aiaas.kaushaljain.com` |

Production runs no Celery worker and no beat service. Agent runs are detached tasks inside the backend process.

---

## 4. Migrations

- **For a scripted deploy, the one-off container is the source of truth.** Step 3 of `scripts/deploy.sh` runs `manage.py migrate` in a throwaway container from the new image *before* the new app starts, and stops the deploy if it fails — the old app containers are still running then. That is the whole point of the ordering: a bad migration no longer meets a down app.
- `manage.py boot` still migrates on every backend start, and that is deliberate, not an oversight. Removing it was considered for this change and rejected: local `docker compose up` has no other migrate step, a crash restart reuses the container and must never serve against a schema it does not expect, and with nothing pending `migrate` costs about a second. So on a scripted deploy, boot's migrate finds nothing to do and goes straight to the one-time seed. Do not remove `boot` from the Dockerfile `CMD` without replacing both of those jobs.
- Migrations are **forward-only**. A rollback (§8) redeploys the previous code and never down-migrates. The only way to undo a migration is to restore the pre-deploy dump, and that loses everything written after it. Read the migration first if it drops or rewrites columns, and take the step-1 dump before every deploy (§3).
- The model catalogue (`populate_models.py`) is upsert-only and runs once per container after migrate. A crash restart does not reseed. A new deploy does.
- After restoring a database by hand, reseed:
  `docker compose exec backend python manage.py boot --force-seed`
- To run the catalogue sync by hand, use `shell -c`, not a piped `shell`, which does nothing silently:
  `docker compose exec backend python manage.py shell -c 'import populate_models; populate_models.populate()'`

---

## 5. Production Configuration

Values from `docker-compose.prod.yml`:

| Service | Image | Memory limit | Notes |
|---|---|---|---|
| backend | `kaushaljainai/aiaas-backend` | 768 MB (256 MB reserved) | Daphne. App DB pool 2 to 16. `AGENT_CHECKPOINTER=postgres`, pool 4. `SANDBOX_ENGINE=service`. `DEBUG=False`. Stdio MCP off. |
| frontend | `kaushaljainai/aiaas-frontend` | 128 MB | nginx: serves the React build, proxies `/api` and `/ws`. |
| sandbox | `kaushaljainai/aiaas-sandbox` | 600 MB | Runs `execute_python`. Two slots, 256 MB per run, no network. |
| db | `postgres:16-alpine` | 512 MB (`shm_size` 256 MB) | `max_connections=40`, `shared_buffers=128MB`. |
| redis | `redis:7-alpine` | 192 MB | `maxmemory 128mb`, `allkeys-lru`. Channel layer and cache. |

- **Total:** about 2.2 GB of limits. NGU shares the 4 GB VM. Run `docker stats --no-stream` before you raise any limit.
- **Connection budget:** the backend's app pool (`DB_POOL_MAX_SIZE`, 16) plus its checkpointer pool (`AGENT_CHECKPOINT_POOL_MAX`, 4) must stay below Postgres `max_connections` (40). The rest is for psql, migrations and `pg_dump`. A second backend process doubles the app side.
- **Config source:** `.env` is loaded through `env_file`. The compose `environment:` block overrides it. Do not set `DB_ENGINE` or `DATABASE_URL` in compose. Doing that once left production silently on SQLite.
- **Run state:** agent checkpoints live in Postgres. This needs a backend image from 2026-10-01 or later.
- **Edge proxy:** `edge-caddy` owns ports 80 and 443. It sends `aiaas.kaushaljain.com` to `aiaas-frontend:80` and sends every other host, including the bare IP, to NGU. To change routing, edit `~/edge/Caddyfile` and run `docker exec edge-caddy caddy reload --config /etc/caddy/Caddyfile`. The repo's `Caddyfile` is for a dedicated box and is not used on this VM. On a dedicated box it answers any other host, the bare IP included, with only `/health` over plain http and redirects everything else to the https site, so the app is never served unencrypted (since 2026-12-13). Both send `Strict-Transport-Security: max-age=31536000` for `aiaas.kaushaljain.com` (since 2026-11-26); keep them in step.

### `SECRET_KEY` rotation (planned, not done)

The production `SECRET_KEY` is short, and rotating it is a deliberate, announced event — never a side effect of a deploy. It signs sessions and JWTs, so **rotating it logs everyone out**: every user must sign in again, and any outstanding password-reset or similar signed links stop working. Stored credentials are **not** affected (they are encrypted with `CREDENTIAL_ENCRYPTION_KEY`, a separate key — do not rotate that one in the same operation, and never rotate it casually at all: without the old value a restored database's credentials cannot be read, §1).

When the owner calls it, in a quiet hour:

1. Announce it in the app/status channel beforehand: everyone will be signed out once, on purpose.
2. Take a dump first (§7), and make sure the off-VM copy of `.env` is current (§7 checklist).
3. Generate a new long random value (50+ characters) and replace only the `SECRET_KEY` line in the server's `~/aiaas/.env`. Update the off-VM copy to match.
4. Restart backend only: `cd ~/aiaas && docker compose up -d backend`, then wait for healthy (§9) and sign in yourself.
5. Tell users to sign in again. If anything looks wrong, restore the old line from the off-VM copy and restart backend again — that re-validates the existing sessions.

Do not rotate during a deploy or a rollback, and do not combine it with the `.env` DEBUG/CORS fix below unless both are announced together. This rotation has **not** been done; it is owner-gated like every production change.

### Server `.env`: `DEBUG` and CORS (owner fix outstanding)

The server's `.env` still sets `DEBUG` and CORS to `True`. The tracked stack now overrides both regardless, so production is not exposed by it today: `docker-compose.prod.yml` pins `DEBUG: "False"` and `CORS_ALLOW_ALL_ORIGINS: "False"` in its `environment:` block, which beats `env_file:` (an env_file value would otherwise beat the safe defaults in `settings/deployment.py` — that is how `CORS_ALLOW_ALL_ORIGINS=True` survived there). `Backend/.env.example` now also says plainly that it is a local-development template, not the production env.

The file itself should still be fixed on the VM, by the owner, in the same quiet hour as the rotation above if convenient: set `DEBUG=False` and `CORS_ALLOW_ALL_ORIGINS=False` (or delete both lines) in `~/aiaas/.env`, keep the off-VM copy in step, and restart backend only. No code change in this repo edits the server `.env`.

### Settings added in the develop deploy

Each has a default in `Backend/workflow_backend/settings/base.py`. Leave them unset unless noted.

| Setting | Default | What to do |
|---|---|---|
| `INJECTION_IMAGE_PROVIDER` / `INJECTION_IMAGE_MODEL` | `openrouter` / `meta-llama/llama-4-scout` | Leave them. The check on raw images calls OpenRouter on the platform key, so `OPENROUTER_API_KEY` must be set. It runs only in `auto` and `full` chats. A blank model turns it off. |
| `OUTBOUND_HOLD_SECONDS` | `20` | Leave it. How long an attended send waits so the person can cancel it. `0` sends at once. |
| `OUTBOUND_HOLD_SWEEP_SECONDS` | `15` | Leave it. How often the sweep delivers held sends whose timer was lost. |
| `MCP_CUSTOM_SERVERS_ENABLED` | `False` | **Must stay `False`.** Do not set it in `.env` or compose. `True` brings back user-made MCP servers, which are retired. |

This deploy also adds migrations for the change log (`logs`, 0027) and held
sends (`messaging`, 0003). A scripted deploy runs every migration in its
one-off step-3 container first (§4); boot then finds nothing pending.

---

## 6. Schedules and Background Jobs

Schedules, reminders, run recovery and the other periodic jobs run inside the backend process, under a database lease. Production has no cron and no Celery. Do not add cron lines that call `manage.py` for these: each `docker compose exec` starts a second Django process inside the backend's memory limit. See [REALTIME_AND_PROTOCOLS_SIMPLE_GUIDE.md](./REALTIME_AND_PROTOCOLS_SIMPLE_GUIDE.md) §7.

---

## 7. Backups

- [ ] **Nightly dump.** `~/aiaas/pg_backup.sh` runs from the user crontab. It writes `~/aiaas/backups/app_db-<stamp>.dump.gz`. The log is `~/aiaas/backups.log`. Confirm the cron line with `crontab -l`. The dump sits on the VM's own disk.
- [ ] **Pre-deploy dump.** A scripted deploy takes it in step 1 (`manage.py backup_db` in the running backend, written to `/app/data/backups` on the `backend_data` volume) and prints the backup id — note it down; it is the dump a migration-undo would restore (§8). It is still on the VM's disk (see the off-VM item below). Manual deploys: run `./pg_backup.sh` first, as before.
- [ ] **Off-VM copy.** Not set up. Dumps and uploads (`backend_media`) need copying to a bucket. Tracked in OPEN_WORK.md.
- [ ] **Disk snapshot schedule** on the boot disk. Not set up.
- [ ] **Copy of `.env`** kept off the VM, in a password manager.
- [ ] **Restore test.** Restore the latest dump into a local Postgres and sign in. Never restore into `aiaas-db`.

A backup on the same disk as the database is not a backup.

Not in the dump: `backend_data`, `backend_media` (uploads, see the off-VM copy above) and `redis_data` (cache and live channels). Agent checkpoints live in Postgres, so the dump includes them.

Production data flows one way only. To debug with production data, dump it and restore it into a local Postgres:

```bash
docker exec aiaas-db pg_dump -U admin -d app_db -Fc > ~/aiaas_prod_$(date +%F).dump
# copy the file to the dev machine, then, into a LOCAL Postgres only:
pg_restore -U <localuser> -d <localdb> --clean ~/aiaas_prod_<date>.dump
```

---

## 8. Rollback

Rollback is one command from the dev machine — the same script with the previous tag:

```bash
scripts/deploy.sh --rollback                 # previous tag recorded in ~/aiaas/.deployed-tag (line 2)
scripts/deploy.sh --tag <previous-sha>       # or name it explicitly
```

A failed health check in step 5 does this automatically. Either way the script pulls the previous SHA-tagged images, rewrites `docker-compose.deploy.yml` to pin them, starts only `backend frontend sandbox`, health-checks again, and records the rolled-back tag in `.deployed-tag`. It still only ever operates on the AIAAS compose files in `~/aiaas`.

- **Migrations are forward-only.** A rollback never down-migrates: the previous code starts against the new schema and must be able to (write migrations that way). To undo a migration, restore the pre-deploy dump into `aiaas-db` with `pg_restore --clean`. Everything written after the dump is lost. Take a fresh dump before restoring (plan rule in DEPLOY_PIPELINE_PLAN.md).
- Manual equivalent, if the script cannot run: pin the previous image by its tag in `docker-compose.deploy.yml` (or edit the backend/frontend `image:` lines in the server compose file), then `docker compose pull backend frontend sandbox` and `docker compose up -d backend frontend sandbox` from `~/aiaas`.
- To stop using Postgres for checkpoints, set `AGENT_CHECKPOINTER: sqlite` and `AGENT_CHECKPOINT_PATH: /app/data/checkpoints.sqlite3` in the server's compose file, then `docker compose up -d backend`. Runs paused at that moment lose their state.

---

## 9. Health Checks

Compose health checks (`docker compose ps` shows them):

| Service | Check |
|---|---|
| redis | `redis-cli ping` |
| db | `pg_isready` |
| sandbox | `GET /health` on the sidecar |
| backend | `GET /api/health/` (90 s start period) |
| frontend | `GET /health` on nginx |

The backend waits for db, redis and sandbox. The frontend waits for the backend.

From outside the VM:

```bash
curl -s https://aiaas.kaushaljain.com/api/health/                       # {"status": "healthy", ...}
curl -sI https://aiaas.kaushaljain.com/ | grep -i last-modified        # when the frontend image was built
curl -s -o /dev/null -w '%{http_code}\n' https://aiaas.kaushaljain.com/api/<new-route>/   # 401 = deployed, 404 = not
```

A signed-in `GET /api/orchestrator/triggers/health/` says whether the in-process scheduler holds its lease.

### Post-deploy specs

The committed end-to-end specs can run against production as a last check. Run only the free ones, from `better-n8n-frontend/`:

```bash
E2E_BASE_URL=https://aiaas.kaushaljain.com E2E_API_URL=https://aiaas.kaushaljain.com E2E_NO_SERVER=1 \
  npx playwright test tests/e2e/code-page.spec.ts tests/e2e/key-balance.spec.ts tests/e2e/connector-cards.spec.ts tests/e2e/auth.spec.ts tests/e2e/connections.spec.ts tests/e2e/mobile-layout.spec.ts tests/e2e/page-gutter.spec.ts
```

- **These create real accounts** named `e2e_<timestamp>@example.com` in the production database. Nothing deletes them afterwards.
- **Do not run `tests/e2e/live/`** against production. Those specs spend OpenRouter money and need the owner's go-ahead.
- **Do not set `E2E_THROTTLE_BYPASS_TOKEN`** for production. The server honours that header only when it has the token configured, and production does not.

Logs:

```bash
docker compose logs -f backend
docker logs --tail=200 edge-caddy
```

Container logs are `json-file`, capped at 10 MB by 3 files.

Disk: `docker system df` shows usage, and `docker image prune` removes dangling images. Never run `docker system prune -a --volumes` on the VM. It removes unused volumes, and a stopped database's volume is one of them. On a Windows dev machine whose C: drive is full, see [learning/12_docker_build_speed_and_deploy.md](./learning/12_docker_build_speed_and_deploy.md), "Docker's disk on Windows".

---

## 10. Local Development

- Copy `Backend/.env.example` to `Backend/.env.local`. The local compose file reads that name. Set `SECRET_KEY`, `CREDENTIAL_ENCRYPTION_KEY` and `OPENROUTER_API_KEY`.
- `docker compose up --build` starts redis, backend (SQLite in `backend_data`), frontend and sandbox. Ports: 3000 (web), 8000 (API), 6379 (Redis).
- `docker compose --profile async up` adds a Celery `worker` and `beat`. Local only.
- For day-to-day work, run `npm run dev` in `better-n8n-frontend` (port 5173, hot reload) and `python manage.py runserver` in `Backend`. The compose images copy code at build time, so they do not reload.
- Local data never goes into production (§7).
