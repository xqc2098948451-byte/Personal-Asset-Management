"""Local PostgreSQL bindings for collection workers and their parser lock."""

from pathlib import Path
import os
import stat

from django.conf import settings
from django.db import connection

from .lease import require_scheduler_enabled


def collection_data_root():
    """Use a private directory with a fixed lock name shared across workers."""
    configured = getattr(settings, 'PAM_PG_COLLECTION_DATA_ROOT', None)
    try:
        if not configured:
            raise ValueError('Missing collection data root.')
        path = Path(configured)
        if (not path.is_absolute() or path.resolve(strict=True) != path or path == path.parent
                or any(part.is_symlink() for part in (path, *path.parents))):
            raise ValueError('Unbound collection data root.')
        info = path.stat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(
                stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0):
            raise ValueError('Noncanonical collection data root.')
        if os.name == 'posix' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise ValueError('Collection data root must be private to the runtime user.')
    except (OSError, TypeError, ValueError) as exc:
        raise ValueError('COLLECTION_PDF_LOCK_PATH') from exc
    return path


def verify_trial_database(profile):
    """Bind the unchanged trial profile and data root to the configured rehearsal database."""
    require_scheduler_enabled()
    if (connection.vendor != 'postgresql' or getattr(settings, 'ENVIRONMENT', None) != 'test'
            or getattr(profile, 'schema_version', None) != 2
            or getattr(settings, 'PAM_PG_TRIAL_PROFILE_SHA256', None) != profile.profile_sha256
            or collection_data_root() != profile.data_root):
        raise ValueError('Trial PostgreSQL profile binding differs.')
    config = connection.settings_dict
    with connection.cursor() as cursor:
        cursor.execute('SELECT host(inet_server_addr()), inet_server_port(), current_database(), current_user')
        if cursor.fetchone() != ('127.0.0.1', int(config['PORT']), config['NAME'], config['USER']):
            raise ValueError('Trial PostgreSQL database identity differs.')
