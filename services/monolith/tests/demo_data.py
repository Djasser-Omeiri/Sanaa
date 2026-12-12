"""The demo world of the privacy and photo-link tests (M3.1).

It is the old seed_demo command, which the M3.1 card deletes (it reached into several
services; scripts/seed_demo.py replaces it for people in M3.6). The users now come from the
fake auth service, in the same order as before, so they keep the same ids. The profiles,
posts, requests, applications and reviews are made with the services, as before:
request 1 open, 2 with two applicants, 3 worker confirmed, 4 to 6 completed and reviewed,
7 waiting for the staff.
"""

from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.jobs import selectors as job_selectors
from apps.jobs import services as job_services
from apps.reviews import services as review_services
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services
from tests import fake_auth

PASSWORD = "Demo-Pass-2026"
STAFF_PHONE = "0555100000"
CLIENTS = [("Amine Benali", "0555100001"), ("Lydia Hamidi", "0555100002")]
# name, phone, trade, bio, latitude, longitude
WORKERS = [
    ("Karim Mansouri", "0555100011", "Plumber", "Plumber for 12 years.", "36.7538", "3.0589"),
    (
        "Yacine Boudiaf",
        "0555100012",
        "Electrician",
        "Home wiring and repairs.",
        "36.7450",
        "3.0700",
    ),
    ("Samir Ouali", "0555100013", "Plumber", "Bathrooms and kitchens.", "36.7600", "3.0500"),
]
COLORS = ["#c0392b", "#2980b9", "#27ae60"]


def login(phone: str) -> APIClient:
    """An API client signed in as the demo user with this phone (a token of the fake auth)."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {fake_auth.token(fake_auth.by_phone(phone))}")
    return client


def _photos() -> list[SimpleUploadedFile]:
    files = []
    for index, color in enumerate(COLORS, start=1):
        buffer = BytesIO()
        Image.new("RGB", (400, 300), color).save(buffer, format="PNG")
        files.append(SimpleUploadedFile(f"demo-{index}.png", buffer.getvalue(), "image/png"))
    return files


def build() -> None:
    staff = fake_auth.create_user(full_name="Demo Staff", phone=STAFF_PHONE, roles=["worker"])
    fake_auth.add_role(staff, "staff")

    trades = {trade.name: trade.id for trade in worker_selectors.list_trades()}
    clients = [
        fake_auth.register_user(full_name=n, role="client", phone=p).user for n, p in CLIENTS
    ]
    workers = []
    for name, phone, trade, bio, latitude, longitude in WORKERS:
        worker = fake_auth.register_user(full_name=name, role="worker", phone=phone).user
        worker_services.create_profile(
            roles=["worker"],
            user_id=worker.id,
            bio=bio,
            base_latitude=Decimal(latitude),
            base_longitude=Decimal(longitude),
            search_radius_km=20,
            trade_ids=[trades[trade]],
        )
        post = worker_services.create_post(
            user_id=worker.id,
            title=f"{trade} work",
            description=f"A finished {trade.lower()} job.",
            photos=_photos(),
        )
        worker_services.approve_post(roles=["staff"], post_id=post.id, staff_user_id=staff.id)
        workers.append(worker)

    karim, _, samir = workers
    amine, lydia = clients

    def new_request(client, trade: str, text: str, area: str, approve: bool = True):
        job_request = job_services.create_request(
            client_user_id=client.id,
            trade_id=trades[trade],
            description=text,
            latitude=Decimal("36.7538"),
            longitude=Decimal("3.0589"),
            general_area=area,
        )
        if approve:  # request moderation: workers only see approved requests
            job_services.approve_request(
                request_id=job_request.id, staff_user_id=staff.id, roles=["staff"]
            )
        return job_request

    def hire(job_request, client, worker):
        job_services.apply_to_request(request_id=job_request.id, worker_user_id=worker.id)
        application = job_selectors.get_application(
            request_id=job_request.id, worker_user_id=worker.id
        )
        job_services.confirm_worker(
            request_id=job_request.id, application_id=application.id, client_user_id=client.id
        )

    # 1. open, nobody applied yet
    new_request(amine, "Plumber", "The kitchen tap is leaking.", "Bab Ezzouar")
    # 2. open, with two applicants
    waiting = new_request(lydia, "Plumber", "Blocked bathroom drain.", "El Harrach")
    for worker in (karim, samir):
        job_services.apply_to_request(request_id=waiting.id, worker_user_id=worker.id)
    # 3. a worker is confirmed, the job is not finished
    in_progress = new_request(amine, "Plumber", "Water heater to replace.", "Hussein Dey")
    hire(in_progress, amine, karim)
    # 4 to 6. completed and reviewed: the workers already have a score
    for client, worker, rating, text in [
        (amine, karim, 5, "Pipe repair in the bathroom."),
        (lydia, karim, 4, "Leak under the sink."),
        (lydia, samir, 3, "New shower mixer."),
    ]:
        done = new_request(client, "Plumber", text, "Alger Centre")
        hire(done, client, worker)
        job_services.complete_request(request_id=done.id, client_user_id=client.id)
        review_services.create_review(
            request_id=done.id,
            client_user_id=client.id,
            rating=rating,
            comment="Good work." if rating >= 4 else "Correct.",
        )
    # 7. waiting for the staff: workers cannot see it yet (request moderation)
    new_request(amine, "Electrician", "A socket sparks in the living room.", "Kouba", False)
