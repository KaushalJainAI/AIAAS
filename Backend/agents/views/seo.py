"""`/api/seo/a/<slug>/`: the link preview for a publicly shared agent.

Read by link-preview bots only (nginx sends them here; see
`better-n8n-frontend/nginx.conf`). It answers the same question as the public
JSON detail route, with the same rule (`gallery.public_shared_agent`), and the
same 404 for every refusal.
"""
from django.views.decorators.http import require_safe

from core.http.preview import excerpt, not_found_document, preview_document

from .gallery import public_shared_agent


@require_safe
def public_agent_preview(request, slug: str):
    share = public_shared_agent(slug)
    if share is None:
        return not_found_document()
    description = excerpt(share.tagline or share.description or '')
    return preview_document(
        name=share.name,
        description=description or f'{share.name}, an AI agent shared on AIAAS.',
        path=f'/a/{share.slug}',
    )
