# A stop kept on the conversation, so a held send can be cancelled by it
# whatever happened to the in-process run registry (messaging/holds.py).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0022_chatattachment_scan_incomplete'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatsession',
            name='stopped_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
