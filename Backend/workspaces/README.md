# `workspaces/`: a private machine per user

This is where coding agents (the `code` pack) get a persistent Linux machine to
read, edit and run a real repository. This app holds the records for it, the
engine that runs the machine, and the routes that put a GitHub repo into it.

> **Status:** `WORKSPACE_ENGINE` defaults to `none`, and then no machine
> exists and the coding tools are not offered. There is a local Docker engine
> for development (`docker`, DEBUG only). There is no production engine yet.
> Plan: [`docs/COMPUTE_ISOLATION_PLAN.md`](../docs/COMPUTE_ISOLATION_PLAN.md);
> team design: [`docs/CODING_AGENTS_PLAN.md`](../docs/CODING_AGENTS_PLAN.md).

## The local dev engine (`engines/docker_dev.py`)

Used only when `WORKSPACE_ENGINE=docker`, and refused unless `DEBUG` is on and a
`docker` program is installed, so a deployment cannot reach it. It runs one
container per user with a named volume for `/home/user`. Commands run as
argv lists, never through a host shell, and secret values reach a command only
through its environment.

## GitHub (`github.py`)

Reads a repo address, looks up the user's `github` token, opens and reads pull
requests, reads diffs and files at a commit, and squash-merges at a reviewed sha. The token reaches git only as the `GH_TOKEN` environment variable of
one command, and a credential helper inside that command reads it. It is never
written to disk, logged or returned. Reuse it; do not copy the token logic.

## Data (`models.py`)

| Model | What it is |
|---|---|
| `Workspace` | One user's machine |
| `WorkspaceJob` | A long command running on it |
| `CodeProject` | A repository in the workspace |
| `CodeChange` | One file a worker changed |
| `CodeLease` | A lock on files, so two workers do not edit the same file |

## Files

| File | What it does |
|---|---|
| `engine.py` | The one door to a workspace (`ensure`, `exec`, `read`, `write`, `listdir`, `hibernate`, `destroy`, `reap`). With `WORKSPACE_ENGINE=none` every call raises; with `docker` it goes to `engines/docker_dev.py` |
| `engines/docker_dev.py` | The local Docker engine, DEBUG only (see above) |
| `github.py` | Repo addresses, the user's GitHub token, the git command that carries it, pull requests, diffs, files and the merge call (see above) |
| `diffs.py` | Cuts a diff into hunks, each with a stable id; every changed file is listed, and a broken diff is refused |
| `grouping.py` | Makes a model's review groups safe (every hunk in exactly one), groups by folder without a model, and checks a quoted line is really there |
| `gate.py` | Says whether a reviewed pull request may be merged, one line per condition. Nothing calls `diffs.py`, `grouping.py` or `gate.py` yet |
| `serializers.py` | Request and response shapes for the project routes |
| `leases.py` | File locks for coding workers |
| `reads.py` | Remembers the version of each file a run read, so an edit to a file that changed since is refused |
| `awareness.py` | Tells running workers when a file they depend on changed |
| `sweep.py`, `tasks.py` | Hibernates idle workspaces. `tasks.py` is the Celery entry for it |
| `views.py`, `urls.py` | `/api/workspaces/`: `capabilities/` (is an engine configured), `projects/` (list the caller's projects; POST clones a GitHub repo into the workspace as a new one), and `hooks/<secret>/` (the webhook a finished job calls) |
| `models.py`, `apps.py` | The five models above; app config |
| `management/commands/sweep_workspaces.py` | Runs the sweep by hand |

## Rules

- When there is no engine, the tools are withheld. They are never offered and then refused.
- There is no automatic fallback between engines.

## Tests

`workspaces/tests/`: `test_leases.py`, `test_stale_write.py`, `test_awareness.py`, `test_job_hook.py`, `test_job_hook_idempotent.py`, `test_docker_engine.py`, `test_project_api.py` (the project routes, with a fake engine and a fake GitHub token), `test_github_client.py`, `test_diffs.py`, `test_grouping.py`, `test_gate.py`.