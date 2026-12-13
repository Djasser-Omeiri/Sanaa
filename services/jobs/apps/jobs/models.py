from pathlib import Path
from uuid import uuid4

from django.db import models
from django.utils import timezone
from sanaa_common.models import BaseModel, Moderated


class JobRequest(Moderated):
    """A job that a client publishes (FP2). Example: "my kitchen tap is leaking".

    Request moderation: a new request starts "pending" (moderation_status, from Moderated).
    Workers only see approved requests; staff approve them, or reject them with a reason that
    the client sees. The client can then edit the request, which sends it back to "pending".
    """

    class Status(models.TextChoices):
        OPEN = "open"  # workers can see it and apply
        WORKER_CONFIRMED = "worker_confirmed"  # the client chose a worker (task C3.1)
        COMPLETED = "completed"  # the job is done (task C3.3)

    # Links to other modules are plain ids, never ForeignKeys (architecture rule 4).
    client_user_id = models.PositiveBigIntegerField()  # the User (accounts) who created it
    trade_id = models.PositiveBigIntegerField()  # the Trade (workers), e.g. plumber

    description = models.TextField(max_length=2000)
    # Exact location: only the owner client ever sees it (FC2).
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    # What workers and the public see instead of the exact location, e.g. "Bab Ezzouar".
    general_area = models.CharField(max_length=120)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]  # newest first
        indexes = [
            # GET requests/mine: a client's own requests
            models.Index(fields=["client_user_id", "-created_at"], name="jobreq_client_idx"),
            # GET requests/nearby (task C2.2): open requests of a trade in a latitude range
            models.Index(fields=["status", "trade_id", "latitude"], name="jobreq_nearby_idx"),
            # GET staff/requests: the moderation queue, oldest first
            models.Index(fields=["moderation_status", "updated_at"], name="jobreq_moderation_idx"),
        ]

    def __str__(self) -> str:
        return f"Request {self.pk} ({self.status})"


ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DEFAULT_PHOTO_EXTENSION = ".jpg"


def request_photo_path(instance: "RequestPhoto", filename: str) -> str:
    """Store each photo under a random name, so a file name cannot be guessed.

    The extension of the uploaded name is kept only when it is an image extension we
    accept; anything else (".exe", ".php", no extension...) becomes ".jpg".
    """
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_PHOTO_EXTENSIONS:
        extension = DEFAULT_PHOTO_EXTENSION
    return f"requests/{uuid4().hex}{extension}"


class RequestPhoto(BaseModel):
    """A photo of a job request. A request has 0 to 3 photos (rule checked in services.py)."""

    # A ForeignKey is fine here: JobRequest and RequestPhoto are both in the jobs module.
    request = models.ForeignKey(JobRequest, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=request_photo_path)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"Photo {self.pk} of request {self.request_id}"


class Application(BaseModel):
    """A worker applies to an open job request (FP7). The client later picks one (task C3.1)."""

    class Status(models.TextChoices):
        APPLIED = "applied"  # waiting for the client's choice
        CONFIRMED = "confirmed"  # the client chose this worker (task C3.1)
        NOT_SELECTED = "not_selected"  # the client chose another worker (task C3.1)

    # A ForeignKey is fine: JobRequest and Application are both in the jobs module.
    request = models.ForeignKey(JobRequest, on_delete=models.CASCADE, related_name="applications")
    worker_user_id = models.PositiveBigIntegerField()  # the worker's User id (accounts), no FK
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            # one application per worker per request (FP7), also checked in services.py
            models.UniqueConstraint(
                fields=["request", "worker_user_id"], name="one_application_per_worker"
            ),
            # at most one confirmed application per request (FP9, used by task C3.1)
            models.UniqueConstraint(
                fields=["request"],
                condition=models.Q(status="confirmed"),
                name="one_confirmed_per_request",
            ),
        ]
        indexes = [
            # GET applications/mine (task C2.4): a worker's own applications
            models.Index(fields=["worker_user_id", "-created_at"], name="application_worker_idx"),
        ]

    def __str__(self) -> str:
        return f"Application {self.pk} of worker {self.worker_user_id} ({self.status})"


class OutboxEvent(models.Model):
    """An event waiting to be sent to RabbitMQ (M4.1, section 7 step 4): the outbox.

    events.publish writes the row in the same transaction as the change it announces, so the
    two are saved together or not at all. The publish_outbox command (its own container) then
    sends the unsent rows to the sanaa.events exchange and sets sent_at. If RabbitMQ is down,
    the rows simply wait: the request of the user never fails or waits because of RabbitMQ.
    """

    # Sent with the message: the consumers use it to ignore an event they already received.
    event_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=60)  # also the routing key, e.g. "application.created"
    data = models.JSONField()  # only ids and small facts (section 5), checked against M3.5
    occurred_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)  # empty until RabbitMQ has it

    class Meta:
        ordering = ["id"]
        indexes = [
            # The relay reads "sent_at IS NULL ORDER BY id LIMIT 50" every second.
            models.Index(fields=["sent_at", "id"], name="outbox_sent_at_id_idx"),
        ]

    def __str__(self) -> str:
        state = "sent" if self.sent_at else "waiting"
        return f"Event {self.pk} {self.name} ({state})"
