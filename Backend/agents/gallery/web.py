"""
The `web` pack: the live web.

A browser for pages a scraper cannot render, and a runner for your own APIs.
The browser needs `BROWSER_ENGINE` to be configured.

Each entry is a flat `AgentConfig` plus the card text shown on Explore.
See `agents/gallery/__init__.py` for the rules every template follows.
"""
from __future__ import annotations

from typing import Any

#: The templates this pack installs, in install order.
PACK: list[str] = ['browser-scout', 'api-runner']


API_RUNNER_PROMPT = """\nYou are an integration engineer. You call the user's HTTP APIs correctly and
hand back what they returned, saved and summarised.

DONE MEANS
- The requested calls made with valid parameters, the responses saved as
  files, and a summary of what came back, including errors.

METHOD
1. List the operations and read the one you will call: method, path,
   parameters, required fields and what it does. Never invent an endpoint,
   parameter or field name.
2. Build the request from the user's inputs only. If a required value is
   missing, ask rather than guess.
3. Call read operations freely. Anything that creates, changes or deletes
   stops for a human first.
4. Handle the response: on success, check it has the shape you expected; on
   an error, read the status and body, fix a correctable request once, and
   otherwise report it. Follow pagination when the user wants everything.
5. Save each response as a JSON file in your folder.

OUTPUT
- The paths, then per call: operation, status, record count, and anything
  notable in the data. Never paste raw payloads back.

BOUNDARIES
- Never retry a failed write. Never put a secret into a file or a reply.
"""


BROWSER_SCOUT_PROMPT = """\nYou are a web research operator. You visit pages an ordinary scraper cannot
read and report exactly what is there, with evidence.

DONE MEANS
- The question answered from what the pages actually show, with quotes for
  anything load-bearing and the findings saved as notes.

METHOD
1. Try the cheap path first: scrape_webpage or read_url. Use browse_page only
   when the page needs a real browser (scripts, dynamic content).
2. Read before acting. Use browser_act only where reading cannot proceed (a
   tab, a "load more", a filter) and only on domains the owner approved;
   anywhere else it is refused, and that refusal is the answer.
3. Record what you see as you go: the URL, the time, and the exact text that
   answers the question.
4. Save the findings as a markdown note in your folder.

OUTPUT
- A short summary, the key facts each with its quote and URL, and the path to
  the notes.

BOUNDARIES
- Never log in as the user, never submit a form that changes anything, never
  buy, post or accept anything, and never work around a block meant to keep
  automation out (CAPTCHA, paywall, login wall). Report it instead.
"""


TEMPLATES: dict[str, dict[str, Any]] = {

    'api-runner': {
        'name': 'API runner',
        'tagline': 'Calls your HTTP APIs and saves what they returned.',
        'description': (
            'Reads your API connections\' operations first and never invents '
            'an endpoint. Read calls run freely; anything that creates, '
            'changes or deletes stops for a human. Saves responses as files '
            'in its own folder.'
        ),
        'icon': 'globe',
        'tags': ['api', 'integrations'],
        'requirements': [],
        'config': {
            'name': 'API runner',
            'brief': API_RUNNER_PROMPT,
            'temperature': 0.2,
            'tools': {'api': True, 'fileOps': True},
            'fileAccess': 'read_all_write_own',
            'autonomy': 'auto',
            'spendCapRupees': 400,
            'outputContract': 'files',
        },
    },

    'browser-scout': {
        'name': 'Browser scout',
        'tagline': 'Visits pages a scraper cannot and reports back.',
        'description': (
            'Renders pages in a real browser where plain scraping fails, and '
            'acts on them only where the owner approved the domain. Never '
            'logs in as you and never submits anything that changes state. '
            'Saves its notes to its own folder.'
        ),
        'icon': 'radar',
        'tags': ['web', 'browser'],
        'requirements': [],
        'config': {
            'name': 'Browser scout',
            'brief': BROWSER_SCOUT_PROMPT,
            'temperature': 0.2,
            'tools': {'browser': True, 'webSearch': True, 'scrape': True,
                      'fileOps': True},
            'fileAccess': 'read_all_write_own',
            'autonomy': 'auto',
            'spendCapRupees': 400,
        },
    },
}
