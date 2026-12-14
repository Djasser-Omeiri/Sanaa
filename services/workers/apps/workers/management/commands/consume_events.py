"""python manage.py consume_events: updates the worker score from review events (M4.6)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.workers.consumer import Consumer


class Command(BaseCommand):
    help = "Consume workers.q and update the worker score from review.created events."

    def handle(self, *args, **options):
        if not settings.RABBITMQ_URL:
            raise CommandError("Set RABBITMQ_URL (see .env.example).")
        consumer = Consumer(settings.RABBITMQ_URL)
        consumer.install_signal_handlers()
        try:
            consumer.run()
        except Exception as error:
            raise CommandError(f"{type(error).__name__}: {error}") from error
