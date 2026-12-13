"""python manage.py purge_outbox: deletes the outbox rows sent long ago (M4.1).

A sent row is only history: RabbitMQ has the message. Unsent rows are never deleted.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.jobs.models import OutboxEvent

DEFAULT_DAYS = 7


class Command(BaseCommand):
    help = "Delete the outbox events sent more than --days days ago (default 7)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=DEFAULT_DAYS)

    def handle(self, *args, days=DEFAULT_DAYS, **options):
        limit = timezone.now() - timedelta(days=days)
        deleted, _ = OutboxEvent.objects.filter(sent_at__lt=limit).delete()
        self.stdout.write(f"Deleted {deleted} outbox event(s) sent before {limit:%Y-%m-%d %H:%M}.")
