from django.core.management.base import BaseCommand

from pam.authentication.owner import change_owner_password


class Command(BaseCommand):
    help = "Create the single owner through hidden interactive password input."

    def handle(self, *args, **options):
        change_owner_password(create=True)
        self.stdout.write("Owner created.")
