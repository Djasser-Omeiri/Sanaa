from decimal import Decimal
from io import BytesIO

from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image

from apps.accounts import selectors as account_selectors
from apps.accounts import services as account_services
from apps.jobs import selectors as job_selectors
from apps.jobs import services as job_services
from apps.reviews import services as review_services
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services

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


def photos() -> list[SimpleUploadedFile]:
    files = []
    for index, color in enumerate(COLORS, start=1):
        buffer = BytesIO()
        Image.new("RGB", (400, 300), color).save(buffer, format="PNG")
        files.append(SimpleUploadedFile(f"demo-{index}.png", buffer.getvalue(), "image/png"))
    return files


class Command(BaseCommand):
    help = "Create demo accounts, approved portfolios and requests in every status."

    def handle(self, *args, **options):
        if account_selectors.get_user_by_identifier(identifier=STAFF_PHONE) is not None:
            self.stdout.write("The demo data already exists. Nothing was changed.")
            return
        with transaction.atomic():
            self._seed()
        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"Password for every demo account: {PASSWORD}")
        self.stdout.write(f"  staff   {STAFF_PHONE}")
        for name, phone in CLIENTS:
            self.stdout.write(f"  client  {phone}  {name}")
        for name, phone, *_ in WORKERS:
            self.stdout.write(f"  worker  {phone}  {name}")

    def _register(self, *, name: str, phone: str, role: str):
        return account_services.register_user(
            full_name=name, password=PASSWORD, role=role, phone=phone
        ).user

    def _seed(self):
        staff = self._register(name="Demo Staff", phone=STAFF_PHONE, role="worker")
        apps.get_model("accounts", "Role").objects.get_or_create(name="staff")
        staff.roles.add(apps.get_model("accounts", "Role").objects.get(name="staff"))

        trades = {trade.name: trade.id for trade in worker_selectors.list_trades()}
        clients = [self._register(name=n, phone=p, role="client") for n, p in CLIENTS]
        workers = []
        for name, phone, trade, bio, latitude, longitude in WORKERS:
            worker = self._register(name=name, phone=phone, role="worker")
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
                photos=photos(),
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
                request_id=job_request.id,
                application_id=application.id,
                client_user_id=client.id,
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
