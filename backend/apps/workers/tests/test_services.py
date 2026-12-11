from decimal import Decimal
from io import BytesIO

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.workers import selectors, services
from apps.workers.models import PortfolioPost, Trade
from apps.accounts import services as account_services
from common.exceptions import ApplicationError, Conflict, Forbidden, NotFound
from apps.workers.services import WORKER_ROLE

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


@pytest.fixture
def media_root(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def make_photos(count: int = 3):
    image = BytesIO()
    Image.new("RGB", (1, 1), "white").save(image, format="PNG")
    content = image.getvalue()
    return [
        SimpleUploadedFile(f"photo-{index}.png", content, content_type="image/png")
        for index in range(count)
    ]


def make_user(*, role: str = "worker", phone: str = "0555000001"):
    return account_services.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    ).user


def create_profile_for(user, **over):
    data = {
        "bio": "I repair pipes.",
        "base_latitude": Decimal("36.753800"),
        "base_longitude": Decimal("3.058900"),
        "search_radius_km": 15,
        "trade_ids": [Trade.objects.get(name="Plumber").id],
    }
    data.update(over)
    return services.create_profile(user_id=user.id, roles=["worker"], **data)


def create_post_for(user, **over):
    data = {
        "title": "Bathroom pipes",
        "description": "Fixed a leaking pipe.",
        "photos": make_photos(),
    }
    data.update(over)
    return services.create_post(user_id=user.id, roles=["worker"], **data)