"""Installing one template as a user's own agent.

The one install path below the views: the template routes call it, and so does
any app that needs a curated agent for a user (the code feature). Views may not
be imported by other apps, which is why this is here and not in
`views/gallery.py`.
"""
from __future__ import annotations

from types import SimpleNamespace

from django.db import transaction

from agents import gallery
from agents.config import AgentSerializer
from agents.models import SubAgent
from logs import revisions


def save_install(user, data: dict, *, tags: list, icon: str,
                 template_slug: str | None) -> SubAgent:
    """Write an already-validated template config as a new agent of `user`.

    A name the user already has gets a counter: installing a template twice is
    ordinary, and `unique_together (user, name)` would otherwise be a 500.
    """
    base_name = data['name']
    name = base_name
    counter = 1
    while SubAgent.objects.filter(user=user, name=name).exists():
        name = f'{base_name} ({counter})'
        counter += 1
    data = dict(data, name=name)

    with transaction.atomic():
        agent = AgentSerializer.apply(SubAgent(user=user), data)
        # The tags say where it came from, so an installed agent is
        # distinguishable from one built by hand a month later.
        agent.tags = tags
        agent.icon = icon
        # Curated installs record their slug so a pack install can skip what is
        # already there. Shared installs pass None: their slug lives in another
        # user's namespace.
        agent.template_slug = template_slug
        agent.save()
        AgentSerializer.sync_schedule(agent, data)
        # `source='create'`, because that is what an install is. A fourth choice
        # on `SubAgentRevision.SOURCE_CHOICES` would need a migration to record
        # a distinction nothing reads.
        revisions.record(agent, user=user, source='create')
    return agent


def wire_coding_lead(user) -> None:
    """Point the installed coding lead at its installed roster.

    `coding-lead` gets `delegatesTo` set to the other code agents at install
    time, through the existing delegation scope — so a lead cannot delegate
    outside the roster. Templates travel without ids, so this cannot live in
    `agents/gallery/`: it resolves slugs to the caller's own rows after install
    (including rows from an earlier install — reinstalling only adds what is
    missing, and the scope is recomputed over all of it).
    """
    roster = [s for s in (gallery.PACKS.get('code') or [])
              if s not in ('coding-lead', 'repo-assistant')]
    lead = SubAgent.objects.filter(user=user, template_slug='coding-lead').first()
    if lead is None:
        return
    ids = list(SubAgent.objects.filter(
        user=user, template_slug__in=roster).values_list('id', flat=True))
    ids = sorted(i for i in ids if i != lead.id)
    ctx = dict(lead.agent_context or {})
    if ctx.get('delegatesTo') != ids:
        ctx['delegatesTo'] = ids
        lead.agent_context = ctx
        lead.save(update_fields=['agent_context', 'updated_at'])


def ensure_template_agent(user, slug: str) -> SubAgent:
    """The user's installed agent for curated template `slug`, installing it if absent.

    Only for templates with no required setup. Raises LookupError for an unknown
    slug and `rest_framework.serializers.ValidationError` if the config cannot
    be saved for this user.
    """
    existing = SubAgent.objects.filter(
        user=user, template_slug=slug).order_by('id').first()
    if existing is not None:
        return existing
    entry = gallery.get(slug)
    if entry is None or [r for r in entry.get('requirements') or []
                         if not r.get('optional')]:
        raise LookupError(f'No template "{slug}" can be installed without setup.')
    serializer = AgentSerializer(
        data=dict(entry['config']),
        context={'request': SimpleNamespace(user=user, data={})})
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        agent = save_install(
            user, serializer.validated_data,
            tags=list(entry.get('tags') or []) + [f'template:{slug}'],
            icon=entry.get('icon', ''), template_slug=slug)
        if slug in (gallery.PACKS.get('code') or []):
            wire_coding_lead(user)
    return agent
