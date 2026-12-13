"""The e2e scripted-model switch cannot be turned on outside `settings/e2e.py`.

`E2E_SCRIPTED_MODEL` is a plain constant in that one settings module, never
read from the environment (`e2e/safety.py`). These tests pin both halves of
that claim, because the cost of getting it wrong is a production server
answering every model call from a script:

* under the normal test settings the switch is off and `e2e.safety` refuses;
* no environment variable can set it under other settings, and the e2e
  settings have it on by construction, env or no env.
"""
import os
import subprocess
import sys
import textwrap

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


def _setting_in_subprocess(settings_module: str, extra_env: dict) -> str:
    env = {
        **os.environ,
        'DJANGO_SETTINGS_MODULE': settings_module,
        'DATABASE_URL': '',
        'DB_ENGINE': 'sqlite',
    }
    env.update(extra_env)
    code = textwrap.dedent("""
        import django
        django.setup()
        from django.conf import settings
        print('E2E_SCRIPTED_MODEL=%r' % getattr(settings, 'E2E_SCRIPTED_MODEL', None))
        print('E2E_APP=%s' % ('e2e' in settings.INSTALLED_APPS))
    """)
    proc = subprocess.run(
        [sys.executable, '-c', code], capture_output=True, text=True,
        env=env, cwd=os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))),
        timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(f'subprocess failed:\n{proc.stdout}\n{proc.stderr}')
    return proc.stdout


class E2eSwitchOffByDefaultTests(SimpleTestCase):
    def test_not_set_under_test_settings(self):
        self.assertIsNot(getattr(settings, 'E2E_SCRIPTED_MODEL', False), True)

    def test_e2e_app_not_installed(self):
        self.assertNotIn('e2e', settings.INSTALLED_APPS)

    def test_safety_refuses(self):
        from e2e.safety import require_all, require_e2e_settings

        with self.assertRaises(ImproperlyConfigured):
            require_e2e_settings()
        with self.assertRaises(ImproperlyConfigured):
            require_all()


class E2eSwitchCannotComeFromTheEnvironmentTests(SimpleTestCase):
    def test_env_cannot_turn_it_on_under_test_settings(self):
        out = _setting_in_subprocess(
            'workflow_backend.settings.test', {'E2E_SCRIPTED_MODEL': '1'})
        self.assertIn('E2E_SCRIPTED_MODEL=None', out)
        self.assertIn('E2E_APP=False', out)

    def test_e2e_settings_have_it_by_construction(self):
        out = _setting_in_subprocess(
            'workflow_backend.settings.e2e', {'E2E_SCRIPTED_MODEL': '0'})
        self.assertIn('E2E_SCRIPTED_MODEL=True', out)
        self.assertIn('E2E_APP=True', out)


class E2eDatabaseGuardTests(SimpleTestCase):
    def test_local_sqlite_file_is_allowed(self):
        from e2e.safety import database_is_local

        ok, why = database_is_local(
            {'ENGINE': 'django.db.backends.sqlite3', 'NAME': '/tmp/e2e/db.sqlite3'})
        self.assertTrue(ok, why)

    def test_sqlite_url_is_refused(self):
        from e2e.safety import database_is_local

        ok, _why = database_is_local(
            {'ENGINE': 'django.db.backends.sqlite3', 'NAME': 'postgres://x/y'})
        self.assertFalse(ok)

    def test_remote_postgres_is_refused(self):
        from e2e.safety import database_is_local

        ok, why = database_is_local({
            'ENGINE': 'django.db.backends.postgresql', 'HOST': 'db.example.com'})
        self.assertFalse(ok)
        self.assertIn('not this machine', why)

    def test_other_engines_are_refused(self):
        from e2e.safety import database_is_local

        ok, _why = database_is_local({'ENGINE': 'django.db.backends.mysql', 'NAME': 'x'})
        self.assertFalse(ok)
