"""`scripts/deploy.sh` (DEPLOY_PIPELINE_PLAN Phases 2-3) is a fixed, testable order.

These tests pin the safety properties the runbook relies on, without ever
running a real deploy: the step order in the script text, that no command
targets another project's containers, that images are addressed by an
immutable tag and never by the floating one, and — when a bash is available —
that ``--dry-run`` prints the plan and that tag validation rejects junk.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


def _repo_root() -> Path:
    return Path(settings.BASE_DIR).parent


def _script() -> Path:
    return _repo_root() / "scripts" / "deploy.sh"


def _text() -> str:
    return _script().read_text(encoding="utf-8")


def _steps_text() -> str:
    """The script from the step functions down (constants above them name
    the tag file etc., which would spoil a plain index-order check)."""
    text = _text()
    marker = "# --- Steps"
    return text[text.index(marker):] if marker in text else text


def _wsl_path(path: Path) -> str:
    drive = path.drive[0].lower()
    rest = str(path)[len(path.drive):].replace("\\", "/")
    return f"/mnt/{drive}{rest}"


def _run_bash(script_args, snippet=None, env=None):
    """Run bash with cwd at the repo root, including under WSL bash on
    Windows (which does not inherit a Windows cwd)."""
    bash = shutil.which("bash")
    if bash is None:
        return None
    bash_low = bash.lower()
    is_wsl = os.name == "nt" and (
        "windowsapps" in bash_low or "system32" in bash_low
    )
    cwd = _wsl_path(_repo_root()) if is_wsl else str(_repo_root())
    full_env = {**os.environ, **(env or {})}
    if snippet is not None:
        # No positional parameters: WSL's bash.exe drops the arguments after
        # a -c string, so the directory is baked into the command instead.
        argv = [bash, "-c", f"cd '{cwd}' && {snippet}"]
    else:
        # Invoke the script by absolute path: same WSL quirk, and this form
        # needs no working directory at all.
        script = _wsl_path(_script()) if is_wsl else str(_script())
        if is_wsl:
            # WSL only inherits Windows env vars named in WSLENV, so bake
            # the test's assignments into the command instead.
            parts = [f"{k}={shlex.quote(v)}" for k, v in (env or {}).items()]
            parts += [f"bash {shlex.quote(script)}"]
            parts += [shlex.quote(a) for a in script_args]
            argv = [bash, "-c", " ".join(parts)]
        else:
            argv = [bash, script, *script_args]
    return subprocess.run(
        argv, capture_output=True, text=True, timeout=60,
        env=full_env, check=False,
    )


def _code_lines(text: str) -> str:
    """The script with comment lines removed (comments may *name* the
    containers we must never restart; commands must not)."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


class DeployScriptTests(SimpleTestCase):
    def test_script_exists(self):
        self.assertTrue(_script().is_file(), "scripts/deploy.sh is missing")

    def test_steps_run_in_the_fixed_order(self):
        text = _steps_text()
        markers = [
            "python manage.py check_env",          # step 0
            "backup_db",                           # step 1
            "aiaas-backend:$TARGET_TAG",           # step 2: pull by tag
            "manage.py migrate",                   # step 3: one-off migrate
            "up -d",                               # step 4: start new app
            "/api/health/",                        # step 5: health check
            ".deployed-tag",                       # record deployed tag
        ]
        positions = []
        for marker in markers:
            self.assertIn(marker, text, f"deploy.sh is missing: {marker}")
            positions.append(text.index(marker))
        self.assertEqual(
            positions, sorted(positions),
            f"deploy steps out of order: {list(zip(markers, positions))}",
        )

    def test_migrations_are_a_one_off_container_not_boot(self):
        code = _code_lines(_steps_text())
        self.assertIn("run --rm", code)
        self.assertIn("python manage.py check_env", code)
        self.assertIn("forward-only", code)

    def test_no_command_touches_the_other_project_or_uses_latest(self):
        code = _code_lines(_text())
        self.assertNotIn(":latest", code)
        self.assertNotIn("ngu-", code)
        self.assertNotIn("edge-caddy", code)
        self.assertNotIn("remove-orphans", code)
        self.assertNotIn("system prune", code)
        # Every compose invocation goes through the variable that names the
        # AIAAS compose files explicitly (base + sha-override), so the repo's
        # prod file (with its own caddy service) is never run on the VM.
        self.assertIn("docker-compose.deploy.yml", code)
        self.assertIn("--dry-run", code)

    def test_backend_image_ships_pg_dump_so_backup_db_works_on_postgres(self):
        dockerfile = (_repo_root() / "Backend" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("postgresql-client", dockerfile)

    def test_prod_compose_overrides_debug_and_cors_from_env_file(self):
        compose = (_repo_root() / "docker-compose.prod.yml").read_text(encoding="utf-8")
        self.assertIn('DEBUG: "False"', compose)
        self.assertIn('CORS_ALLOW_ALL_ORIGINS: "False"', compose)

    def test_env_example_says_it_is_not_the_production_env(self):
        example = (_repo_root() / "Backend" / ".env.example").read_text(encoding="utf-8")
        self.assertIn("not the production", example.lower())

    # -- functional, via bash when one is available -------------------------

    def _bash(self, *args, env=None):
        proc = _run_bash(list(args), env=env)
        if proc is None:
            self.skipTest("no bash on this machine; dry-run cannot be exercised")
        return proc

    def test_dry_run_prints_the_plan_in_order(self):
        proc = self._bash(
            "--dry-run", "--tag", "abc1234", "--previous-tag", "def5678",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertIn("[dry-run]", out)
        self.assertIn("kaushaljainai/aiaas-backend:abc1234", out)
        markers = [
            "python manage.py check_env",
            "backup_db",
            "kaushaljainai/aiaas-backend:abc1234",
            "manage.py migrate",
            "up -d",
            "/api/health/",
            ".deployed-tag",
        ]
        positions = [out.index(m) for m in markers]
        self.assertEqual(positions, sorted(positions), out)

    def test_dry_run_rejects_the_floating_tag_and_junk_tags(self):
        for bad in ("latest", "bad/tag", ""):
            args = ["--dry-run", "--tag", bad] if bad else ["--dry-run"]
            if bad:
                proc = self._bash(*args)
                self.assertNotEqual(proc.returncode, 0, f"tag {bad!r} accepted")

    def test_rollback_uses_the_previous_tag(self):
        proc = self._bash(
            "--dry-run", "--rollback",
            env={"DEPLOY_PREVIOUS_TAG": "def5678"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("kaushaljainai/aiaas-backend:def5678", proc.stdout)

    def test_tag_validation_logic_when_sourced(self):
        snippet = (
            'source scripts/deploy.sh; '
            'valid_tag abc1234 && valid_tag "a.b-c_d" && '
            '! valid_tag latest && ! valid_tag Latest && '
            '! valid_tag "" && ! valid_tag "bad/tag" && ! valid_tag "bad tag"'
        )
        proc = _run_bash([], snippet=snippet)
        if proc is None:
            self.skipTest("no bash on this machine")
        self.assertEqual(proc.returncode, 0, proc.stderr)
