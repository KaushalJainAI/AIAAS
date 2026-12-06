"""
Seed a set of realistic sample Skills for local development.

A Skill is not decoration: `agents/agent/runtime.py::build_system_prompt`
pastes `title` + `content` straight into the agent's system prompt under
"SKILLS - instructions you have been given for this work". So the sample rows
here are written the way a real skill has to be written - procedural
instructions addressed to the agent, not prose about the topic - otherwise the
Skills page looks populated while every agent that attaches one gets noise.

Categories match the picker in `better-n8n-frontend/src/pages/Skills.tsx`;
anything else renders as a chip the user cannot reproduce from the UI.

Idempotent: rows are matched on (user, title), so re-running updates in place
rather than duplicating. `--embed` additionally indexes each skill into the
shared skills KB (inference app) so the vector half of `SkillService.hybrid_search`
has something to score (without it search still works, on the fuzzy half alone).
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from skills.models import Skill

# The catalogue lives in `skills/catalogue.py` (2026-11-27), so this file is
# only the command and the data can be reviewed and tested on its own.
from skills.catalogue import SKILLS


class Command(BaseCommand):
    help = "Seed realistic sample Skills for local development (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            help="Username to own the skills. Defaults to the first superuser, "
                 "else the first user in the table.",
        )
        parser.add_argument(
            "--embed",
            action="store_true",
            help="Also index skills into the shared skills KB so vector search "
                 "scores these rows. Loads the platform embedding model, so it "
                 "is slow on first run.",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete the seeded titles for this user before inserting.",
        )

    def handle(self, *args, **options):
        User = get_user_model()

        if options["user"]:
            user = User.objects.filter(username=options["user"]).first()
            if not user:
                raise CommandError(f"No user with username {options['user']!r}")
        else:
            user = (User.objects.filter(is_superuser=True).order_by("id").first()
                    or User.objects.order_by("id").first())
            if not user:
                raise CommandError(
                    "No users exist. Run `python manage.py createsuperuser` first."
                )

        titles = [s["title"] for s in SKILLS]

        with transaction.atomic():
            if options["clear"]:
                deleted, _ = Skill.objects.filter(user=user, title__in=titles).delete()
                self.stdout.write(f"Cleared {deleted} existing seeded skill(s).")

            created = updated = 0
            for spec in SKILLS:
                _, was_created = Skill.objects.update_or_create(
                    user=user,
                    title=spec["title"],
                    defaults={
                        "description": spec["description"],
                        "content": spec["content"].strip(),
                        "category": spec["category"],
                        "is_shared": spec["is_shared"],
                    },
                )
                created += was_created
                updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"Seeded skills for {user.username}: {created} created, {updated} updated "
            f"({sum(s['is_shared'] for s in SKILLS)} shared publicly)."
        ))

        if options["embed"]:
            self._embed(user, titles)

    def _embed(self, user, titles):
        from inference.engine import run_kb_async
        from skills.services import SkillService

        service = SkillService()
        done = failed = 0
        for skill in Skill.objects.filter(user=user, title__in=titles):
            try:
                run_kb_async(service.update_embedding(skill))
                done += 1
            except Exception as exc:  # embeddings are optional; search falls back to fuzzy
                failed += 1
                self.stderr.write(f"  embedding failed for {skill.title!r}: {exc}")
        self.stdout.write(self.style.SUCCESS(f"Embedded {done} skill(s), {failed} failed."))
