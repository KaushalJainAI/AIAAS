# e2e — the mock backend for the filmed flow tests

`Backend/e2e/` runs the *real* Django app with the model scripted at the
wire, so the Playwright flows in `better-n8n-frontend/tests/e2e/flows/`
exercise real SSE, approvals, holds and pricing — and never call a paid
provider. Plan: `Backend/docs/FLOW_TESTS_PLAN.md`.

## Run it

```powershell
# Windows (PowerShell), from Backend/ — the main repo's venv works too:
$env:DJANGO_SETTINGS_MODULE = 'workflow_backend.settings.e2e'
& ..\..\Backend\venv\Scripts\python.exe -u manage.py e2e_serve --fresh --port 8765
```

`--fresh` deletes the throwaway database under `Backend/.e2e/` (gitignored),
migrates, seeds, installs the scripted model + network guard, and serves on
8765, all in one process. Without `--fresh` it serves the existing seeded
database.

Seed only (no server):

```powershell
$env:DJANGO_SETTINGS_MODULE = 'workflow_backend.settings.e2e'
python -u manage.py seed_e2e          # add --no-runs to skip the two seeded runs
```

The seeded account every flow signs in as: `flow@e2e.test` /
`Flow-e2e-2026!` (public on purpose — the database is a local throwaway).
Plus `curator@e2e.test` and `member@e2e.test` in the same org, four agents
(Researcher, Messenger, Slow researcher, Weekly reporter), one finished run,
one run paused for approval, `Project brief.md` and `Launch plan.pptx`.
See `seed.py`.

## Why no paid call can happen here

Three independent locks, in order:

1. **Settings.** `E2E_SCRIPTED_MODEL = True` is a constant in
   `workflow_backend/settings/e2e.py` only — never read from the
   environment, so no deployment variable can switch it on.
   `workflow_backend/tests/test_e2e_settings.py` proves both settings
   directions in subprocesses. The `e2e` app is installed only by those
   settings, and its `ready()` refuses any other settings.
2. **Safety.** `e2e/safety.py` refuses any database that is not a local
   SQLite file (or local PostgreSQL). The seed deletes and rebuilds the
   flow accounts; it must never point at rows that matter.
3. **Network.** `e2e/network.py` patches the httpx transports and
   `socket.connect`: loopback passes, `/embeddings` is answered locally
   with deterministic vectors, and every other host is refused by name.
   `e2e/tests/test_network.py` pins this. The scripted model itself is
   installed on the shared HTTP client (`llm/testing.py`), so model calls
   never leave the process either.

Fake platform keys are hard-set in the e2e settings, so a developer's real
key in the shell environment cannot leak in.

## The script (`script.py`)

One `always(respond)` responder decides each model call from the request:

- **Side calls** by system prompt: scanned-page reader → the invoice text
  (`INVOICE_TEXT`), follow-up questions → three questions, context fold →
  a short summary.
- **Worker runs** by the `[e2e:<role>]` marker in the agent's brief
  (researcher / messenger / approver / slow).
- **Chat turns** by the flow phrases (`PHRASES`: "say hello", "ask the
  researcher", "ask the messenger", "remember that I prefer tea",
  "what time is it", "what does the invoice say") and by the tool result a
  pass is answering. A tool result is never last on the wire — the handlers
  append a continuation nudge as a trailing user turn — so the script
  looks through that nudge (`_trailing_tool`).

Some replies are slow on purpose (`delay_for`): the Slow researcher holds
the only run slot (`RUNS_PER_USER_LIMIT=1`), the Messenger stays busy after
its send queues (so Stop can be pressed during the hold), and the clock
turn's second pass waits so the live cost meter can be seen.

## Gotchas found by running it (2026-12-10)

- The sqlite checkpointer's setup lock binds to the first event loop that
  uses it. Two sequential `async_to_sync` calls (two loops) made the second
  seeded run fail with "bound to a different event loop", and the process
  then hung at shutdown on the saver's non-daemon aiosqlite thread. So:
  seeded runs share one loop (`seed._runs`), the serve command drops the
  compiled graph after seeding so the server rebuilds its saver on its own
  loop (`e2e_serve._reset_graph`), and the standalone `seed_e2e` command
  exits explicitly after flushing (its work is committed rows; nothing
  needs a graceful drain).
- Boot takes a while (migrate + seed + Daphne start). Poll the login
  endpoint rather than assuming a fixed sleep; CI's Playwright `webServer`
  waits on the vite URL, and vite waits on nothing — the flows' first API
  calls are the real readiness signal, handled by Playwright's request
  retries/timeouts in each spec's expect calls.

## Tests

```powershell
$env:DJANGO_SETTINGS_MODULE = 'workflow_backend.settings.test'
python manage.py test e2e.tests workflow_backend.tests.test_e2e_settings
```
