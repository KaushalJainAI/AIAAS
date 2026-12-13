"""
All missing/malformed settings at once, instead of one import crash at a time.

    python manage.py check_env
    python manage.py check_env --env-file .env.local
    python manage.py check_env --env-file .env.example --documented-only
    python manage.py check_env --lenient          # dev scripts: warn, don't block

Exit code is non-zero when any error-severity problem is found (deploy.sh
calls the strict form). The table lives in `workflow_backend/envcheck.py` —
one place, reused here and by the tests.
"""
from __future__ import annotations

import json
import os

from django.core.management.base import BaseCommand, CommandError

from workflow_backend.envcheck import (
    evaluate,
    example_problems,
    parse_env_file,
)


def _format(problems) -> str:
    lines = []
    for p in problems:
        lines.append(f'[{p.severity.upper()}] {p.name}: {p.message}')
        if p.purpose:
            lines.append(f'    for:   {p.purpose}')
        if p.where_to_get:
            lines.append(f'    get:   {p.where_to_get}')
    return '\n'.join(lines)


class Command(BaseCommand):
    help = 'List every missing/malformed required setting at once (non-zero exit on errors).'

    def add_arguments(self, parser):
        parser.add_argument('--env-file', default=None,
                            help='Check this .env file instead of the process environment.')
        parser.add_argument('--documented-only', action='store_true',
                            help='Only check that required settings are documented in the '
                                 'env file (CI drift check against .env.example).')
        parser.add_argument('--lenient', action='store_true',
                            help='Downgrade errors to warnings (exit 0). For dev scripts.')
        parser.add_argument('--json', action='store_true', help='Machine-readable output.')

    def handle(self, *args, **options):
        if options['documented_only']:
            if not options['env_file']:
                raise CommandError('--documented-only needs --env-file (e.g. .env.example).')
            problems = example_problems(parse_env_file(options['env_file']))
        elif options['env_file']:
            env = parse_env_file(options['env_file'])
            problems = evaluate(env, lenient=options['lenient'])
        else:
            from django.conf import settings

            problems = evaluate(dict(os.environ), debug=settings.DEBUG,
                                lenient=options['lenient'])

        errors = [p for p in problems if p.severity == 'error']
        if options['json']:
            self.stdout.write(json.dumps(
                [{'name': p.name, 'severity': p.severity, 'message': p.message,
                  'purpose': p.purpose, 'where_to_get': p.where_to_get} for p in problems],
                indent=2))
        elif problems:
            self.stdout.write(_format(problems))
        else:
            self.stdout.write(self.style.SUCCESS('check_env: all required settings present.'))

        if errors:
            names = ', '.join(p.name for p in errors)
            raise CommandError(
                f'check_env found {len(errors)} problem(s): {names}. '
                'Fix them in your env file (see above) and re-run.'
            )
        if problems:
            self.stdout.write(f'check_env: {len(problems)} warning(s), no errors.')
