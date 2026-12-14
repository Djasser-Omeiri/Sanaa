"""python manage.py consume_events: updates the worker score from review events (M4.6)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.workers.consumer import run


class Command(BaseCommand):
    help = "Consume workers.q and update the worker score from review.created events."

    def handle(self, *args, **options):
        if not settings.RABBITMQ_URL:
            raise CommandError("Set RABBITMQ_URL (see .env.example).")
        try:
            run(settings.RABBITMQ_URL)
        except Exception as error:
            raise CommandError(f"{type(error).__name__}: {error}") from error
