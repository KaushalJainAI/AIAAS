"""Build the image the dev-only docker workspace engine runs."""
import subprocess
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from workspaces.engines import docker_dev

IMAGE_DIR = Path(__file__).resolve().parents[2] / 'image'


class Command(BaseCommand):
    help = f'Build {docker_dev.DEFAULT_IMAGE} for the local docker workspace engine (dev only).'

    def handle(self, *args, **options):
        if not docker_dev.available():
            raise CommandError(
                'Building the workspace image needs local development (DEBUG on) and '
                'Docker installed, with `docker` on the PATH.'
            )
        # The context is the image folder alone, so no platform file can get in.
        # Output is not captured: a long build shows its progress as it goes.
        code = subprocess.run(
            ['docker', 'build', '-t', docker_dev.DEFAULT_IMAGE, str(IMAGE_DIR)], check=False,
        ).returncode
        if code != 0:
            raise CommandError(
                f'docker build failed (exit code {code}). Is Docker running? See the output above.'
            )
        self.stdout.write(self.style.SUCCESS(f'Built {docker_dev.DEFAULT_IMAGE}.'))
