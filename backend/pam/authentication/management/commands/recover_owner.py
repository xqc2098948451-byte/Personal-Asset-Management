from django.core.management.base import BaseCommand

from pam.authentication.owner import change_owner_password


class Command(BaseCommand):
    help = "Replace the single owner's password locally and revoke all sessions."

    def handle(self, *args, **options):
        change_owner_password(create=False)
        self.stdout.write("Owner password replaced; all sessions revoked.")
