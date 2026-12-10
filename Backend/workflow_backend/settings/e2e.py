"""
Settings for the filmed flow tests: a real server the browser can reach, with
the model scripted at the wire. Never for anything else.

Usage (one command migrates, seeds, installs the script and serves):

    DJANGO_SETTINGS_MODULE=workflow_backend.settings.e2e \\
        python manage.py e2e_serve --fresh --port 8765

It is the test settings (`test.py`: throwaway keys, no throttles, no network
side jobs) with three changes a long-running server needs:

* **A file database**, so the seed command and the server see the same rows,
  under `E2E_DATA_DIR` (default `Backend/.e2e/`, ignored by git). The seed and
  the server both refuse any database that is not a local file
  (`e2e/safety.py`).
* **The `e2e` app** (the seed and serve commands, the scripted model). It is
  installed here and nowhere else, so its commands do not exist under
  `local.py` or `deployment.py`.
* **`E2E_SCRIPTED_MODEL = True`**, the switch the scripted model checks before
  it installs. It is a plain Python constant, never read from the environment,
  so no environment variable can turn it on in a deployment:
  `workflow_backend/tests/test_e2e_settings.py` proves it.

Docs: `Backend/docs/TESTING.md` ("Flow tests"), `Backend/docs/FLOW_TESTS_PLAN.md`.
"""
import os
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent.parent
E2E_DATA_DIR = Path(os.environ.get('E2E_DATA_DIR') or (_BACKEND / '.e2e')).resolve()
E2E_DATA_DIR.mkdir(parents=True, exist_ok=True)

# No real key may reach this process, whatever the shell holds: `test.py` only
# sets these with setdefault, so a developer's exported key would survive into
# it. Hard-set here. The scripted model answers every model call itself, and
# the network guard (`e2e/network.py`) refuses any other host.
for _name in ('OPENROUTER_API_KEY', 'NVIDIA_API_KEY', 'OPENAI_API_KEY'):
    os.environ[_name] = 'e2e-fake-key-never-sent'
# One run at a time per account, so the "Waiting for a slot" flow can fill the
# slot with one slow run. Read by `workflow_backend/thresholds.py` at import.
os.environ['RUNS_PER_USER_LIMIT'] = os.environ.get('E2E_RUNS_PER_USER', '1')

from .test import *  # noqa: F401, F403, E402

E2E_SCRIPTED_MODEL = True

INSTALLED_APPS = [*INSTALLED_APPS, 'e2e']  # noqa: F405

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': str(E2E_DATA_DIR / 'db.sqlite3'),
        # The seed and the server can overlap for a moment in CI.
        'OPTIONS': {'timeout': 30},
    }
}

# Runs pause for approval in the seed and resume in the server: two
# processes, so the checkpoints must be on disk, not in memory.
AGENT_CHECKPOINTER = 'sqlite'
AGENT_CHECKPOINT_PATH = str(E2E_DATA_DIR / 'checkpoints.sqlite3')

MEDIA_ROOT = E2E_DATA_DIR / 'media' / 'documents'
FAISS_INDEX_DIR = E2E_DATA_DIR / 'media' / 'indices'
FAISS_INDEX_DIR.mkdir(parents=True, exist_ok=True)

# The browser is on another port (vite preview proxies /api and /ws, but a
# direct API call from a spec is cross-origin).
CORS_ALLOW_ALL_ORIGINS = True
ALLOWED_HOSTS = ['localhost', '127.0.0.1']

# Scanned PDFs are read by a vision model; here the scripted model answers,
# so the flow sees the words without a real call (H-193).
SCAN_OCR_PROVIDER = 'openrouter'
SCAN_OCR_MODEL = 'meta-llama/llama-4-scout'

# Long enough to press Stop while a send is held, short enough not to stall.
OUTBOUND_HOLD_SECONDS = int(os.environ.get('E2E_HOLD_SECONDS', '20'))
