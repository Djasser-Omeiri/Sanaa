from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from sanaa_common.models import BaseModel


class Review(BaseModel):
    request_id = models.PositiveBigIntegerField(unique=True)
    client_user_id = models.PositiveBigIntegerField()
    worker_user_id = models.PositiveBigIntegerField()
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["worker_user_id", "-created_at"], name="review_worker_idx"),
        ]

    def __str__(self) -> str:
        return f"Review {self.pk} of worker {self.worker_user_id} ({self.rating}/5)"
