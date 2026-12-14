from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from sanaa_common.models import BaseModel, Moderated


class Trade(BaseModel):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class WorkerProfile(BaseModel):
    user_id = models.PositiveBigIntegerField(unique=True)
    bio = models.TextField(blank=True, default="")
    base_latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("-90")), MaxValueValidator(Decimal("90"))],
    )
    base_longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("-180")), MaxValueValidator(Decimal("180"))],
    )
    search_radius_km = models.PositiveIntegerField(default=10, validators=[MinValueValidator(1)])
    score = models.FloatField(default=0)
    review_count = models.PositiveIntegerField(default=0)
    trades = models.ManyToManyField(Trade, related_name="worker_profiles")

    def __str__(self) -> str:
        return f"worker {self.user_id}"


ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DEFAULT_PHOTO_EXTENSION = ".jpg"


def post_photo_path(instance: "PostPhoto", filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_PHOTO_EXTENSIONS:
        extension = DEFAULT_PHOTO_EXTENSION
    return f"portfolio/{uuid4().hex}{extension}"


class PortfolioPost(Moderated):
    profile = models.ForeignKey(WorkerProfile, on_delete=models.CASCADE, related_name="posts")
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title


class PostPhoto(BaseModel):
    post = models.ForeignKey(PortfolioPost, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=post_photo_path)
    position = models.PositiveIntegerField()

    class Meta:
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return f"Photo {self.position} of post {self.post_id}"


class ProcessedEvent(models.Model):
    """The id of an event already applied, so a redelivered event is ignored (M4.6)."""

    event_id = models.UUIDField(unique=True, editable=False)
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Event {self.event_id} received at {self.received_at:%Y-%m-%d %H:%M}"
