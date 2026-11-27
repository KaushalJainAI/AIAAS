"""Link-preview HTML for public pages that chat apps and social sites unfurl.

Bots that build a link card (Slack, Facebook, X, LinkedIn, WhatsApp, Discord and
the rest) do not run JavaScript. A shared link to `/a/<slug>` or `/p/<slug>`
would give them the app shell, which has no title and no image. nginx sends
those bots to `/api/seo/...` instead, and these helpers build the small HTML
document they read. Googlebot never gets this: it renders the real page.

The document is built here and only here, so the escaping and the tag set are
decided once. Every value is HTML-escaped, including the page's own name, which
the author chose and which may contain markup.

`not_found_document` is the one answer for every refusal (unknown, private,
withdrawn), with the same body, so the route cannot be used to tell which slugs
exist privately. The callers decide what counts as public; this module never
looks at a model.
"""
from __future__ import annotations

import html
import re

from django.conf import settings
from django.http import HttpResponse

#: How long a bot or a cache may keep a preview. A title rarely changes.
PREVIEW_MAX_AGE = 300

#: The longest description a card shows without clipping in most places.
DESCRIPTION_MAX = 155

#: A document with no scripts, styles or images of its own. Nothing it links
#: to is fetched by the preview bot anyway, so nothing is loosened.
_CSP = "default-src 'none'"

_NOT_FOUND_BODY = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Not found — AIAAS</title>
</head>
<body>
<main>
<h1>Not found</h1>
<p>This page is not shared publicly, or the link is wrong.</p>
</main>
</body>
</html>
"""


def site_url(path: str = '/') -> str:
    """`path` on the public site, from `settings.PUBLIC_SITE_URL`."""
    return f"{settings.PUBLIC_SITE_URL}{path if path.startswith('/') else '/' + path}"


def excerpt(text: str, limit: int = DESCRIPTION_MAX) -> str:
    """One line of `text`, clipped to `limit` characters with an ellipsis."""
    collapsed = re.sub(r'\s+', ' ', text or '').strip()
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3].rstrip() + '...'


def _headers(response: HttpResponse) -> HttpResponse:
    response['Cache-Control'] = f'public, max-age={PREVIEW_MAX_AGE}'
    response['Content-Security-Policy'] = _CSP
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def preview_document(*, name: str, description: str, path: str) -> HttpResponse:
    """The 200 document for one public page: title, description, Open Graph, Twitter."""
    url = site_url(path)
    title = f'{name} — AIAAS'
    image = site_url('/og-image.png')
    t = html.escape(title, quote=True)
    d = html.escape(description, quote=True)
    u = html.escape(url, quote=True)
    i = html.escape(image, quote=True)
    body = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{u}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="AIAAS">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{u}">
<meta property="og:image" content="{i}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{i}">
</head>
<body>
<main>
<h1>{html.escape(name, quote=True)}</h1>
<p>{d}</p>
<p><a href="{u}">Open this on AIAAS</a></p>
</main>
</body>
</html>
"""
    return _headers(HttpResponse(body, content_type='text/html; charset=utf-8'))


def not_found_document() -> HttpResponse:
    """The one 404 for every refusal on the preview routes."""
    return _headers(HttpResponse(_NOT_FOUND_BODY, status=404,
                                 content_type='text/html; charset=utf-8'))
