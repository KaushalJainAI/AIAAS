"""
Base Django settings — shared across all environments.
Do NOT import this directly. Use settings.local or settings.deployment.
"""

import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Backend/ directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent


def _split_env_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(',') if item.strip()]


# SQLite is the dev database (production is PostgreSQL). Three processes can
# still share the file — runserver, a Celery worker, a management command — and
# in its default rollback-journal mode every writer blocks every reader. WAL
# lets readers proceed during a write, and IMMEDIATE takes the write lock at
# BEGIN rather than on the first write, which is what turns a mid-transaction
# lock upgrade ("database is locked", after the full timeout) into an ordinary
# wait at the start. Both are Django 5.1+ options.
_SQLITE_OPTIONS = {
    'timeout': 20,
    'transaction_mode': 'IMMEDIATE',
    'init_command': (
        'PRAGMA journal_mode=WAL;'
        'PRAGMA synchronous=NORMAL;'
    ),
}


def _postgres_connection(sslmode: str) -> dict:
    """`CONN_MAX_AGE` and `OPTIONS` for a PostgreSQL connection.

    Pooled by default. Under ASGI Django's docs say to disable persistent
    connections and use the backend's own pool, and production had done only
    the first half: `DB_CONN_MAX_AGE=0` (a held connection per Daphne thread
    exhausted Postgres), which means every request connected and authenticated
    from scratch — and a chat turn makes fifteen-odd ORM hops before its first
    token. Django 5.1's psycopg 3 pool reuses them instead.

    `max_size` is a hard ceiling per process, which is the property the old
    setting was protecting: it must stay under the server's `max_connections`
    (25 in docker-compose.prod.yml) with room for psql, migrations and a
    checkpointer. A detached run holds its connection until `spawn()` releases
    it, so the pool is sized for concurrent runs, not concurrent requests.
    `DB_POOL=False` restores per-request connections and honours
    `DB_CONN_MAX_AGE`; the pool refuses a non-zero one.
    """
    options: dict = {}
    if sslmode:
        options['sslmode'] = sslmode
    if os.environ.get('DB_POOL', 'True') == 'True':
        options['pool'] = {
            'min_size': int(os.environ.get('DB_POOL_MIN_SIZE', '2')),
            'max_size': int(os.environ.get('DB_POOL_MAX_SIZE', '12')),
            'timeout': float(os.environ.get('DB_POOL_TIMEOUT', '20')),
        }
        return {'CONN_MAX_AGE': 0, 'OPTIONS': options}
    return {
        'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '0')),
        'OPTIONS': options,
    }


def _database_config():
    database_url = os.environ.get('DATABASE_URL', '').strip()

    if database_url:
        parsed = urlparse(database_url)
        query_params = parse_qs(parsed.query)
        engine_map = {
            'postgres': 'django.db.backends.postgresql',
            'postgresql': 'django.db.backends.postgresql',
            'sqlite': 'django.db.backends.sqlite3',
        }
        engine = engine_map.get(parsed.scheme)

        if engine == 'django.db.backends.sqlite3':
            db_name = parsed.path or '/app/data/db.sqlite3'
            return {
                'ENGINE': engine,
                'NAME': db_name.lstrip('/'),
                'OPTIONS': _SQLITE_OPTIONS,
            }

        if engine:
            sslmode = query_params.get('sslmode', [os.environ.get('DB_SSLMODE', '')])[0]
            return {
                'ENGINE': engine,
                'NAME': parsed.path.lstrip('/'),
                'USER': parsed.username or '',
                'PASSWORD': parsed.password or '',
                'HOST': parsed.hostname or '',
                'PORT': str(parsed.port or ''),
                **_postgres_connection(sslmode),
            }

    db_engine = os.environ.get('DB_ENGINE', 'sqlite').strip().lower()
    if db_engine in {'postgres', 'postgresql'}:
        return {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('POSTGRES_DB', 'aiaas'),
            'USER': os.environ.get('POSTGRES_USER', 'postgres'),
            'PASSWORD': os.environ.get('POSTGRES_PASSWORD', ''),
            'HOST': os.environ.get('POSTGRES_HOST', 'localhost'),
            'PORT': os.environ.get('POSTGRES_PORT', '5432'),
            **_postgres_connection(os.environ.get('DB_SSLMODE', '').strip()),
        }

    # Resolve a relative SQLITE_PATH against BASE_DIR, never against the current
    # working directory: manage.py runs from Backend/ while instance/scripts/ and
    # the harnesses run from the repo root, and a cwd-relative path silently gives
    # each of them a *different* database file.
    sqlite_path = Path(os.environ.get('SQLITE_PATH', 'db.sqlite3'))
    if not sqlite_path.is_absolute():
        sqlite_path = BASE_DIR / sqlite_path

    return {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': sqlite_path,
        'OPTIONS': _SQLITE_OPTIONS,
    }


DEBUG = os.environ.get('DEBUG', 'False') == 'True'

#: Shared secret an automated E2E client presents (header `X-E2E-Bypass-Token`)
#: to be exempted from the *rate limits only* -- see
#: `core.http.throttling.is_test_client`. Blank disables the whole mechanism,
#: which is the default and what production should keep: the throttles are a
#: brute-force guard, and the adversarial harness asserts they still fire.
E2E_THROTTLE_BYPASS_TOKEN = os.environ.get('E2E_THROTTLE_BYPASS_TOKEN', '')

# A missing SECRET_KEY must never silently fall back to a shared, well-known
# value in production: that key signs JWTs and session cookies, so a known key
# lets anyone forge either. In DEBUG we tolerate an ephemeral dev key; outside
# DEBUG an unset key is a hard configuration error.
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-dev-only-key-not-for-production'
    else:
        raise RuntimeError(
            'SECRET_KEY environment variable is required when DEBUG is False.'
        )

ALLOWED_HOSTS = [
    'localhost',
    '127.0.0.1',
    '.ngrok-free.app',
    '.ngrok-free.dev',
    os.environ.get('PUBLIC_URL', '').replace('https://', '').replace('http://', '').split('/')[0],
]
ALLOWED_HOSTS.extend(_split_env_list(os.environ.get('ALLOWED_HOSTS', '')))
ALLOWED_HOSTS = [h for h in ALLOWED_HOSTS if h]

# Trust the same hostnames for CSRF (needed for the admin / cookie-auth POSTs
# over HTTPS; the JWT API auth is header-based and does not rely on this).
CSRF_TRUSTED_ORIGINS = [
    f'https://{h}' for h in ALLOWED_HOSTS
    if h and not h.startswith('.') and h not in ('localhost', '127.0.0.1')
]
CSRF_TRUSTED_ORIGINS += ['http://localhost:5173', 'http://localhost:3000', 'http://localhost:8000']

# The address people open the app at, for absolute links in link previews
# (core/http/preview.py). PUBLIC_URL is the dev default (the Telegram webhook
# reads it too), and the production site is the last resort, so a preview
# never carries a relative or empty URL.
PUBLIC_SITE_URL = (
    os.environ.get('PUBLIC_SITE_URL')
    or os.environ.get('PUBLIC_URL')
    or 'https://aiaas.kaushaljain.com'
).strip().rstrip('/')

INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'drf_spectacular',
    'rest_framework_simplejwt',
    # Without this app `BLACKLIST_AFTER_ROTATION` is a silent no-op: simplejwt
    # catches the AttributeError and a rotated refresh token stays usable for
    # its whole 30 days (S11, docs/SECURITY_REVIEW_FIX_PLAN.md).
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'channels',
    'django.contrib.sites',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'dj_rest_auth',
    'dj_rest_auth.registration',
    'core',
    'llm',
    'agents',
    'credentials',
    'inference',
    'logs',
    'streaming',
    'templates',
    'mcp_integration',
    'skills',
    'chat',
    'browsing',
    'esign',
    'messaging',
    'datasources',
    'django_celery_beat',
    'notifications',
    'imagine',
    'tools_config',
    'workspaces',
    'missions',
    # Evaluation of sub-agents. Label is `eval` (singular): the deleted `evals`
    # app left inert `evals_*` tables and an `evals.0001_initial` row in dev
    # databases, so the new tables must not be named the same thing.
    'eval',
    # What an organisation has solved, found again by the next person
    # (`docs/SOLUTION_MEMORY_PLAN.md`).
    'solutions',
]

SITE_ID = 1

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Serves STATIC_ROOT itself. runserver only serves static when DEBUG is on,
    # so with DEBUG=False the admin loaded with no CSS; nginx proxies /static
    # straight through to Django, so there was nothing else to fall back on.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'core.http.middleware.RequestLoggingMiddleware',
    'core.http.middleware.InputSanitizationMiddleware',
    'core.http.middleware.RateLimitHeaderMiddleware',
]

ROOT_URLCONF = 'workflow_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'workflow_backend.wsgi.application'

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

DATABASES = {
    'default': _database_config()
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATICFILES_DIRS = [d for d in [BASE_DIR / 'static'] if d.exists()]
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_ROOT = BASE_DIR / 'media' / 'documents'

FAISS_INDEX_DIR = BASE_DIR / 'media' / 'indices'
FAISS_INDEX_DIR.mkdir(parents=True, exist_ok=True)

# ── S3 (django-storages) — mirrors the NGU project's pattern ─────────────
USE_S3 = os.environ.get('USE_S3', 'False').lower() in ('true', '1', 'yes')

if USE_S3:
    # django-storages is only registered when S3 is actually enabled
    # (the package lives in requirements-linux.txt, not the Windows requirements).
    if 'storages' not in INSTALLED_APPS:
        INSTALLED_APPS.append('storages')

    AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY_ID', '')
    AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET_ACCESS_KEY', '')
    AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME', 'aiaas-bucket-07')
    AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', 'ap-south-1')
    AWS_S3_SIGNATURE_VERSION = os.environ.get('AWS_S3_SIGNATURE_VERSION', 's3v4')

    AWS_S3_CUSTOM_DOMAIN = f'{AWS_STORAGE_BUCKET_NAME}.s3.{AWS_S3_REGION_NAME}.amazonaws.com'
    AWS_S3_OBJECT_PARAMETERS = {'CacheControl': 'max-age=86400'}
    AWS_DEFAULT_ACL = None            # Bucket policy controls access, not ACL
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = False      # Public, unsigned URLs

    STATIC_LOCATION = os.environ.get('AWS_STATIC_LOCATION', 'aiaas/static')
    MEDIA_LOCATION = os.environ.get('AWS_MEDIA_LOCATION', 'aiaas/media')

    STORAGES = {
        'default': {
            'BACKEND': 'storages.backends.s3boto3.S3Boto3Storage',
            'OPTIONS': {'location': MEDIA_LOCATION},
        },
        'staticfiles': {
            'BACKEND': 'storages.backends.s3boto3.S3StaticStorage',
            'OPTIONS': {'location': STATIC_LOCATION},
        },
    }

    STATIC_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/{STATIC_LOCATION}/'
    MEDIA_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/{MEDIA_LOCATION}/'
else:
    STATIC_URL = '/static/'
    MEDIA_URL = '/media/'

# ---------------------------------------------------------------------------
# Remote browser
# ---------------------------------------------------------------------------
# For `browse_page` / `browser_act` (browsing/engine.py). `none` offers neither
# tool; `remote` drives a Browserless-compatible API. No browser runs on this
# box — Chromium does not fit beside the app.
BROWSER_ENGINE = os.environ.get('BROWSER_ENGINE', 'none')
BROWSER_REMOTE_URL = os.environ.get('BROWSER_REMOTE_URL', '')
BROWSER_API_TOKEN = os.environ.get('BROWSER_API_TOKEN', '')
#: A logged-in profile idles this long before the sweep closes it, and lives
#: at most this long whatever is happening. Bounds a run's blast radius rather
#: than the box: the provider holds the profile, we hold the row.
BROWSER_SESSION_IDLE_SECONDS = int(os.environ.get('BROWSER_SESSION_IDLE_SECONDS', '600'))
BROWSER_SESSION_MAX_SECONDS = int(os.environ.get('BROWSER_SESSION_MAX_SECONDS', '3600'))
#: How long the last picture of a browser call stays viewable (`browsing/frames.py`).
#: Kept in the cache, never on disk, and only ever for the user who ran the call.
BROWSER_FRAME_TTL_SECONDS = int(os.environ.get('BROWSER_FRAME_TTL_SECONDS', '3600'))

# ---------------------------------------------------------------------------
# Voice and e-sign
# ---------------------------------------------------------------------------
# One-door engines: with no engine the tools are not offered, never
# offered-then-refusing. Heavy work never runs on the app box. Speech-to-text
# and text-to-speech both default to OpenRouter on the platform key (see
# `voice/stt.py` and `voice/tts.py`; each is unavailable while
# OPENROUTER_API_KEY is unset) — e-sign is the only one still off by default.
# TTS defaulted to `none` until 2026-10-10 with no second engine ever
# configured (`TTS_REMOTE_URL` unset), so `text_to_speech` and `/speak`
# answered "no speech engine" in every environment, including production,
# from the day the tool shipped; flipping the default is the actual fix —
# requiring an env var nobody would think to add is how that stayed broken.
STT_ENGINE = os.environ.get('STT_ENGINE', 'openrouter')

# A chat web search also fetches an image strip (`chat/turn/agent.py::
# _fetch_companion_images`). On by default; `settings/test.py` turns it off so
# no test reaches the internet.
CHAT_COMPANION_IMAGES = os.environ.get('CHAT_COMPANION_IMAGES', 'True').lower() in ('true', '1', 'yes')
STT_MODEL = os.environ.get('STT_MODEL', 'openai/whisper-large-v3-turbo')
#: The chat mic's cap on one clip. ~2 minutes of browser Opus is well under;
#: a bigger body is refused before anything is sent or spent.
STT_MAX_UPLOAD_BYTES = int(os.environ.get('STT_MAX_UPLOAD_BYTES', str(10 * 1024 * 1024)))
STT_REMOTE_URL = os.environ.get('STT_REMOTE_URL', '')
STT_API_TOKEN = os.environ.get('STT_API_TOKEN', '')
TTS_ENGINE = os.environ.get('TTS_ENGINE', 'openrouter')
# Which model/voice speaks is `voice.tts.resolve_voice()`'s job (caller choice,
# then the user's `UserProfile.tts_model`/`tts_voice`, then
# `voice.tts.DEFAULT_TTS_MODEL`/`DEFAULT_TTS_VOICE`) — no separate settings
# knob, so there is one place that decision is made, not two.
TTS_REMOTE_URL = os.environ.get('TTS_REMOTE_URL', '')
TTS_API_TOKEN = os.environ.get('TTS_API_TOKEN', '')
# Decision models (`llm/decisions.py`, the `decide` tool): the platform
# default when a user has not picked one in Settings. A router alias so it
# survives individual releases being retired; blank = the module's default.
DECISION_PROVIDER = os.environ.get('DECISION_PROVIDER', 'openrouter')
DECISION_MODEL = os.environ.get('DECISION_MODEL', '~typesafe/jev-latest')
ESIGN_ENGINE = os.environ.get('ESIGN_ENGINE', 'none')
ESIGN_REMOTE_URL = os.environ.get('ESIGN_REMOTE_URL', '')
ESIGN_API_TOKEN = os.environ.get('ESIGN_API_TOKEN', '')

# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------
# Inbound rows are a window, not an archive: purged after this many days.
MESSAGING_RETENTION_DAYS = int(os.environ.get('MESSAGING_RETENTION_DAYS', '90'))
# Provider verification. Slack signs every event; WhatsApp verifies the
# handshake token. Start both verifications on day one — Business verification
# and SMS DLT registration take days to weeks and must not block the code.
SLACK_SIGNING_SECRET = os.environ.get('SLACK_SIGNING_SECRET', '')
WHATSAPP_VERIFY_TOKEN = os.environ.get('WHATSAPP_VERIFY_TOKEN', '')
# Inbound signature secrets (N4). Unset means that channel's webhook refuses
# everything, the same fail-closed rule as SLACK_SIGNING_SECRET.
WHATSAPP_APP_SECRET = os.environ.get('WHATSAPP_APP_SECRET', '')
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN', '')
# SMS route: none | msg91 | twilio. MSG91 for India (needs DLT sender and
# template ids on the connection); Twilio is not wired yet.
SMS_ENGINE = os.environ.get('SMS_ENGINE', 'none')

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
# Trust the owner's own configured database host as written, including private
# ranges, for self-hosted deployments. Off by default: with it off the P0
# egress guard applies to every database host.
DATA_ALLOW_PRIVATE_HOSTS = os.environ.get('DATA_ALLOW_PRIVATE_HOSTS', 'False') == 'True'

# ---------------------------------------------------------------------------
# Code execution sandbox
# ---------------------------------------------------------------------------
# `service` runs the `execute_python` tool in the hardened sidecar container
# (sandbox_service/) — real confinement, numpy/pandas available. `inprocess` is
# the weaker AST-guarded dev fallback in sandbox/safe_execution.py. The deployed
# image sets SANDBOX_ENGINE=service; a bare local runserver defaults to
# inprocess so it works with no sidecar. There is no automatic fallback between
# them — see sandbox/engine.py.
SANDBOX_ENGINE = os.environ.get('SANDBOX_ENGINE', 'inprocess')
SANDBOX_SERVICE_URL = os.environ.get('SANDBOX_SERVICE_URL', 'http://sandbox:8100')
SANDBOX_WALL_SECONDS = int(os.environ.get('SANDBOX_WALL_SECONDS', '10'))
SANDBOX_CPU_SECONDS = int(os.environ.get('SANDBOX_CPU_SECONDS', '8'))
SANDBOX_MEM_MB = int(os.environ.get('SANDBOX_MEM_MB', '384'))

# ---------------------------------------------------------------------------
# Compute workspaces (P5)
# ---------------------------------------------------------------------------
# One persistent machine per user. `none` (default) means the `compute` tools
# are not offered; `docker` is dev only; a provider name is production.
# Quotas are per tier (decision D8); idle hibernate after 15 min.
WORKSPACE_ENGINE = os.environ.get('WORKSPACE_ENGINE', 'none')
WORKSPACE_IDLE_SECONDS = int(os.environ.get('WORKSPACE_IDLE_SECONDS', '900'))
WORKSPACE_DISK_GB = int(os.environ.get('WORKSPACE_DISK_GB', '5'))
WORKSPACE_CPU_MINUTES_PER_DAY = int(os.environ.get('WORKSPACE_CPU_MINUTES_PER_DAY', '120'))
# Dev-only docker engine (`workspaces/engines/docker_dev.py`); refused unless DEBUG is on.
# The default image is built locally (`manage.py build_workspace_image`), never pulled.
WORKSPACE_DOCKER_IMAGE = os.environ.get('WORKSPACE_DOCKER_IMAGE', 'aiaas-workspace:latest')
WORKSPACE_DOCKER_RUNTIME = os.environ.get('WORKSPACE_DOCKER_RUNTIME', '')  # 'runsc' for gVisor
# A JVM, Node or Rust build needs more than 2g and, counting threads, more than 256 pids.
WORKSPACE_DOCKER_MEMORY = os.environ.get('WORKSPACE_DOCKER_MEMORY', '4g')
WORKSPACE_DOCKER_CPUS = os.environ.get('WORKSPACE_DOCKER_CPUS', '1')
WORKSPACE_DOCKER_PIDS = int(os.environ.get('WORKSPACE_DOCKER_PIDS', '1024'))

# ---------------------------------------------------------------------------
# Agent run checkpoints
# ---------------------------------------------------------------------------
# Where a run's graph state lives, and therefore whether a run survives the
# process that started it. `memory` is in-process and loses every in-flight run
# on restart; `sqlite` is a file beside the dev database; `postgres` is for a
# deployment with more than one process or a replaceable container. One door,
# no automatic fallback between them — see chat/turn/checkpoints.py.
#
# The dev default is `sqlite` rather than `memory` because the failure it
# prevents is invisible: an interrupted run leaves an ExecutionLog on `running`
# for ever and a user watching a stream attached to nothing.
AGENT_CHECKPOINTER = os.environ.get('AGENT_CHECKPOINTER', 'sqlite')
# Its own file, never db.sqlite3: checkpoint writes are heavy and would take
# SQLite's single write lock on the application database on every super-step.
AGENT_CHECKPOINT_PATH = os.environ.get('AGENT_CHECKPOINT_PATH', '')
AGENT_CHECKPOINT_DSN = os.environ.get('AGENT_CHECKPOINT_DSN', '')
# Cap for the Postgres saver's own pool, read from the
# `AGENT_CHECKPOINT_POOL_MAX` env var in chat/turn/checkpoints.py::_postgres
# (default 4). With app pool 10 + saver 4 the process holds at most 14 of the
# server's 25 max_connections — raise it only with the sum re-checked
# (docker-compose.prod.yml documents the math).
# How often to look for runs whose process is gone.
RUN_RECOVERY_SWEEP_SECONDS = int(
    os.environ.get('RUN_RECOVERY_SWEEP_SECONDS', '600')
)
# How often the run-detail retention sweep runs (daily; retention is in days).
RUN_DETAIL_RETENTION_SWEEP_SECONDS = int(
    os.environ.get('RUN_DETAIL_RETENTION_SWEEP_SECONDS', '86400')
)
# Model second opinion on image prompts and published pages, after the pattern
# floor (`core/safety/moderation.py`). Platform key pays; blank = off. Fails open.
CONTENT_MODERATION_MODEL = os.environ.get(
    'CONTENT_MODERATION_MODEL', 'openai/gpt-oss-safeguard-20b')
CONTENT_MODERATION_TIMEOUT_S = float(os.environ.get('CONTENT_MODERATION_TIMEOUT_S', '4'))
# Vision check on raw images in auto/full turns (`moderation.image_injection_check`).
# Platform key pays; blank model = off. Only `openrouter` has a route here. Fails open.
INJECTION_IMAGE_PROVIDER = os.environ.get('INJECTION_IMAGE_PROVIDER', 'openrouter')
INJECTION_IMAGE_MODEL = os.environ.get('INJECTION_IMAGE_MODEL', 'meta-llama/llama-4-scout')
# Reading scanned PDFs (`inference/ocr.py`): a page with no text layer is read
# from its picture, through `llm.access` (the user's own key first, else the
# platform key, charged as credits). Blank model = off: such pages stay unread
# and a chat upload holding them stays `scan_incomplete`. openrouter, openai or
# nvidia only. The daily cap is pages per account; 0 = no cap.
SCAN_OCR_PROVIDER = os.environ.get('SCAN_OCR_PROVIDER', 'openrouter')
SCAN_OCR_MODEL = os.environ.get('SCAN_OCR_MODEL', 'meta-llama/llama-4-scout')
SCAN_OCR_DAILY_PAGES = int(os.environ.get('SCAN_OCR_DAILY_PAGES', '200'))
# How often the mission sweep settles finished runs and starts due ones.
MISSION_SWEEP_SECONDS = int(os.environ.get('MISSION_SWEEP_SECONDS', '120'))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # Header-only JWT that also honours `tokens_valid_after` (S2). The
        # `?token=` query-param authenticator was removed (S3): the web app
        # never used it, and a token in a URL lands in logs and Referer.
        'core.auth.revocation.RevocableJWTAuthentication',
        'core.auth.authentication.APIKeyAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_RATES': {
        'anon': '100/hour',
        'user': '1000/hour',
        'login': '5/minute',
        'register': '3/minute',
        'compile': '10/minute',
        'execute': '5/minute',
        'chat': '20/hour',
        'stream': '20/minute',
        'imagine_generate': '30/hour',
        # File uploads (library, chat attachments, avatar, embedded images).
        # The storage quota bounds the total; this bounds the rate it fills.
        'upload': '300/hour',
        # The chat mic: one clip per request. What bounds its spend, since a
        # clip costs ~₹0.02 and the ledger counts whole rupees.
        'transcribe': '120/hour',
        # The speaker button: one reply's text per request.
        'speak': '120/hour',
        # The link preview in the side pane: one paid browser call per request.
        'browser_preview': '20/hour',
        # Cloning a GitHub repo into the workspace (POST only): each clone can
        # restart the workspace and run for minutes.
        'workspace_clone': '10/hour',
        # Code features: create, approve, replan and retry each start a paid run.
        'code_run': '30/hour',
        'password_reset': '10/hour',
        'password_change': '10/hour',
        # Resending the verification email (U5): each send is an email.
        'email_verify_resend': '5/hour',
        'guest_chat_min': '3/minute',
        'guest_chat_hour': '15/hour',
        'guest_chat_day': '50/day',
    },
}

# How many reverse proxies we run in front of Django. Every throttle (login,
# register, guest chat, anonymous) keys on the client address DRF reads from
# `X-Forwarded-For`; unset, it keys on the *whole* header, which a client can
# vary at will to dodge a limit. Production is two hops (Caddy, then the
# frontend's nginx), set in `deployment.py`. Unset locally, where there is no
# proxy and `REMOTE_ADDR` is the client. See `core/http/client_ip.py`.
_TRUSTED_PROXY_COUNT = os.environ.get('TRUSTED_PROXY_COUNT', '').strip()
REST_FRAMEWORK['NUM_PROXIES'] = int(_TRUSTED_PROXY_COUNT) if _TRUSTED_PROXY_COUNT else None

# --- Guest chat (anonymous OpenRouter free-router demo) ---
# NVIDIA_API_KEY is still read here: it remains the platform default key for
# authenticated users with no credential of their own (PLATFORM_ENV_KEYS in
# credentials/resolution.py). Guest chat no longer uses it.
NVIDIA_API_KEY = os.environ.get('NVIDIA_API_KEY', '')
# Which models guests get is NOT configurable here: chat/guest/runtime.py
# resolves every guest turn against the AIModel registry's free OpenRouter
# rows (`is_free`), pre-selecting the free-models router when a guest has not
# chosen one, and its key comes from OPENROUTER_API_KEY via
# platform_api_key(). An env override of the *model* would let a deploy
# quietly serve anonymous visitors on a model nobody chose to pay for, which
# is the opposite of what the free-only validation is for.
GUEST_CHAT_MAX_TOKENS = int(os.environ.get('GUEST_CHAT_MAX_TOKENS', '200000'))
# OpenRouter's limits on `:free` model ids, kept per key by `llm/free_tier.py`
# (docs, "Limits", read 2026-12-12): 20 requests a minute, and 50 a day, or
# 1,000 once the account has ever bought $10 of credits. The owner's account
# is on the 1,000 tier. A call past the minute cap waits for a slot; past the
# day cap it is refused until 00:00 UTC. 0 turns a cap off.
OPENROUTER_FREE_REQUESTS_PER_MINUTE = int(os.environ.get('OPENROUTER_FREE_REQUESTS_PER_MINUTE', '20'))
OPENROUTER_FREE_REQUESTS_PER_DAY = int(os.environ.get('OPENROUTER_FREE_REQUESTS_PER_DAY', '1000'))
GUEST_USER_EMAIL = os.environ.get('GUEST_USER_EMAIL', 'guest@aiaas.local')

SPECTACULAR_SETTINGS = {
    'TITLE': 'AIAAS API',
    'DESCRIPTION': 'AI as a Service — workflow orchestration, inference, credentials, and more.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'ENUM_NAME_OVERRIDES': {
        'CodeFeatureStatusEnum': 'workspaces.models.CodeFeature.STATUS_CHOICES',
    },
    'SECURITY': [
        {'jwtAuth': []},
        {'apiKeyAuth': []},
    ],
    'COMPONENTS': {
        'securitySchemes': {
            'jwtAuth': {
                'type': 'http',
                'scheme': 'bearer',
                'bearerFormat': 'JWT',
            },
            'apiKeyAuth': {
                'type': 'apiKey',
                'in': 'header',
                'name': 'X-API-Key',
            },
        },
    },
}

SIMPLE_JWT = {
    # The frontend silently refreshes on 401, so the access lifetime is
    # about request churn, not about staying logged in — 24h keeps a day's
    # worth of turns on one token. The refresh lifetime *is* the "logout
    # time": 30 days means a monthly visitor is still signed in. Rotation
    # stays on, so a stolen refresh token is single-use -- which is only true
    # because `token_blacklist` is installed (it was not until 2026-09-25).
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=24),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# These look unused, but a settings module *is* its namespace — Django reads
# these names off it directly, so the import is the assignment. The module is
# present; the guard only covers a build that strips it.
try:
    from workflow_backend.thresholds import (  # noqa: F401
        DATA_UPLOAD_MAX_MEMORY_SIZE,
        FILE_UPLOAD_MAX_MEMORY_SIZE,
        DATA_UPLOAD_MAX_NUMBER_FIELDS,
    )
except ImportError:
    pass

CORS_ALLOW_ALL_ORIGINS = os.environ.get('CORS_ALLOW_ALL_ORIGINS', 'False') == 'True'
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = _split_env_list(os.environ.get('CORS_ALLOWED_ORIGINS', ''))

ASGI_APPLICATION = 'workflow_backend.asgi.application'

REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
USE_REDIS_CHANNEL_LAYER = os.environ.get('USE_REDIS_CHANNEL_LAYER', 'False') == 'True'

if USE_REDIS_CHANNEL_LAYER:
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels_redis.core.RedisChannelLayer',
            'CONFIG': {'hosts': [REDIS_URL]},
        },
    }
else:
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels.layers.InMemoryChannelLayer',
        },
    }

# ── Cache ───────────────────────────────────────────────────────────────────
#
# There was no `CACHES` block here at all, which is not the same as there being
# no cache: Django falls back to `LocMemCache`, silently, per process. Every
# `django.core.cache` user was therefore holding a private copy that died with
# the worker — and the most expensive of them is `mcp_integration/tool_cache.py`,
# whose whole purpose is to keep a ~21-second cold `npx` off the front of a
# user's first token. A per-process cache means that cost is paid again by every
# worker, and again after every deploy.
#
# Two other things only work on a shared backend. `tool_cache.invalidate_user`
# needs `delete_pattern`, which LocMem does not implement — so editing a
# connection left stale tools advertised until the TTL lapsed (`imporvements.md`
# §3.3). And `llm/access.py`'s effort-support cache, primed by `preflight` and
# read synchronously on the hot path, was primed in one process and read in
# another.
#
# Opt-in by URL rather than by environment name: `USE_REDIS_CACHE` defaults on
# wherever the channel layer is already on Redis, because a deployment with a
# broker has one. Local dev with no Redis keeps LocMem and needs no config —
# the same rule the channel layer above follows, and for the same reason.
USE_REDIS_CACHE = os.environ.get(
    'USE_REDIS_CACHE', 'True' if USE_REDIS_CHANNEL_LAYER else 'False',
) == 'True'

if USE_REDIS_CACHE:
    CACHES = {
        'default': {
            # Django's own backend (5.x), so no `django-redis` dependency and
            # no second connection-pool implementation to reason about.
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            # A different logical database from the channel layer and Celery:
            # a `flushdb` while debugging a queue must not also drop every
            # cached tool list and re-cold-start every connector.
            'LOCATION': os.environ.get('CACHE_URL', REDIS_URL.rsplit('/', 1)[0] + '/1'),
            'KEY_PREFIX': 'aiaas',
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            # Named, so two processes in one dev box at least agree on the
            # name — and so the fallback is visible in `settings.CACHES`
            # rather than being an absence someone has to know about.
            'LOCATION': 'aiaas-local',
        }
    }

CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', REDIS_URL)
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', REDIS_URL)
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'

# Periodic work. Run with:  celery -A workflow_backend beat -l info
# The HITL sweep is also runnable without a broker as
# `manage.py send_hitl_reminders`, which is how local dev and cron-only
# deployments drive it — see notifications/reminders.py.
HITL_REMINDER_SWEEP_SECONDS = int(os.environ.get('HITL_REMINDER_SWEEP_SECONDS', '300'))
# User-asked reminders want minute resolution: a 9:00 reminder firing at 9:05
# reads as broken. Also runnable as `manage.py send_scheduled_notifications`.
SCHEDULED_SWEEP_SECONDS = int(os.environ.get('SCHEDULED_SWEEP_SECONDS', '60'))
TRIGGER_SWEEP_SECONDS = int(os.environ.get('TRIGGER_SWEEP_SECONDS', '60'))
RECYCLE_SWEEP_SECONDS = int(os.environ.get('RECYCLE_SWEEP_SECONDS', '3600'))
# How often expired stored tool output is deleted (`chat.purge_tool_outputs`).
TOOL_OUTPUT_PURGE_SECONDS = int(os.environ.get('TOOL_OUTPUT_PURGE_SECONDS', '3600'))
# Weekly digest of team solutions that may be out of date (`solutions/stale.py`).
# Defined here, not with the other SOLUTION_* settings, because the beat entry
# below reads it and that dict is built first.
SOLUTION_STALE_SWEEP_SECONDS = int(os.environ.get('SOLUTION_STALE_SWEEP_SECONDS', '604800'))
# How long a send made while a person is watching waits, so they can cancel it
# (docs/UNDO_PLAN.md §5). 0 = send at once. Defined here, not with the other
# OUTBOUND_* settings, because the sweep interval below is read by the beat
# schedule, and that dict is built first.
OUTBOUND_HOLD_SECONDS = int(os.environ.get('OUTBOUND_HOLD_SECONDS', '20'))
OUTBOUND_HOLD_SWEEP_SECONDS = int(os.environ.get('OUTBOUND_HOLD_SWEEP_SECONDS', '15'))
# Daily: change sets past CHANGE_HISTORY_DAYS are purged (`logs/changes.py`).
# Defined here because the beat entry below reads it.
CHANGE_SET_SWEEP_SECONDS = int(os.environ.get('CHANGE_SET_SWEEP_SECONDS', '86400'))
# Poll pending video generations in-process (O2: prod runs no Celery worker,
# so the Celery poll task's retries never happen there). Defined here,
# before the beat dict that reads it.
VIDEO_POLL_SWEEP_SECONDS = int(os.environ.get('VIDEO_POLL_SWEEP_SECONDS', '30'))
# Re-queue documents stuck pending/processing after a restart (F6).
INDEXING_STALL_SWEEP_SECONDS = int(
    os.environ.get('INDEXING_STALL_SWEEP_SECONDS', '300'))
# Office drafts whose render was lost to a restart are rendered by this sweep (F8).
DRAFT_SWEEP_SECONDS = int(os.environ.get('DRAFT_SWEEP_SECONDS', '300'))
# E-sign: public base URL the provider calls back to (T2), how long a sent
# request may circulate before it expires, and how often that sweep runs.
ESIGN_CALLBACK_BASE_URL = os.environ.get('ESIGN_CALLBACK_BASE_URL', '')
ESIGN_EXPIRY_DAYS = int(os.environ.get('ESIGN_EXPIRY_DAYS', '30'))
ESIGN_SWEEP_SECONDS = int(os.environ.get('ESIGN_SWEEP_SECONDS', '86400'))
CELERY_BEAT_SCHEDULE = {
    'sweep-hitl-reminders': {
        'task': 'notifications.sweep_hitl_reminders',
        'schedule': HITL_REMINDER_SWEEP_SECONDS,
    },
    'sweep-scheduled-notifications': {
        'task': 'notifications.sweep_scheduled',
        'schedule': SCHEDULED_SWEEP_SECONDS,
    },
    # Every minute: cron's own resolution is one minute, so a slower sweep
    # would make `next_due_at` a suggestion rather than a schedule. Also
    # runnable as `manage.py run_due_triggers` — see agents/sweep.py.
    'sweep-due-triggers': {
        'task': 'orchestrator.sweep_triggers',
        'schedule': TRIGGER_SWEEP_SECONDS,
    },
    # Hourly: a 30-day retention has no use for minute resolution, and this
    # sweep is the destructive one. Also runnable as
    # `manage.py purge_recycle_bin` — see inference/recycle.py.
    'sweep-recycle-bin': {
        'task': 'inference.sweep_recycle_bin',
        'schedule': RECYCLE_SWEEP_SECONDS,
    },
    # Runs whose process went away. Slower than the trigger sweep because a
    # run is only judged orphaned well past its own wall-clock limit, so
    # checking oftener would find the same nothing. Also runnable as
    # `manage.py recover_runs` — see agents/recovery.py, where the reason that
    # second path matters is sharpest: this is the recovery for a dead
    # process, so a broker-only design would be missing exactly when needed.
    'recover-orphaned-runs': {
        'task': 'orchestrator.recover_runs',
        'schedule': RUN_RECOVERY_SWEEP_SECONDS,
    },
    # Chat threads accumulate a checkpoint per turn with nothing ever deleting
    # them; a new turn reads only the latest, so the sweep keeps the latest
    # few per thread. Same cadence as the recovery sweep above, same reason
    # for a second path: `manage.py prune_chat_checkpoints` — see
    # chat/turn/prune.py. No-op off the Postgres saver.
    'prune-chat-checkpoints': {
        'task': 'orchestrator.prune_chat_checkpoints',
        'schedule': RUN_RECOVERY_SWEEP_SECONDS,
    },
    # Stored tool output (spills, curated results) past its expiry. Expiry used
    # to only hide a row; nothing deleted one. Also `manage.py
    # purge_tool_outputs` — see chat/tools/tool_output.py::purge_expired.
    'purge-tool-outputs': {
        'task': 'chat.purge_tool_outputs',
        'schedule': TOOL_OUTPUT_PURGE_SECONDS,
    },
    # Idle workspaces hibernate. Also runnable as `manage.py sweep_workspaces`.
    'sweep-workspaces': {
        'task': 'workspaces.sweep_workspaces',
        'schedule': 900,
    },
    # Mission chains. Also runnable as `manage.py run_missions`.
    'sweep-missions': {
        'task': 'missions.sweep_missions',
        'schedule': MISSION_SWEEP_SECONDS,
    },
    # Daily: reasoning and tool payloads of finished runs age out after
    # RUN_DETAIL_RETENTION_DAYS (storage limitation, DPDP/GDPR). Also runnable
    # as `manage.py purge_run_detail` — see logs/retention.py.
    'redact-old-run-detail': {
        'task': 'logs.redact_old_run_detail',
        'schedule': RUN_DETAIL_RETENTION_SWEEP_SECONDS,
    },
    # Weekly: nudges about team solutions that may be out of date. Also
    # runnable as `manage.py solutions_stale_sweep` — see solutions/stale.py.
    'sweep-stale-solutions': {
        'task': 'solutions.sweep_stale',
        'schedule': SOLUTION_STALE_SWEEP_SECONDS,
    },
    # Held sends whose timer was lost (a restart, another worker), and sends
    # stuck in `sending`. See messaging/holds.py::sweep.
    'deliver-held-sends': {
        'task': 'messaging.deliver_held_sends',
        'schedule': OUTBOUND_HOLD_SWEEP_SECONDS,
    },
    # Daily: what a chat message or run changed, kept for undo past
    # CHANGE_HISTORY_DAYS — see logs/changes.py::purge_old_sets.
    'purge-change-sets': {
        'task': 'logs.purge_change_sets',
        'schedule': CHANGE_SET_SWEEP_SECONDS,
    },
    # Video generations whose provider job is still running (O2). Prod has
    # no Celery worker, so this also runs in-process off the same setting.
    'sweep-video-polls': {
        'task': 'imagine.sweep_video_polls',
        'schedule': VIDEO_POLL_SWEEP_SECONDS,
    },
    # Documents left pending/processing by a restart, re-queued (F6).
    'sweep-stalled-documents': {
        'task': 'inference.sweep_stalled_documents',
        'schedule': INDEXING_STALL_SWEEP_SECONDS,
    },
    # Office drafts a restart left unrendered (F8).
    'sweep-pending-drafts': {
        'task': 'inference.sweep_pending_drafts',
        'schedule': DRAFT_SWEEP_SECONDS,
    },
    # Chat turns cut by a deploy: an unanswered user message past the
    # staleness window gets an interrupted marker (C4). Same cadence as
    # run recovery, for the same reason.
    'sweep-interrupted-chats': {
        'task': 'chat.sweep_interrupted_turns',
        'schedule': RUN_RECOVERY_SWEEP_SECONDS,
    },
    # Sent e-sign requests nobody answered expire instead of circulating
    # for ever (T2).
    'expire-stale-esign': {
        'task': 'esign.sweep_expired',
        'schedule': ESIGN_SWEEP_SECONDS,
    },
}

# ── Safety and guardrails (Backend/docs/SAFETY_AND_GUARDRAILS.md) ──
# How long a finished run keeps its reasoning and tool payloads. 180 days is
# the EU AI Act's six-month log floor; the run row itself is kept.
RUN_DETAIL_RETENTION_DAYS = int(os.environ.get('RUN_DETAIL_RETENTION_DAYS', '180'))
# Messages an account's agents may send in 24 hours, across every channel.
OUTBOUND_DAILY_CAP = int(os.environ.get('OUTBOUND_DAILY_CAP', '100'))
# When an outbound message says it was sent by an AI: `unattended` (no person
# reviewed it), `always`, or `never`. See core/safety/outbound.py.
OUTBOUND_AI_DISCLOSURE = os.environ.get('OUTBOUND_AI_DISCLOSURE', 'unattended')
# Who an eval run may really message (comma-separated: exact recipients, or
# `@domain` for an email domain). Empty, the default, refuses every real send
# from an eval; eval worlds use simulators and never reach this. An eval's
# message always carries the AI disclosure. See core/safety/outbound.py.
EVAL_SEND_ALLOWLIST = [
    entry.strip() for entry in os.environ.get('EVAL_SEND_ALLOWLIST', '').split(',')
    if entry.strip()
]
# A webhook trigger's own bounds (R2). The anonymous throttle keys on the
# caller's address, so a caller with many addresses was bounded by nothing:
# these key on the trigger. Runs it may start per hour, and runs of its agent
# started by webhook that may be in flight at once; past either, 429. A 0
# turns that bound off.
WEBHOOK_RUNS_PER_HOUR = int(os.environ.get('WEBHOOK_RUNS_PER_HOUR', '60'))
WEBHOOK_MAX_LIVE_RUNS = int(os.environ.get('WEBHOOK_MAX_LIVE_RUNS', '3'))
# Runs one conversation may have in flight at once (C12): detached workers it
# started (`run_agent`, `start_tasks`), at any depth. Each spends against its
# own agent's cap, so without this one chat turn could start any number.
CHAT_MAX_LIVE_RUNS = int(os.environ.get('CHAT_MAX_LIVE_RUNS', '4'))

# How long a trashed folder or document stays restorable before the sweep
# purges it for good. Policy, not a shape cap, so it lives here and is
# env-tunable — and the API reports it as `purges_after_days` rather than
# letting any client hardcode 30.
RECYCLE_BIN_RETENTION_DAYS = int(os.environ.get('RECYCLE_BIN_RETENTION_DAYS', '30'))
# How long a change set (what a chat message or run changed, for undo) is kept.
# Defaults to the bin's window: past that a trashed file cannot come back anyway.
CHANGE_HISTORY_DAYS = int(os.environ.get('CHANGE_HISTORY_DAYS', str(RECYCLE_BIN_RETENTION_DAYS)))

# Default wall-clock time for the daily HITL digest, applied to new users.
HITL_DIGEST_DEFAULT_TIME = os.environ.get('HITL_DIGEST_DEFAULT_TIME', '09:00')

# A pending HITL request older than this is treated as abandoned and cancelled
# by the same sweep, so it stops nudging and stops holding its run open. Not
# `HITLRequest.timeout_seconds` — see notifications/reminders.py::ABANDON_AFTER.
HITL_ABANDON_AFTER_DAYS = int(os.environ.get('HITL_ABANDON_AFTER_DAYS', '7'))

RUN_WORKFLOWS_ASYNC = os.environ.get('RUN_WORKFLOWS_ASYNC', 'False') == 'True'

# The in-process trigger scheduler (`agents/scheduler.py`) runs the sweep on a
# loop inside the backend process, so schedules fire with no crontab and no
# broker. Off in tests (a background loop must never start there); kill it in
# production only to prove the UI reports a stopped scheduler.
SCHEDULER_ENABLED = os.environ.get('SCHEDULER_ENABLED', 'True') == 'True'

CREDENTIAL_ENCRYPTION_KEY = os.environ.get('CREDENTIAL_ENCRYPTION_KEY')
if not CREDENTIAL_ENCRYPTION_KEY:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("CREDENTIAL_ENCRYPTION_KEY must be set in environment variables.")

# Whether an MCP connection may start a local process (`type='stdio'`). A stdio
# server is a Node or Python process per connection — 70-150 MB each — and on
# the production box that is what killed daphne (2026-09-16). Deployment turns
# it off; hosted (`http`) servers and native connectors are unaffected. Read
# at save time by the serializer and at connect time by `client._connect_stdio`,
# so a row created before the switch cannot start a process either.
MCP_ALLOW_STDIO = os.environ.get('MCP_ALLOW_STDIO', 'True').lower() in ('true', '1', 'yes')

# Whether users may add their own MCP servers (the retired "Add custom server"
# form). Off everywhere since 2026-11-23: connectors come from the curated
# catalogue only (Backend/docs/CONNECTOR_CATALOGUE_PLAN.md, Phase 0). Off means
# no create, user-owned rows are neither listed nor offered to any agent, and
# their owner can still delete them. Rows are kept, so turning this back on
# restores every one. Read at call time by `client.custom_servers_enabled`.
MCP_CUSTOM_SERVERS_ENABLED = os.environ.get(
    'MCP_CUSTOM_SERVERS_ENABLED', 'False').lower() in ('true', '1', 'yes')

GOOGLE_OAUTH_CLIENT_ID = os.environ.get('GOOGLE_OAUTH_CLIENT_ID', '')
GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get('GOOGLE_OAUTH_CLIENT_SECRET', '')
GOOGLE_OAUTH_REDIRECT_URI = os.environ.get('GOOGLE_OAUTH_REDIRECT_URI', '')
GOOGLE_OAUTH_LOGIN_SCOPES = [
    'https://www.googleapis.com/auth/userinfo.email',
    'https://www.googleapis.com/auth/userinfo.profile',
    'openid',
]

REST_AUTH = {
    'USE_JWT': True,
    'TOKEN_MODEL': None,
    'JWT_AUTH_COOKIE': 'access_token',
    'JWT_AUTH_REFRESH_COOKIE': 'refresh_token',
    'JWT_AUTH_HTTPONLY': True,
    'USER_DETAILS_SERIALIZER': 'core.serializers.UserSerializer',
}

ACCOUNT_LOGIN_METHODS = {'email'}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'password1*', 'password2*']
ACCOUNT_EMAIL_VERIFICATION = 'none'

EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True') == 'True'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or 'no-reply@aiaas.local')

NOTIFICATIONS_EMAIL_ENABLED = os.environ.get('NOTIFICATIONS_EMAIL_ENABLED', 'False') == 'True'
NOTIFICATIONS_EMAIL_TYPES = _split_env_list(os.environ.get('NOTIFICATIONS_EMAIL_TYPES', ''))
NOTIFICATIONS_EMAIL_SUBJECT_PREFIX = os.environ.get('NOTIFICATIONS_EMAIL_SUBJECT_PREFIX', '[AIAAS]')

# Web Push (closed-browser OS notifications). Public key is served to signed-in
# users at GET /api/notifications/push/vapid-key/; the private key never leaves
# the server. Blank = Web Push disabled, everything else keeps working.
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:no-reply@aiaas.local')

# Native phone push for the React Native app, through the Expo Push Service
# (`notifications/expo_push.py`). Expo delivers to FCM and APNs, so the backend
# holds no Google or Apple credentials. EXPO_ACCESS_TOKEN is optional (Expo's
# enhanced-security setting). Tests switch this off in `settings/test.py`.
EXPO_PUSH_ENABLED = os.environ.get('EXPO_PUSH_ENABLED', 'True').strip().lower() in ('true', '1', 'yes')
EXPO_ACCESS_TOKEN = os.environ.get('EXPO_ACCESS_TOKEN', '')

SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': GOOGLE_OAUTH_CLIENT_ID,
            'secret': GOOGLE_OAUTH_CLIENT_SECRET,
            'key': '',
        },
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online'},
    }
}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'sensitive_data': {
            '()': 'core.safety.security.SensitiveDataFilter',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'filters': ['sensitive_data'],
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        # Django's DEFAULT_LOGGING gives 'django' its own console handler and
        # leaves propagate=True, so every record it handles was ALSO re-handled
        # by root's console handler above — every request logged twice.
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        # daphne's runserver access log ("HTTP GET /path 200 [0.01, ip]").
        # RequestLoggingMiddleware already logs the same request with the user
        # id attached, so this one is pure duplication in dev.
        'django.channels.server': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        # httpx logs every request at INFO as `HTTP Request: GET <url>`, and
        # some API cards put the credential in the URL's query string (Trello,
        # Pipedrive, OpenWeather). Off at INFO: the URL never reaches a log
        # line at all, and SensitiveDataFilter covers the warnings that do.
        'httpx': {'level': 'WARNING'},
        'httpcore': {'level': 'WARNING'},
    },
}

CANVAS_AGENT_MODEL = os.environ.get('CANVAS_AGENT_MODEL', 'nvidia/nemotron-3-super-120b-a12b')

# NOTE: OpenRouter API keys are loaded per-user from the encrypted `credentials`
# vault (slug 'openrouter'). Do not reintroduce an OPEN_ROUTER_KEY setting.
# NOTE: the default is `openrouter/openai/gpt-6-luna` — the GPT-5.6 Luna
# tier it replaces was retired 2026-09-28 (GPT-6 Luna is the same tier at half
# the price), so the old default named a model the seed no longer carries.
# The `openrouter/` prefix is the provider routing hint this setting takes;
# `populate_models.py` seeds the bare `openai/gpt-6-luna` under OpenRouter.
IMAGINE_AGENT_MODEL = os.environ.get('IMAGINE_AGENT_MODEL', 'openrouter/openai/gpt-6-luna')
IMAGINE_HITL_COST_THRESHOLD = float(os.environ.get('IMAGINE_HITL_COST_THRESHOLD', '0.10'))


def _daily_cap(name, default):
    """A per-account daily limit read from the environment.

    Unset → `default`. Blank or negative → None, which means unlimited. Zero
    is a real limit: nothing of that kind may be made (`imagine/spend.py`).
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    if raw.strip() == '':
        return None
    value = int(raw)
    return None if value < 0 else value


# Imagine and the chat image tool: most generations per account per day, by
# kind, and the most rupees of Imagine spend per account per day. Checked
# before the provider is called (`imagine/spend.py::check_caps`). Blank or -1
# = unlimited; 0 = none allowed.
IMAGINE_DAILY_IMAGES = _daily_cap('IMAGINE_DAILY_IMAGES', 50)
IMAGINE_DAILY_VIDEOS = _daily_cap('IMAGINE_DAILY_VIDEOS', 5)
IMAGINE_DAILY_AUDIO = _daily_cap('IMAGINE_DAILY_AUDIO', 30)
IMAGINE_DAILY_RUPEES = _daily_cap('IMAGINE_DAILY_RUPEES', 500)
# A video still rendering after the fast poll budget is collected until this
# many minutes after it was submitted, then declared failed (`video_poll.py`).
VIDEO_MAX_RENDER_MINUTES = int(os.environ.get('VIDEO_MAX_RENDER_MINUTES', '120'))


# ==================== Evaluation ====================
# Default provider/model for the `llm_judge` grader when a case does not name
# one. Pinned to Meta Muse Spark 1.3 Contributor
# (`meta/muse-spark-1.3-contributor`) at the user's direction 2026-09-17 — see
# "Model IDs" in CLAUDE.md, the one place model ids are decided. The benchmark's
# agents deliberately run on a *different* model (`eval/benchmarks/agents.py`),
# because a judge grading its own model's answers cannot tell a rubric failure
# from an agent failure. It is a reasoning model: see `JUDGE_MAX_TOKENS`.
EVAL_JUDGE_PROVIDER = os.environ.get('EVAL_JUDGE_PROVIDER', 'openrouter')
EVAL_JUDGE_MODEL = os.environ.get('EVAL_JUDGE_MODEL', 'meta/muse-ember-1.1')
# Cost ceiling, in rupees, a new eval suite starts with (agent + judge spend in
# one sweep). A suite's own value can be set to null to mean unlimited, which
# is an explicit choice, never the default (`eval/models.py`).
EVAL_SWEEP_DEFAULT_MAX_RUPEES = int(os.environ.get('EVAL_SWEEP_DEFAULT_MAX_RUPEES', '200'))


# ==================== Auto-mode reviewer ====================
# The judge `chat/turn/reviewer.py` asks before letting an irreversible call
# through under chat `auto`. It must answer inside AUTO_REVIEWER_TIMEOUT_S or the
# call asks, so it has to be a fast *non-reasoning* model — not the user's chat
# model. Measured 2026-09-24 on OpenRouter with the real judge prompt:
# `meta-llama/llama-4-scout` 1.3-1.5 s with stable verdicts; the shipped chat
# default `openrouter/free` 6 s / 22 s / 1.7 s with disagreeing verdicts (it has
# no `none` effort rung, so it reasons); `inception/mercury-2.5` returned empty.
# OpenRouter because it is the provider the platform key is required for.
# A blank model falls back to the chat's own provider + model.
AUTO_REVIEWER_PROVIDER = os.environ.get('AUTO_REVIEWER_PROVIDER', 'openrouter')
AUTO_REVIEWER_MODEL = os.environ.get('AUTO_REVIEWER_MODEL', 'meta-llama/llama-4-scout')
AUTO_REVIEWER_TIMEOUT_S = float(os.environ.get('AUTO_REVIEWER_TIMEOUT_S', '3'))


# ==================== ChatGPT plan (Continue with ChatGPT) ====================
# The `chatgpt` provider: a user signs in with ChatGPT and their turns draw on
# the usage already included in their plan (`credentials/chatgpt.py`,
# `llm/handlers/responses_api.py`). OpenAI offers this to open-source apps that
# run on the user's own machine — the redirect is an HTTP loopback address —
# and asks hosted apps to apply first, so it is on in `settings/local.py` and
# OFF in `settings/deployment.py`. Off means the provider is not offered at all.
CHATGPT_PLAN_ENABLED = os.environ.get('CHATGPT_PLAN_ENABLED', 'False').lower() in ('true', '1', 'yes')
#: Our name on OpenAI's consent screen (`agent_name_hint`). Keep it stable.
CHATGPT_AGENT_NAME = os.environ.get('CHATGPT_AGENT_NAME', 'AIAAS')
#: The loopback address OpenAI redirects back to. Blank = this server's own
#: port on 127.0.0.1. Set it when only a specific port is accepted.
CHATGPT_REDIRECT_URI = os.environ.get('CHATGPT_REDIRECT_URI', '')
#: This install's stable host id (`ext_agent_host_id`). Blank = derived once
#: from SECRET_KEY, so it survives restarts without a table of its own.
CHATGPT_HOST_ID = os.environ.get('CHATGPT_HOST_ID', '')

# ==================== OpenCode free models ====================
# The `opencode` provider: this install's own `opencode serve` sidecar and the
# free-tier models it serves (`llm/opencode_free.py`, the wire in
# `llm/handlers/opencode_server.py`). Free models require the OpenCode client,
# so the sidecar *is* the client; there is no direct-API path and no key.
# On in `settings/local.py` (you run the app), off in `settings/deployment.py`:
# a hosted install sharing one free bucket across its users is the owner's
# call to make in the server .env, not a default we ship.
OPENCODE_FREE_ENABLED = os.environ.get('OPENCODE_FREE_ENABLED', 'False').lower() in ('true', '1', 'yes')
#: Where the sidecar answers. The compose service name in production; a local
#: `opencode serve --port 4096` for development.
OPENCODE_SERVER_URL = os.environ.get('OPENCODE_SERVER_URL', 'http://opencode:4096')
#: Basic-auth password for our own server (`opencode serve` prints a generated
#: one to its log when this is blank — which the backend cannot know, so an
#: unconfigured sidecar answers 401 and turns fail as unreachable).
OPENCODE_SERVER_PASSWORD = os.environ.get('OPENCODE_SERVER_PASSWORD', '')
#: The directory *inside the sidecar* sessions are created in (its workspace
#: volume). Not a backend path.
OPENCODE_FREE_WORKSPACE = os.environ.get('OPENCODE_FREE_WORKSPACE', '/workspace')
#: Free-model requests one account may start per day; parsed defensively in
#: `llm/opencode_free.daily_cap`. 0 = unlimited (not recommended hosted).
OPENCODE_FREE_DAILY_PER_USER = os.environ.get('OPENCODE_FREE_DAILY_PER_USER', '50')
#: Seconds a turn may run, and the longest silence between server events
#: before the turn is given up on. Parsed in `llm/opencode_free.turn_timeout`.
OPENCODE_FREE_TIMEOUT_S = os.environ.get('OPENCODE_FREE_TIMEOUT_S', '600')

#: Where public benchmark datasets are downloaded (never committed). Blank =
#: `Backend/.eval_data/`, which Backend/.gitignore ignores; a relative path is
#: under Backend/. The raw files are ~500 MB, so point it at a roomy disk.
EVAL_DATA_DIR = os.environ.get('EVAL_DATA_DIR', '')


# ==================== Context curation ====================
# The model that folds an agent run's earlier steps into a running note when the
# transcript outgrows the window (`chat/turn/curation.py`, the agent's
# `recursiveContext` toggle). Deliberately a small, cheap model and deliberately
# not the agent's own: a forty-turn run on an expensive model would otherwise
# pay full rate to compress itself, and the fold is an extractive job — keep
# these figures, drop this prose — that a large model is not better at.
#
# Left blank, the run's own provider/model is used. That is the fallback rather
# than the default because a fold that cannot run at all is worse than one that
# costs a little: without it the transcript stays whole and `clamp_input` drops
# the oldest segments with no summary behind them.
# NVIDIA on purpose: it is the provider the platform ships a key for
# (`credentials.resolution.PLATFORM_KEY_ENV`), so the fold works on a fresh
# install and for a user who has connected nothing of their own. Every other
# provider would make the fold depend on a credential the user may not have —
# and a context mechanism that silently stops working when a key is missing is
# worse than one that costs a little, because the run just starts losing its
# oldest steps again with no summary behind them.
CONTEXT_SUMMARY_PROVIDER = os.environ.get('CONTEXT_SUMMARY_PROVIDER', 'nvidia')
CONTEXT_SUMMARY_MODEL = os.environ.get(
    'CONTEXT_SUMMARY_MODEL', 'nvidia/nemotron-3.5-lightning-30b-a3b'
)

# Automatic solution capture (`solutions/capture.py`): the cheap model that
# decides whether a solved chat is worth keeping and extracts the record.
# Blank falls through to the context-summary pair, which runs on the platform
# key. `SOLUTION_CAPTURE_ENABLED=False` stops automatic capture; explicit
# saves (`save_solution`, the page) keep working.
SOLUTION_CAPTURE_PROVIDER = os.environ.get('SOLUTION_CAPTURE_PROVIDER', '')
SOLUTION_CAPTURE_MODEL = os.environ.get('SOLUTION_CAPTURE_MODEL', '')
SOLUTION_CAPTURE_ENABLED = os.environ.get('SOLUTION_CAPTURE_ENABLED', 'True').lower() in ('1', 'true', 'yes')
# Captures one user may start per UTC day (each is a paid model call). 0 = no cap.
SOLUTION_CAPTURE_DAILY_CAP = int(os.environ.get('SOLUTION_CAPTURE_DAILY_CAP', '30'))
# Conversation notes (`chat/turn/session_notes.py`): after every chat turn a
# cheap model updates the conversation's own notes file — summary, decisions,
# a task index, how to fetch more — which the next turn reads before anything
# else. Blank provider/model fall through to the context-summary pair (platform
# key). `SESSION_NOTES_ENABLED=False` stops writing new notes; existing files
# are still read. The cap counts model calls per user per UTC day; past it the
# index is still kept, deterministically, without prose. 0 = no cap.
SESSION_NOTES_ENABLED = os.environ.get('SESSION_NOTES_ENABLED', 'True').lower() in ('1', 'true', 'yes')
SESSION_NOTES_PROVIDER = os.environ.get('SESSION_NOTES_PROVIDER', '')
SESSION_NOTES_MODEL = os.environ.get('SESSION_NOTES_MODEL', '')
SESSION_NOTES_DAILY_CAP = int(os.environ.get('SESSION_NOTES_DAILY_CAP', '300'))
# Document imports one user may start per UTC day (`solutions/importer.py`; each
# is several paid model calls). 0 = no cap. SOLUTION_STALE_SWEEP_SECONDS is above.
SOLUTION_IMPORT_DAILY_CAP = int(os.environ.get('SOLUTION_IMPORT_DAILY_CAP', '5'))

# Which model writes an agent's configuration from the builder's chat pane
# (`agents/views/builder.py`). Blank falls through to the context-summary pair
# above, for the same reason it exists: that one runs on the platform's own key,
# so the builder still configures agents for a user who has connected nothing.
# The agent's *own* model is tried first regardless — this is the fallback.
AGENT_BUILDER_PROVIDER = os.environ.get('AGENT_BUILDER_PROVIDER', '')
AGENT_BUILDER_MODEL = os.environ.get('AGENT_BUILDER_MODEL', '')
