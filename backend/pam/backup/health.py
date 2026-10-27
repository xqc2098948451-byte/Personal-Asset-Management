"""Owner-scoped, non-secret local backup and restore health."""

from .models import BackupRecord, RestoreTestRecord


def backup_health(owner_id):
    backup = BackupRecord.objects.filter(owner_id=owner_id).order_by("-started_at", "-id").first()
    restore = RestoreTestRecord.objects.filter(owner_id=owner_id,
        backup__owner_id=owner_id).order_by("-started_at", "-id").first()
    last_backup = (dict(backup_id=str(backup.pk), status=backup.status,
        started_at=backup.started_at, finished_at=backup.finished_at,
        copy_scope=backup.copy_scope, independent_copy="NOT_DELIVERED",
        encrypted=bool(backup.encrypted_sha256), error_category=backup.error_category or None)
        if backup else None)
    restore_test = (dict(test_id=str(restore.pk), backup_id=str(restore.backup_id),
        status=restore.status, started_at=restore.started_at,
        finished_at=restore.finished_at, error_category=restore.error_category or None)
        if restore else None)
    if backup is None:
        status, reason = "UNKNOWN", "NO_BACKUP_RECORD"
    elif backup.status == "FAILED":
        status, reason = "DEGRADED", "BACKUP_FAILED"
    elif backup.status == "RUNNING":
        status, reason = "PARTIAL", "BACKUP_RUNNING"
    elif restore is not None and restore.status == "FAILED":
        status, reason = "DEGRADED", "RESTORE_TEST_FAILED"
    elif restore is None or restore.status != "PASS" or restore.backup_id != backup.pk:
        status, reason = "PARTIAL", "LOCAL_RESTORE_NOT_TESTED"
    else:
        status, reason = "PARTIAL", "INDEPENDENT_COPY_NOT_DELIVERED"
    return dict(provider_status=status, provider_reason=reason,
        last_backup=last_backup, restore_test=restore_test)
