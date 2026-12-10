"""
Seed one believable local world (demo users, agents, runs, files, a solution).

    python manage.py seed_world
    python manage.py seed_world --logins-path DEMO_LOGINS.md

Refuses to run unless DEBUG is on and the database is local — see
`core/seedworld.py`. Writes the generated logins file locally; that file is
gitignored and must never be committed.
"""
from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.seedworld import RefuseSeed, seed_world


class Command(BaseCommand):
    help = 'Seed a local demo world (users per role, template agents, runs, files, solution).'

    def add_arguments(self, parser):
        parser.add_argument('--logins-path', default=None,
                            help='Where to write DEMO_LOGINS.md '
                                 '(default: Backend/DEMO_LOGINS.md).')

    def handle(self, *args, **options):
        # Backend/ is two levels up from core/management/commands/.
        backend_dir = Path(__file__).resolve().parents[3]
        logins_path = Path(options['logins_path']) if options['logins_path'] else backend_dir / 'DEMO_LOGINS.md'
        try:
            summary = seed_world(logins_path=logins_path)
        except RefuseSeed as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS('seed_world seeded:'))
        for key, value in summary.items():
            self.stdout.write(f'  {key}: {value}')
        self.stdout.write(f'  logins: {logins_path} (local only, gitignored)')
