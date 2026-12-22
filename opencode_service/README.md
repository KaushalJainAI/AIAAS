# opencode_service — the OpenCode free-models sidecar

A pinned, official `opencode serve` (see `Dockerfile`) and nothing else. It is
the client the OpenCode free-tier chat models require — Zen serves them only
to OpenCode — so the AIAAS backend drives this server over its session API
instead of calling any inference endpoint directly. Module + handler:
`Backend/llm/opencode_free.py` and `Backend/llm/handlers/opencode_server.py`;
plan and spike notes: `Backend/docs/OPENCODE_FREE_PROVIDER_PLAN.md`.

## Running it

It's opt-in via the `opencode-free` compose profile:

```bash
# local dev (compose at repo root)
OPENCODE_SERVER_PASSWORD=<choose-one> docker compose --profile opencode-free up -d opencode backend
```

Production pulls `kaushaljainai/aiaas-opencode` (build/push like the other
images — see `DEPLOYMENT.md`) and starts it the same way. The backend needs
the matching settings: `OPENCODE_FREE_ENABLED=True`,
`OPENCODE_SERVER_URL=http://opencode:4096`, and the **same**
`OPENCODE_SERVER_PASSWORD`. If the password is unset on the server, it
generates one and prints it to its log — the backend can't know it, so calls
fail as "server not reachable" until both sides are configured.

## Shape of the deployment

- Internal network only (`opencode-net`, shared with the backend). The port
  is never published; nothing reaches this server except the backend.
- `/data` volume = the server's home (config + session store; sessions are
  deleted per turn, so this stays small). `/workspace` volume = the empty
  directory sessions are created in.
- One server = one upstream free bucket (metered per egress per day). When
  it's empty, calls fail with a clear "resets at 00:00 UTC" message. There is
  deliberately no account pooling, egress rotation or request-shape
  mimicry here.
