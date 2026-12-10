from django.apps import AppConfig


class E2eConfig(AppConfig):
    """The flow-test tools. Listed in INSTALLED_APPS by `settings/e2e.py` only.

    `ready()` refuses to start the app under any other settings, so adding it
    to a real deployment by mistake fails the boot instead of shipping a
    server that answers from a script.
    """

    name = 'e2e'
    label = 'e2e'
    verbose_name = 'Flow tests (e2e only)'

    def ready(self):
        from .safety import require_e2e_settings

        require_e2e_settings()
