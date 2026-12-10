"""`manage.py seed_e2e`: build the flow-test world (see `e2e/seed.py`).

Runs only under `workflow_backend.settings.e2e`, and only against a local
database. Idempotent: the flow accounts are deleted and built again.
"""
import json

from django.core.management.base import BaseCommand

from e2e import safety
from e2e.seed import seed


class Command(BaseCommand):
    help = "Seed the flow-test accounts, agents, runs and files (e2e settings only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-runs", action="store_true",
            help="Skip the two seeded runs (no scripted model calls).")

    def handle(self, *args, **options):
        safety.require_all()
        summary = seed(with_runs=not options["no_runs"])
        self.stdout.write(json.dumps(summary, indent=2))
        self.stdout.flush()
        # Exit now, on purpose. Seeding runs the graphs, which opens the
        # sqlite checkpointer (`chat/turn/checkpoints.py::_sqlite`): an
        # aiosqlite connection on a non-daemon worker thread with no close
        # door in product code, so a normal interpreter shutdown hangs
        # forever waiting for it (observed 2026-12-10: the command completed
        # its work and never exited). This command's only job is the seed,
        # its output is flushed above, and what it wrote is committed rows
        # and checkpoint files — nothing here needs a graceful drain.
        # `e2e_serve` does not do this: it keeps serving in this process.
        import os

        os._exit(0)
