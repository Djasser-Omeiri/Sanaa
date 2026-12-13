"""python manage.py publish_outbox: sends the saved events to RabbitMQ (M4.1).

Runs forever in the "outbox" container of docker-compose.yml and stops cleanly on SIGTERM
(docker compose stop). With --once it sends what is waiting and exits (for a manual check).
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.jobs.outbox import Relay


class Command(BaseCommand):
    help = "Send the unsent outbox events to RabbitMQ (exchange sanaa.events)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="send every waiting event, then exit (fails instead of retrying)",
        )

    def handle(self, *args, once=False, **options):
        if not settings.RABBITMQ_URL:
            raise CommandError("Set RABBITMQ_URL (see .env.example).")
        relay = Relay(settings.RABBITMQ_URL)
        relay.install_signal_handlers()
        try:
            relay.run(once=once)
        except Exception as error:  # only with --once: the loop retries by itself otherwise
            raise CommandError(f"{type(error).__name__}: {error}") from error
