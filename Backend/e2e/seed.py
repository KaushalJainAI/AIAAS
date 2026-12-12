"""
The world the flow tests start from.

`seed()` is idempotent: it deletes the flow accounts (every row they own goes
with them, by cascade) and builds them again, so a re-run starts from the same
state. It touches no other account.

What it makes, dated relative to today:

* **One account per org role** in the org "Flow Test Co": `flow@e2e.test`
  (owner, the account every flow signs in as), `curator@e2e.test` and
  `member@e2e.test`. Password `PASSWORD` for all three; it is public on purpose,
  because the database is a local throwaway.
* **A priced chat model** (`MODEL`) on the owner's profile, so a turn has a
  cost to show (flow 4).
* **Agents**, saved through `AgentSerializer` like every other agent: the
  Researcher (answers at once), the Messenger (sends a Slack note, which the
  send window holds), the Slow researcher (holds the only run slot for a few
  seconds), and the Weekly reporter (asks before it writes a file). The marker
  `[e2e:<role>]` in each brief tells the scripted model which agent is talking
  (`e2e/script.py`).
* **One finished run** (the Researcher) and **one run waiting for approval**
  (the Weekly reporter), both run through `run_agent` on the scripted model.
* **Two files**: `Project brief.md` and a deck, `Launch plan.pptx`.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from asgiref.sync import async_to_sync
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from . import safety

logger = logging.getLogger(__name__)

PASSWORD = "Flow-e2e-2026!"
OWNER = "flow@e2e.test"
ACCOUNTS = (
    (OWNER, "flow", "Flow", "Tester", "owner"),
    ("curator@e2e.test", "flow_curator", "Cara", "Curator", "curator"),
    ("member@e2e.test", "flow_member", "Max", "Member", "member"),
)
ORG_NAME = "Flow Test Co"

PROVIDER = "openrouter"
#: From CLAUDE.md's model table (the benchmark agents' model). Priced below so
#: the cost flow shows a number; the real catalogue price may differ.
MODEL = "deepseek/deepseek-v4.1-flash"

AGENTS = (
    {
        "name": "Researcher",
        "brief": "[e2e:researcher] You research a topic and report three facts.",
        "description": "Researches a topic and reports three facts.",
        "tools": {"webSearch": False},
        "autonomy": "full",
    },
    {
        "name": "Messenger",
        "brief": "[e2e:messenger] You send short team updates on Slack.",
        "description": "Sends short team updates on Slack.",
        "tools": {"talk": True},
        "autonomy": "full",
    },
    {
        "name": "Slow researcher",
        "brief": "[e2e:slow] You research slowly and carefully.",
        "description": "Takes its time; used to fill the run slot.",
        "tools": {},
        "autonomy": "full",
    },
    {
        "name": "Weekly reporter",
        "brief": "[e2e:approver] You write the weekly summary into a file.",
        "description": "Writes the weekly summary; asks before saving.",
        "tools": {"fileOps": True},
        "fileAccess": "scoped",
        "autonomy": "ask",
    },
)

BRIEF_TEXT = (
    "# Project brief\n\n"
    "Launch the new onboarding flow by the end of the quarter.\n\n"
    "- Owner: Flow Tester\n- Budget: 12,000\n- Risk: the email vendor change\n"
)

DECK = {
    "title": "Launch plan",
    "theme": "midnight",
    "slides": [
        {"layout": "title", "title": "Launch plan", "subtitle": "Onboarding, Q1"},
        {"layout": "bullets", "title": "What ships",
         "bullets": ["New sign-up flow", "Welcome email", "First-run checklist"]},
    ],
}


def _wipe() -> None:
    User.objects.filter(email__in=[a[0] for a in ACCOUNTS]).delete()
    from core.models import Organization

    Organization.objects.filter(name=ORG_NAME).delete()


def _user(email, username, first, last):
    user = User.objects.create_user(
        username=username, email=email, password=PASSWORD,
        first_name=first, last_name=last,
    )
    # Fourteen days old, so nothing treats it as a brand-new sign-up.
    User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=14))
    return user


def _profile(user) -> None:
    from core.models import UserProfile

    profile, _ = UserProfile.objects.get_or_create(user=user)
    # A throwaway test account: its address counts as proven (U5 gate).
    profile.email_verified = True
    profile.tier = "pro"
    # The default wallet (100 credits) empties after a handful of scripted
    # turns — each chat turn's priced usage debits it — and agent executes
    # then 402. This is a throwaway local account: give it plenty.
    profile.credits_remaining = 1_000_000
    profile.llm_provider = PROVIDER
    profile.llm_model = MODEL
    profile.save()


def _priced_model() -> None:
    from llm.models import AIModel, AIProvider

    provider, _ = AIProvider.objects.update_or_create(
        slug=PROVIDER, defaults={"name": "OpenRouter", "is_active": True})
    AIModel.objects.update_or_create(value=MODEL, defaults={
        "provider": provider,
        "name": "DeepSeek V4.1 Flash",
        "is_active": True,
        "supports_text_input": True,
        "supports_text_generation": True,
        "supports_image_input": True,
        "supports_tool_calling": True,
        "input_price_per_million": Decimal("0.30"),
        "output_price_per_million": Decimal("1.20"),
        "context_window": 128_000,
    })


def _org(users: dict) -> int:
    from core.models import Membership, Organization

    org = Organization.objects.create(name=ORG_NAME, created_by=users["owner"])
    for role, user in users.items():
        Membership.objects.create(org=org, user=user, role=role)
    return org.id


def _agents(user) -> dict:
    from agents.config import AgentSerializer
    from agents.models import SubAgent

    made = {}
    for spec in AGENTS:
        data = {"provider": PROVIDER, "model": MODEL, "status": "active", **spec}
        serializer = AgentSerializer(data=data, context={"request": SimpleNamespace(user=user)})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            agent = AgentSerializer.apply(SubAgent(user=user), serializer.validated_data)
            agent.save()
        made[spec["name"]] = agent
    return made


def _files(user) -> None:
    from inference import vfs
    from office import deck

    scope = vfs.build_scope(user, "full")
    vfs.write_file(scope, "/Project brief.md", BRIEF_TEXT)
    spec = deck.validate(DECK)
    data = deck.render(spec, {})
    vfs.write_binary(scope, "/Launch plan.pptx", data,
                     text=deck.extract_text(spec), spec=deck.preview(spec))


def _runs(user, agents: dict) -> None:
    """One finished run and one waiting for approval, on the scripted model.

    Both runs share ONE event loop (`async_to_sync` once, not per run): the
    sqlite checkpointer is a process-wide singleton whose setup lock binds to
    the first loop that uses it, so a second loop fails checkpoint writes with
    "bound to a different event loop" and the approval pause never lands.
    (Found by running this, 2026-12-10: the second seeded run raised exactly
    that, and the process then hung at shutdown on the saver's aiosqlite
    worker thread, which is non-daemon and has no close door.)
    """
    from contextlib import ExitStack

    from agents.agent.runtime import run_agent

    from . import model

    async def both():
        await run_agent(
            agents["Researcher"], "Find three facts about wind power.", user=user)
        await run_agent(
            agents["Weekly reporter"], "Write this week's summary.", user=user)

    with ExitStack() as stack:
        model.install(stack)
        async_to_sync(both)()


def seed(*, with_runs: bool = True) -> dict:
    """Build the flow world. Returns what a caller may want to print."""
    safety.require_all()
    _wipe()
    _priced_model()
    users = {}
    for email, username, first, last, role in ACCOUNTS:
        users[role] = _user(email, username, first, last)
        _profile(users[role])
    org_id = _org(users)
    owner = users["owner"]
    agents = _agents(owner)
    _files(owner)
    if with_runs:
        _runs(owner, agents)
    return {
        "owner": OWNER,
        "password": PASSWORD,
        "org_id": org_id,
        "agents": {name: agent.id for name, agent in agents.items()},
    }
