"""
The two checks every e2e entry point makes before it does anything.

1. **The settings are the e2e settings.** `E2E_SCRIPTED_MODEL` is a constant set
   only in `workflow_backend/settings/e2e.py`; it is never read from the
   environment, so a deployment cannot set it (see
   `workflow_backend/tests/test_e2e_settings.py`).
2. **The database is a local file.** The seed deletes and rewrites the flow
   accounts, and the server answers every model call from a script. Neither
   may ever point at a database whose rows matter: anything but SQLite on a
   local path, or PostgreSQL on this machine, is refused.
"""
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

LOCAL_HOSTS = frozenset({"", "localhost", "127.0.0.1", "::1"})


def require_e2e_settings() -> None:
    """Refuse unless this process runs under `settings/e2e.py`."""
    if getattr(settings, "E2E_SCRIPTED_MODEL", False) is not True:
        raise ImproperlyConfigured(
            "The e2e tools run only under workflow_backend.settings.e2e "
            "(E2E_SCRIPTED_MODEL is not set). Refusing."
        )


def database_is_local(db: dict) -> tuple[bool, str]:
    """Whether a DATABASES entry is a local throwaway, and why not if not."""
    engine = str(db.get("ENGINE", ""))
    name = str(db.get("NAME", ""))
    if engine.endswith("sqlite3"):
        if "://" in name:
            return False, f"SQLite name {name!r} looks like a URL"
        return True, ""
    if "postgresql" in engine:
        host = str(db.get("HOST", "") or "").strip().lower()
        if host in LOCAL_HOSTS:
            return True, ""
        return False, f"PostgreSQL host {host!r} is not this machine"
    return False, f"database engine {engine!r} is not SQLite or a local PostgreSQL"


def require_local_database() -> None:
    """Refuse unless the default database is a local throwaway."""
    ok, why = database_is_local(settings.DATABASES["default"])
    if not ok:
        raise ImproperlyConfigured(f"The e2e seed refuses a non-local database: {why}.")


def require_all() -> None:
    require_e2e_settings()
    require_local_database()
