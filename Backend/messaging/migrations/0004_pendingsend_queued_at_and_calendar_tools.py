# Sprint follow-ups 1 and 3: calendar invites join the send window, and a
# hold remembers when its tool began queueing it (`queued_at`), so a stop
# pressed while the database write was still landing is compared against
# the moment the send was asked for, not the moment the row appeared.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('messaging', '0003_pendingsend'),
    ]

    operations = [
        migrations.AddField(
            model_name='pendingsend',
            name='queued_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='pendingsend',
            name='tool',
            field=models.CharField(
                choices=[
                    ('message_send', 'Message'),
                    ('gmail_send_message', 'Email'),
                    ('calendar_create_event', 'Calendar invite'),
                    ('calendar_update_event', 'Calendar change'),
                    ('calendar_delete_event', 'Calendar cancellation'),
                    ('calendar_respond_to_event', 'Calendar reply'),
                ],
                max_length=32,
            ),
        ),
    ]
