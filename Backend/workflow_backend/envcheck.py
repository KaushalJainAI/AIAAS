"""The one required/optional settings table, checked all at once.

`check_env` (and the dev scripts, and the deploy pipeline's `deploy.sh`) read
this table instead of scattering `os.environ` guesses. It is deliberately
*not* a second copy of `settings/base.py`: every entry below was verified
against a place that actually reads the variable, and the `purpose` says what
breaks when it is missing.

Verified against `settings/base.py` (2026-12):

- `SECRET_KEY` — hard error from base.py when DEBUG is off; an ephemeral
  fallback key under DEBUG. So: required when not DEBUG, warning under DEBUG.
- `CREDENTIAL_ENCRYPTION_KEY` — base.py raises `ImproperlyConfigured` at
  import when unset, in every mode. Must be a real Fernet key.
- `OPENROUTER_API_KEY` (alias `OPEN_ROUTER_KEY`) — the platform key the
  default provider resolves through (`credentials/resolution.py::
  PLATFORM_ENV_KEYS`, `llm/access.py`). The server boots without it, but no
  chat/agent turn can pay for a model until a user adds their own credential
  — which is why the dev scripts offer `--lenient` and production does not.
- Conditional pairs that are useless half-set: Google OAuth client id/secret
  (base.py `GOOGLE_OAUTH_*`), the VAPID keypair (Web Push), and the AWS pair
  when `USE_S3=True`.
- `DEBUG` itself: base.py compares `== 'True'`, so `DEBUG=yes` silently
  means False. Malformed is an error here instead of a surprise.
- Integer settings base.py `int()`s at import (`EMAIL_PORT` and the sweep
  intervals): a malformed one crashes settings import before `check_env`
  can run in-process, so these entries exist for the `--env-file` path and
  for tests — the pure function can be exercised against any mapping.

`TAVILY_API_KEY` is in `.env.example` but nothing in Python reads it
(verified by grep); it is intentionally absent from this table rather than
blessed as required.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

PLACEHOLDER_MARKERS = ('your-', 'your_', 'changeme', 'change-me', 'placeholder', 'example-key', 'xxx')
KNOWN_DEV_SECRET = 'django-insecure-dev-only-key-not-for-production'


@dataclass(frozen=True)
class SettingSpec:
    name: str
    purpose: str
    where_to_get: str
    # 'always' | 'not_debug' | 'conditional' | 'optional'
    required: str = 'always'
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Problem:
    name: str
    severity: str  # 'error' | 'warning'
    message: str
    purpose: str = ''
    where_to_get: str = ''

    def __str__(self):  # pragma: no cover - trivial
        return f'{self.name}: {self.message}'


SPECS: tuple[SettingSpec, ...] = (
    SettingSpec(
        'SECRET_KEY',
        'Signs JWTs and session cookies; base.py refuses to start without it when DEBUG is off.',
        'Generate one: python -c "import secrets; print(secrets.token_urlsafe(50))"',
        required='not_debug',
    ),
    SettingSpec(
        'CREDENTIAL_ENCRYPTION_KEY',
        'Fernet key encrypting every stored credential; base.py raises at import when unset.',
        'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"',
    ),
    SettingSpec(
        'OPENROUTER_API_KEY',
        'Platform key for the default model provider (chat, agents, voice, guest chat); '
        'without it only users with their own saved credential can run a model.',
        'https://openrouter.ai/keys',
        aliases=('OPEN_ROUTER_KEY',),
    ),
    SettingSpec(
        'DATABASE_URL',
        'Optional Postgres/SQLite DSN; when set it overrides DB_ENGINE/POSTGRES_* entirely.',
        'Your Postgres DSN, e.g. postgres://user:pass@host:5432/db',
        required='optional',
    ),
    SettingSpec(
        'REDIS_URL',
        'Broker/channel/cache Redis. Required-shaped only when USE_REDIS_CHANNEL_LAYER=True '
        'or RUN_WORKFLOWS_ASYNC=True (base.py defaults it to redis://localhost:6379/0).',
        'A running Redis, e.g. via docker compose.',
        required='conditional',
    ),
    SettingSpec(
        'AWS_ACCESS_KEY_ID',
        'S3 credentials, needed as a pair when USE_S3=True.',
        'Your AWS IAM user / access key console.',
        required='conditional',
    ),
    SettingSpec(
        'AWS_SECRET_ACCESS_KEY',
        'S3 credentials, needed as a pair when USE_S3=True.',
        'Shown once when the AWS access key is created.',
        required='conditional',
    ),
    SettingSpec(
        'GOOGLE_OAUTH_CLIENT_ID',
        'Google sign-in and Google connectors; useless without its secret.',
        'Google Cloud Console > APIs & Services > Credentials (OAuth client).',
        required='conditional',
    ),
    SettingSpec(
        'GOOGLE_OAUTH_CLIENT_SECRET',
        'Google sign-in and Google connectors; useless without its client id.',
        'Google Cloud Console > APIs & Services > Credentials (OAuth client).',
        required='conditional',
    ),
    SettingSpec(
        'VAPID_PUBLIC_KEY',
        'Web Push public key; useless without the private half (server serves the public one).',
        'python manage.py generate_vapid_keys',
        required='conditional',
    ),
    SettingSpec(
        'VAPID_PRIVATE_KEY',
        'Web Push private key; never leaves the server. Useless without the public half.',
        'python manage.py generate_vapid_keys',
        required='conditional',
    ),
    SettingSpec(
        'NVIDIA_API_KEY',
        'Platform fallback key for the nvidia provider (context summary / vision witness routes).',
        'https://build.nvidia.com (API keys).',
        required='optional',
    ),
)

_SPEC_BY_NAME = {s.name: s for s in SPECS}

#: Settings base.py int()s at import; malformed values crash import, so the
#: pure check exists mainly for `--env-file` runs and tests.
INT_SETTINGS = (
    'EMAIL_PORT',
    'HITL_REMINDER_SWEEP_SECONDS',
    'OUTBOUND_HOLD_SECONDS',
    'RECYCLE_BIN_RETENTION_DAYS',
    'RUN_DETAIL_RETENTION_DAYS',
    'SOLUTION_STALE_SWEEP_SECONDS',
)

PAIRS = (
    ('GOOGLE_OAUTH_CLIENT_ID', 'GOOGLE_OAUTH_CLIENT_SECRET'),
    ('VAPID_PUBLIC_KEY', 'VAPID_PRIVATE_KEY'),
)


def required_names() -> tuple[str, ...]:
    """Names `.env.example` must document (+++ always/not_debug core set)."""
    return tuple(s.name for s in SPECS if s.required in ('always', 'not_debug'))


def _is_placeholder(value: str) -> bool:
    v = value.strip().lower()
    return bool(v) and (v.startswith('<') or any(m in v for m in PLACEHOLDER_MARKERS))


def _value(env, spec: SettingSpec) -> str:
    for name in (spec.name, *spec.aliases):
        raw = env.get(name)
        if raw is not None and str(raw).strip():
            return str(raw).strip()
    return ''


def _valid_fernet(value: str) -> bool:
    try:
        from cryptography.fernet import Fernet

        Fernet(value.encode())
        return True
    except Exception:
        return False


def evaluate(env, *, debug: bool | None = None, lenient: bool = False) -> list[Problem]:
    """Every missing/malformed setting in `env`, at once. Pure: no Django."""
    # settings/local.py's env loader leaves `KEY=   # comment` as the literal
    # comment text; a comment-only value is blank there, not a real value.
    env = {
        k: ('' if str(v).strip().startswith('#') else v)
        for k, v in dict(env).items()
    }
    problems: list[Problem] = []

    def add(name, message, severity='error'):
        spec = _SPEC_BY_NAME.get(name)
        problems.append(Problem(
            name=name,
            severity='warning' if (lenient and severity == 'error') else severity,
            message=message,
            purpose=spec.purpose if spec else '',
            where_to_get=spec.where_to_get if spec else '',
        ))

    # DEBUG shape: base.py reads it as `== 'True'`.
    raw_debug = str(env.get('DEBUG', '')).strip()
    if raw_debug and raw_debug not in ('True', 'False'):
        add('DEBUG', f"must be exactly 'True' or 'False' (base.py compares == 'True'), got {raw_debug!r}")
    is_debug = (raw_debug == 'True') if debug is None else debug

    # SECRET_KEY
    secret = _value(env, _SPEC_BY_NAME['SECRET_KEY'])
    if not secret or _is_placeholder(secret):
        add('SECRET_KEY', 'missing or placeholder',
            severity='warning' if is_debug else 'error')
    elif secret == KNOWN_DEV_SECRET and not is_debug:
        add('SECRET_KEY', 'is the well-known ephemeral dev fallback; set a real secret when DEBUG is off')
    elif len(secret) < 16:
        add('SECRET_KEY', 'too short to sign tokens safely (use at least 16 random characters)',
            severity='warning' if is_debug else 'error')

    # CREDENTIAL_ENCRYPTION_KEY
    fernet = _value(env, _SPEC_BY_NAME['CREDENTIAL_ENCRYPTION_KEY'])
    if not fernet or _is_placeholder(fernet):
        add('CREDENTIAL_ENCRYPTION_KEY', 'missing or placeholder; the server will not import without it')
    elif not _valid_fernet(fernet):
        add('CREDENTIAL_ENCRYPTION_KEY', 'not a valid Fernet key')

    # OPENROUTER_API_KEY (+ alias)
    spec = _SPEC_BY_NAME['OPENROUTER_API_KEY']
    if not _value(env, spec) or _is_placeholder(_value(env, spec)):
        add('OPENROUTER_API_KEY', 'missing or placeholder; no platform model key for the default provider')

    # DATABASE_URL shape
    db_url = str(env.get('DATABASE_URL', '')).strip()
    if db_url:
        scheme = urlparse(db_url).scheme
        if scheme not in ('postgres', 'postgresql', 'sqlite'):
            add('DATABASE_URL', f'unsupported scheme {scheme!r} (expected postgres, postgresql or sqlite)')
    elif str(env.get('DB_ENGINE', '')).strip().lower() in ('postgres', 'postgresql'):
        if not str(env.get('POSTGRES_PASSWORD', '')).strip():
            add('POSTGRES_PASSWORD', 'DB_ENGINE=postgres but no POSTGRES_PASSWORD set',
                severity='warning')

    # REDIS_URL shape, only when something actually uses Redis
    uses_redis = str(env.get('USE_REDIS_CHANNEL_LAYER', '')).strip() == 'True' or \
        str(env.get('RUN_WORKFLOWS_ASYNC', '')).strip() == 'True'
    if uses_redis:
        redis_url = str(env.get('REDIS_URL', '')).strip()
        if redis_url and urlparse(redis_url).scheme not in ('redis', 'rediss', 'unix'):
            add('REDIS_URL', f'malformed Redis URL {redis_url!r}')

    # Conditional AWS pair
    if str(env.get('USE_S3', '')).strip().lower() in ('true', '1', 'yes'):
        for name in ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY'):
            if not str(env.get(name, '')).strip():
                add(name, 'USE_S3=True but this S3 credential is missing')

    # Half-set pairs
    for first, second in PAIRS:
        a, b = str(env.get(first, '')).strip(), str(env.get(second, '')).strip()
        if bool(a) != bool(b):
            missing = second if a else first
            add(missing, f'{missing} is missing while its pair is set; the two are only usable together')

    # Integer settings
    for name in INT_SETTINGS:
        raw = str(env.get(name, '')).strip()
        if raw:
            try:
                int(raw)
            except ValueError:
                add(name, f'must be an integer, got {raw!r}')

    return problems


def parse_env_file(path) -> dict[str, str]:
    """Tiny `.env` reader: `KEY=value # comment`, quotes tolerated."""
    out: dict[str, str] = {}
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        value = value.strip()
        # `KEY=   # comment` (the .env.example shape) is a blank value with a
        # comment, not the comment as the value.
        if value.startswith('#'):
            value = ''
        else:
            value = value.split(' #', 1)[0].strip().strip('"').strip("'")
        # A commented-out assignment (`# CHANGE_HISTORY_DAYS=30`) is skipped
        # by the startswith('#') check above; trailing comments without a
        # space before '#' are rare enough in our example to leave alone.
        out[key] = value
    return out


def example_problems(env) -> list[Problem]:
    """Drift check: every core-required name must be *documented* in the file.

    Presence of the key is what is checked, not its value — `.env.example`
    ships blank secrets by design, and `check_env --env-file .env.example`
    (value mode) is expected to list those blanks as problems.
    """
    problems = []
    for name in required_names():
        spec = _SPEC_BY_NAME[name]
        names = (spec.name, *spec.aliases)
        if not any(n in env for n in names):
            problems.append(Problem(
                name=name, severity='error',
                message=f'not documented in the env file (expected one of {", ".join(names)})',
                purpose=spec.purpose, where_to_get=spec.where_to_get,
            ))
    return problems
