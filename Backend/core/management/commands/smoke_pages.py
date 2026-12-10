"""
Smoke: open every main page's API as each demo role; fail on any 5xx.

    python manage.py seed_world
    python manage.py smoke_pages

Exits non-zero when any walked endpoint answers 5xx (or raises). See
`core/smoke.py` for the endpoint list and why 4xx does not fail.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from core.smoke import run_smoke, smoke_failures


class Command(BaseCommand):
    help = 'Walk the main page APIs as each seeded demo user; fail on any 5xx.'

    def handle(self, *args, **options):
        try:
            results = run_smoke()
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        for r in results:
            mark = 'FAIL' if r['status'] >= 500 else ' ok '
            self.stdout.write(f"[{mark}] {r['status']} {r['user']} {r['label']} ({r['path']})")
        failures = smoke_failures(results)
        if failures:
            detail = '; '.join(f"{f['user']} {f['path']} -> {f['status']}" for f in failures)
            raise CommandError(f'smoke failed on {len(failures)} endpoint(s): {detail}')
        self.stdout.write(self.style.SUCCESS(
            f'smoke passed: {len(results)} checks, no 5xx.'))
