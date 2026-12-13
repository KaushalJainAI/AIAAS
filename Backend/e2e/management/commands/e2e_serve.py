"""`manage.py e2e_serve`: the server the flow tests talk to.

One command, so Playwright's `webServer` and CI start it the same way:

1. refuse unless the settings are `settings/e2e.py` and the database is local;
2. with `--fresh`, delete the e2e database and checkpoints, migrate, and seed;
3. install the network guard and the scripted model (`e2e/model.py`);
4. serve with `runserver --noreload`, in this process, so the patches hold.

    DJANGO_SETTINGS_MODULE=workflow_backend.settings.e2e \\
        python manage.py e2e_serve --fresh --port 8765
"""
from contextlib import ExitStack
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from e2e import model, safety
from e2e.seed import seed


class Command(BaseCommand):
    help = "Serve the app for the flow tests with the scripted model (e2e settings only)."

    def add_arguments(self, parser):
        parser.add_argument("--port", default="8765")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument(
            "--fresh", action="store_true",
            help="Start from an empty database: migrate and seed first.")

    def handle(self, *args, **options):
        safety.require_all()
        if options["fresh"]:
            self._reset()
            call_command("migrate", interactive=False, verbosity=0)
            summary = seed()
            self.stdout.write(f"[e2e] Seeded: {summary['agents']}")
            self._reset_graph()
        with ExitStack() as stack:
            model.install(stack)
            call_command(
                "runserver", f"{options['host']}:{options['port']}",
                use_reloader=False, use_threading=True,
            )

    @staticmethod
    def _reset_graph() -> None:
        """Drop the compiled graph the seed built, so the server rebuilds it.

        The seed's runs compiled the graph against the seed's event loop, and
        the sqlite checkpointer's lock is bound to that loop (see
        `seed._runs`). Serving from this process means a different loop, whose
        checkpoint writes would fail the same way. Clearing the cache
        (`chat/turn/agent.py::get_graph` rebuilds on next use) makes the
        server's first turn build a fresh saver on its own loop. The seeded
        approval pause is unaffected: it lives in the checkpoint *files*,
        which the new saver reads. Test-only code touching a private cache is
        acceptable here precisely because nothing else may import this app.
        """
        from chat.turn import agent as chat_agent

        chat_agent._graph = None

    def _reset(self) -> None:
        from django.db import connections

        connections.close_all()
        data = Path(settings.E2E_DATA_DIR)
        for name in ("db.sqlite3", "checkpoints.sqlite3"):
            for suffix in ("", "-wal", "-shm", "-journal"):
                path = data / f"{name}{suffix}"
                if path.exists():
                    path.unlink()
