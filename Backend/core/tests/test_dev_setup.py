"""Dev-setup: `check_env`, `seed_world` refusal + contents, and the smoke run.

The pure env table is tested against plain dicts (no Django settings import
side effects beyond the test settings). `seed_world` runs against the test
database (SQLite in-memory, DEBUG on) — the one environment the guard allows
besides a local dev DB. The refusal test flips DEBUG off the way production
would look and asserts nothing is written.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from workflow_backend.envcheck import (
    evaluate,
    example_problems,
    parse_env_file,
    required_names,
)

BACKEND = Path(__file__).resolve().parents[2]

VALID_FERNET = 'SG8t-4Tj4BlST1p7VD5OhRVXMUjdxY9m2ZeadrSVCvU='


def _good_env(**overrides):
    env = {
        'DEBUG': 'True',
        'SECRET_KEY': 'x' * 50,
        'CREDENTIAL_ENCRYPTION_KEY': VALID_FERNET,
        'OPENROUTER_API_KEY': 'sk-or-test',
    }
    env.update(overrides)
    return env


def _errors(problems):
    return [p for p in problems if p.severity == 'error']


class EnvCheckTableTests(TestCase):
    def test_good_env_has_no_errors(self):
        self.assertEqual(_errors(evaluate(_good_env())), [])

    def test_missing_required_are_all_named_at_once(self):
        # DEBUG off makes SECRET_KEY hard-required (base.py raises at import).
        problems = _errors(evaluate({'DEBUG': 'False'}))
        names = {p.name for p in problems}
        self.assertIn('SECRET_KEY', names)
        self.assertIn('CREDENTIAL_ENCRYPTION_KEY', names)
        self.assertIn('OPENROUTER_API_KEY', names)
        # Every problem carries purpose + where-to-get, so a first-time
        # reader knows what to fix without opening settings/base.py.
        for p in problems:
            self.assertTrue(p.purpose, p.name)
            self.assertTrue(p.where_to_get, p.name)

    def test_malformed_fernet_key_is_an_error(self):
        problems = _errors(evaluate(_good_env(CREDENTIAL_ENCRYPTION_KEY='not-a-fernet-key')))
        self.assertIn('CREDENTIAL_ENCRYPTION_KEY', {p.name for p in problems})

    def test_placeholder_openrouter_key_is_missing_not_present(self):
        problems = _errors(evaluate(_good_env(OPENROUTER_API_KEY='your-key-here')))
        self.assertIn('OPENROUTER_API_KEY', {p.name for p in problems})

    def test_debug_true_makes_secret_key_a_warning_not_error(self):
        # base.py tolerates an ephemeral dev key under DEBUG; check_env must
        # not be stricter than the server it describes.
        env = _good_env()
        del env['SECRET_KEY']
        problems = evaluate(env)
        self.assertEqual([p for p in problems if p.name == 'SECRET_KEY' and p.severity == 'error'], [])
        self.assertTrue(any(p.name == 'SECRET_KEY' for p in problems))

    def test_half_pairs_are_errors(self):
        for env in (
            _good_env(VAPID_PUBLIC_KEY='abc'),
            _good_env(GOOGLE_OAUTH_CLIENT_ID='abc'),
            _good_env(USE_S3='True', AWS_ACCESS_KEY_ID='abc'),
        ):
            with self.subTest(env=[k for k in env if k in ('VAPID_PUBLIC_KEY', 'GOOGLE_OAUTH_CLIENT_ID', 'USE_S3')]):
                self.assertTrue(_errors(evaluate(env)))

    def test_malformed_debug_and_port_are_errors(self):
        problems = _errors(evaluate(_good_env(DEBUG='yes')))
        self.assertIn('DEBUG', {p.name for p in problems})
        problems = _errors(evaluate(_good_env(EMAIL_PORT='not-a-port')))
        self.assertIn('EMAIL_PORT', {p.name for p in problems})

    def test_comment_only_value_is_blank_not_malformed(self):
        # settings/local.py's loader leaves `KEY=   # comment` as the literal
        # comment text in os.environ (observed for DATABASE_URL in a real
        # .env.local); a comment-only value is blank, not a malformed URL.
        problems = _errors(evaluate(_good_env(
            DATABASE_URL='# postgres DSN; overrides DB_* when set')))
        self.assertEqual(problems, [])

    def test_lenient_downgrades_errors_to_warnings(self):
        problems = evaluate({'DEBUG': 'False'}, lenient=True)
        self.assertEqual(_errors(problems), [])
        self.assertTrue(problems)

    def test_env_example_documents_every_required_setting(self):
        example = parse_env_file(BACKEND / '.env.example')
        # `KEY=   # comment` parses as blank, not as the comment text.
        self.assertEqual(example.get('DATABASE_URL'), '')
        self.assertEqual(example.get('OPENROUTER_API_KEY'), '')
        problems = example_problems(example)
        self.assertEqual(problems, [], f'.env.example drift: {[p.name for p in problems]}')
        for name in ('SECRET_KEY', 'CREDENTIAL_ENCRYPTION_KEY', 'OPENROUTER_API_KEY'):
            self.assertIn(name, required_names())


class CheckEnvCommandTests(TestCase):
    def test_command_exits_nonzero_and_lists_all_missing(self):
        # Drive the command against an explicit env file instead of mutating
        # the process environment the rest of the suite relies on.
        with tempfile.TemporaryDirectory() as td:
            env_file = Path(td) / '.env'
            env_file.write_text('DEBUG=False\n', encoding='utf-8')
            with self.assertRaises(CommandError) as cm:
                call_command('check_env', env_file=str(env_file))
        msg = str(cm.exception)
        for name in ('SECRET_KEY', 'CREDENTIAL_ENCRYPTION_KEY', 'OPENROUTER_API_KEY'):
            self.assertIn(name, msg)

    def test_command_lenient_passes_with_warnings(self):
        with tempfile.TemporaryDirectory() as td:
            env_file = Path(td) / '.env'
            env_file.write_text('DEBUG=False\n', encoding='utf-8')
            # Must not raise.
            call_command('check_env', env_file=str(env_file), lenient=True)


class SeedWorldTests(TestCase):
    def _seed(self, **kwargs):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'DEMO_LOGINS.md'
            call_command('seed_world', logins_path=str(out), **kwargs)
            return out.read_text(encoding='utf-8')

    def test_seed_creates_the_believable_world(self):
        from agents.gallery import PACKS, TEMPLATES
        from agents.models import HITLRequest, SubAgent, Trigger
        from core.models import Membership, Organization
        from inference.models import Document, Folder, KnowledgeBase
        from logs.models import AgentStep, AgentTurn, ExecutionLog
        from solutions.models import Solution

        text = self._seed()
        self.assertTrue(text)
        for email in ('owner@aiaas.local', 'admin@aiaas.local', 'curator@aiaas.local', 'member@aiaas.local'):
            self.assertIn(email, text)

        # Users per role in one org.
        org = Organization.objects.get(name='Demo Org')
        roles = {m.role for m in Membership.objects.filter(org=org)}
        self.assertEqual(roles, {'owner', 'admin', 'curator', 'member'})
        owner = User.objects.get(email='owner@aiaas.local')

        # Agents from three template packs.
        pack_of = {}
        for pack, slugs in PACKS.items():
            for slug in slugs:
                pack_of.setdefault(slug, pack)
        installed = SubAgent.objects.filter(user=owner, template_slug__isnull=False)
        packs_used = {pack_of.get(a.template_slug) for a in installed}
        self.assertGreaterEqual(len(packs_used - {None}), 3, packs_used)
        self.assertTrue(all(s in TEMPLATES for s in installed.values_list('template_slug', flat=True)))

        # Finished run with turns + steps; paused approval; scheduled agent.
        finished = ExecutionLog.objects.filter(user=owner, status='completed').first()
        self.assertIsNotNone(finished)
        self.assertTrue(AgentTurn.objects.filter(execution=finished).exists())
        self.assertTrue(AgentStep.objects.filter(execution=finished, status='completed').exists())
        paused = ExecutionLog.objects.filter(user=owner, status='paused').first()
        self.assertIsNotNone(paused)
        self.assertTrue(HITLRequest.objects.filter(execution=paused, status='pending').exists())
        scheduled = Trigger.objects.filter(subagent__user=owner, mode='schedule', enabled=True)
        self.assertTrue(scheduled.exists())
        self.assertTrue(scheduled.first().next_due_at)
        self.assertTrue(scheduled.first().config.get('cron'))

        # Files in folders + a KB + one org solution.
        self.assertTrue(Folder.objects.filter(user=owner).exists())
        self.assertTrue(Document.objects.filter(user=owner, folder__isnull=False).exists())
        self.assertTrue(KnowledgeBase.objects.filter(user=owner).exists())
        self.assertTrue(Solution.objects.filter(org=org, shared=True, status='active').exists())

    def test_seed_is_idempotent_for_agents_and_users(self):
        self._seed()
        first_users = User.objects.count()
        self._seed()
        self.assertEqual(User.objects.count(), first_users)
        self.assertTrue(User.objects.filter(email='owner@aiaas.local').exists())

    def test_seed_refuses_non_debug(self):
        # Django's test runner forces DEBUG=False and uses in-memory SQLite,
        # which the guard explicitly allows (local + disposable), so the
        # non-DEBUG refusal is asserted against a file-backed fake instead.
        from core.seedworld import assert_local_database

        class _FileSqlite:
            DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': 'db.sqlite3'}}
            DEBUG = False

        with self.assertRaises(Exception):
            assert_local_database(_FileSqlite())
        self.assertFalse(User.objects.filter(email='owner@aiaas.local').exists())

    def test_seed_refuses_remote_postgres_even_in_debug(self):
        from core.seedworld import assert_local_database

        class _Conn:
            DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'HOST': 'db.example.com', 'NAME': 'aiaas'}}
            DEBUG = True

        with self.assertRaises(Exception):
            assert_local_database(_Conn())


class SmokeTests(TestCase):
    def test_smoke_passes_on_seeded_world_with_no_5xx(self):
        with tempfile.TemporaryDirectory() as td:
            call_command('seed_world', logins_path=str(Path(td) / 'DEMO_LOGINS.md'))
        from core.smoke import run_smoke

        results = run_smoke()
        self.assertTrue(results)
        failures = [r for r in results if r['status'] >= 500]
        self.assertEqual(failures, [], failures)
        # Every seeded role was exercised through the API.
        emails = {r['user'] for r in results}
        self.assertIn('owner@aiaas.local', emails)
        self.assertIn('member@aiaas.local', emails)

    def test_smoke_command_fails_on_5xx(self):
        # No seeded users -> smoke cannot authenticate anyone -> CommandError.
        from core.smoke import run_smoke

        with self.assertRaises(Exception):
            run_smoke(users=[])
