"""python manage.py consume_events: stores the job and review events (M4.2).

Runs forever in the "notifications-consumer" container of docker-compose.yml and stops cleanly
on SIGTERM (docker compose stop).
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.notifications.consumer import Consumer


class Command(BaseCommand):
    help = "Consume notifications.q and store one notification per user and event."

    def handle(self, *args, **options):
        if not settings.RABBITMQ_URL:
            raise CommandError("Set RABBITMQ_URL (see .env.example).")
        consumer = Consumer(settings.RABBITMQ_URL)
        consumer.install_signal_handlers()
        try:
            consumer.run()
        except Exception as error:  # a non-recoverable failure, not a connection error
            raise CommandError(f"{type(error).__name__}: {error}") from error
