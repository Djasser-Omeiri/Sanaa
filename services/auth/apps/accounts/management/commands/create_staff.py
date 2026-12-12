"""manage.py create_staff (M3.1): the only way to create a staff account.

    python manage.py create_staff --phone 0555100000 --password "..." --full-name "Demo Staff"

Registration never gives the staff role. Running the command again for the same phone or
email changes nothing.
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from sanaa_common.exceptions import ApplicationError

from apps.accounts import services


class Command(BaseCommand):
    help = "Create a user with the staff role (does nothing if the phone or email is used)."

    def add_arguments(self, parser):
        parser.add_argument("--phone")
        parser.add_argument("--email")
        parser.add_argument("--password", required=True)
        parser.add_argument("--full-name", required=True)

    def handle(self, *args, phone=None, email=None, password, full_name, **options):
        if not phone and not email:
            raise CommandError("Give --phone or --email.")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        try:
            user, created = services.create_staff(
                full_name=full_name, password=password, phone=phone, email=email
            )
        except ApplicationError as error:
            raise CommandError(error.message) from None
        if created:
            self.stdout.write(self.style.SUCCESS(f"Staff user {user.id} created."))
        else:
            self.stdout.write(
                f"A user with this phone or email already exists ({user.id}). Nothing was changed."
            )
