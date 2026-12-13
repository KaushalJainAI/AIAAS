"""Spend caps: `null` is unlimited, and `0` is a real cap of nothing.

Until now `spendCapRupees: 0` meant unlimited (the runtime tested the value for
truth), and a missing key meant unlimited too. The new meaning makes `0` a cap
of no spend, so every agent that was unlimited has to be written down as
unlimited (`null`) or its behaviour would change. Rows that said `0`, and rows
with no key at all, both become `null`. Any positive cap a person chose is
left alone.

Not reversible in a useful way: `null` cannot be told apart from a cap set
after this migration, and turning it back into `0` would cap agents that were
never capped. The reverse is therefore a no-op.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    SubAgent = apps.get_model('orchestrator', 'SubAgent')
    for agent in SubAgent.objects.only('id', 'guardrails').iterator():
        guards = agent.guardrails if isinstance(agent.guardrails, dict) else {}
        cap = guards.get('spendCapRupees')
        if cap is None or cap == 0:
            agent.guardrails = {**guards, 'spendCapRupees': None}
            agent.save(update_fields=['guardrails'])


class Migration(migrations.Migration):

    dependencies = [
        ('orchestrator', '0029_raise_default_run_seconds'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
