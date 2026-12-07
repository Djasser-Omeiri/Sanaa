from django.db.models import QuerySet

from .models import Review


def review_exists_for_request(*, request_id: int) -> bool:
    return Review.objects.filter(request_id=request_id).exists()


def get_review_for_request(*, request_id: int) -> Review | None:
    return Review.objects.filter(request_id=request_id).first()


def list_reviews_for_worker(*, worker_user_id: int) -> QuerySet[Review]:
    return Review.objects.filter(worker_user_id=worker_user_id).order_by("-created_at", "-id")
