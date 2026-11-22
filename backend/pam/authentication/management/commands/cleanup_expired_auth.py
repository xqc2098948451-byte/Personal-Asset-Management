"""Preview or remove one bounded batch of expired authentication records."""
import json

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from pam.authentication.rate_limit import expired_ip_buckets
from pam.backup.models import BackupLease, RestoreTestRecord
from pam.core.transactions import read_transaction, run_short_write


class Command(BaseCommand):
    help = "Preview expired sessions and IP rate-limit buckets. Use --apply to delete a bounded batch."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--batch-size", type=int, default=500)

    def handle(self, *, apply, batch_size, **options):
        if type(batch_size) is not int or not 1 <= batch_size <= 500:
            raise CommandError("Batch size must be between 1 and 500.")
        if settings.SESSION_ENGINE != "django.contrib.sessions.backends.db":
            raise CommandError("This cleanup requires Django database sessions.")

        current = timezone.now()
        candidates = {
            "sessions": Session.objects.filter(expire_date__lte=current).order_by("expire_date", "pk"),
            "ip_buckets": expired_ip_buckets(current).order_by("last_attempt_at", "pk"),
        }
        result = {"as_of": current.isoformat(), "mode": "apply" if apply else "preview"}
        if apply:
            result.update(run_short_write(
                lambda: self._delete(candidates, batch_size), operation="auth_retention"
            ))
        else:
            with read_transaction():
                result["eligible"] = {name: rows.count() for name, rows in candidates.items()}
        self.stdout.write(json.dumps(result, sort_keys=True))

    @staticmethod
    def _delete(candidates, batch_size):
        if BackupLease.objects.filter(active=True).exists() or RestoreTestRecord.objects.filter(status="RUNNING").exists():
            return {
                "skipped": "BACKUP_OR_RESTORE_ACTIVE",
                "deleted": {"sessions": 0, "ip_buckets": 0},
            }
        deleted = {}
        for name, rows in candidates.items():
            keys = list(rows.values_list("pk", flat=True)[:batch_size])
            _, by_model = rows.filter(pk__in=keys).delete()
            deleted[name] = by_model.get(rows.model._meta.label, 0)
        return {"deleted": deleted}
