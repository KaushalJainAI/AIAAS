"""One door to a per-user persistent workspace, whichever engine is configured.

`execute_python` is a dead process per snippet; a pipeline, a test suite or a
scheduled job needs a place that keeps files, keeps packages and keeps
running. That place is a `Workspace`: one per user in v1, idle-hibernated
after 15 min, quotas enforced, destroyed on account deletion.

The same one-door shape as `sandbox/engine.py` and `browsing/engine.py`:

- ``none`` (default) — no workspace. The `compute` tools are not offered at
  all, rather than offered and refusing.
- ``docker`` — local Docker, dev only (gVisor when present). Implemented in
  `workspaces/engines/docker_dev.py`; refused unless DEBUG is on and a docker
  binary is installed, so it cannot run in a deployment.
- ``<provider>`` — the production provider (decision D1): E2B, Daytona, Modal
  sandboxes or Fly Machines, chosen on disk persistence across hibernate,
  idle cost, PTY + port forwarding and India latency.

There is deliberately no automatic fallback between engines.

Isolation rules (non-negotiable): one user per VM/microVM; no platform secrets
inside (no `.env`, no DB credentials); secrets enter only through P0
references into a single command's environment; egress through the P0
allowlist; idle hibernate after 15 min; per-tier quotas metered into
`CostEntry`; destroyed on account deletion.
"""
from __future__ import annotations

import logging

from django.conf import settings

logger = logging.getLogger(__name__)

_NONE_MESSAGE = 'No workspace engine is configured on this platform.'


class WorkspaceError(RuntimeError):
    """Written for the model: what failed and what to do instead."""


def engine() -> str:
    return (getattr(settings, 'WORKSPACE_ENGINE', 'none') or 'none').strip().lower()


def workspace_available() -> bool:
    name = engine()
    if name == 'docker':
        from .engines import docker_dev
        return docker_dev.available()
    return name not in ('', 'none')


def _docker():
    """The docker dev engine when it is configured, otherwise None.

    Refuses first when docker is configured but this process is not a local
    development one (DEBUG off, or no docker binary on the PATH).
    """
    if engine() != 'docker':
        return None
    from .engines import docker_dev
    docker_dev.require_available()
    return docker_dev


def _no_engine() -> WorkspaceError:
    return WorkspaceError(_NONE_MESSAGE)


def ensure(user) -> object:
    """The user's workspace, creating and starting it if needed."""
    docker = _docker()
    if docker is not None:
        return docker.ensure(user)
    if not workspace_available():
        raise _no_engine()
    from .models import Workspace

    ws, _ = Workspace.objects.get_or_create(
        user=user, defaults={'status': 'creating'},
    )
    return ws


async def exec(ws, cmd: str, *, cwd: str = '', env: dict | None = None,
               timeout: int = 300, stdin: bytes | None = None) -> dict:
    """Run one short command. Returns {exit_code, stdout, stderr}.

    `stdin` is fed to the command's standard input where the engine supports
    it (`ws_apply_patch` pipes the unified diff into `patch -p1`).
    """
    docker = _docker()
    if docker is not None:
        return await docker.exec(ws, cmd, cwd=cwd, env=env, timeout=timeout, stdin=stdin)
    raise _no_engine()


async def read(ws, path: str) -> bytes:
    docker = _docker()
    if docker is not None:
        return await docker.read(ws, path)
    raise _no_engine()


async def write(ws, path: str, data: bytes) -> None:
    docker = _docker()
    if docker is not None:
        return await docker.write(ws, path, data)
    raise _no_engine()


async def listdir(ws, path: str) -> list:
    docker = _docker()
    if docker is not None:
        return await docker.listdir(ws, path)
    raise _no_engine()


async def hibernate(ws) -> None:
    docker = _docker()
    if docker is not None:
        return await docker.hibernate(ws)
    raise _no_engine()


async def reap(ws) -> None:
    """Kill every process left running in the workspace.

    Used before any command that carries a secret, so a process started by an
    earlier command cannot read the secret's environment or output.
    """
    docker = _docker()
    if docker is not None:
        return await docker.reap(ws)
    raise _no_engine()


async def destroy(ws) -> None:
    docker = _docker()
    if docker is not None:
        return await docker.destroy(ws)
    raise _no_engine()
