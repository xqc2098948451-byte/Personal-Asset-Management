"""Host-local nonblocking owner admission. Metadata contains only a timestamp."""
from contextlib import contextmanager
from pathlib import Path
import math
from time import monotonic

from pam.jobs.collection_pdf_admission import _process_lock


@contextmanager
def trial_admission(owner_id,*,database=None,record_attempt=True):
    if type(owner_id) is not int or owner_id<1:raise ValueError('TRIAL_ADMISSION_UNAVAILABLE')
    if database is None:
        from django.db import connection
        if connection.vendor == 'postgresql':
            from pam.jobs.postgresql_runtime import collection_data_root

            path = collection_data_root() / f'.bond-trial-{owner_id}.lock'
        else:
            database=connection.settings_dict['NAME']
    if database is not None:
        database=Path(database).resolve(strict=True)
        path=database.with_name(database.name+f'.bond-trial-{owner_id}.lock')
    with _process_lock(path) as file:
        if file is None:raise ValueError('TRIAL_BUSY')
        file.seek(1);raw=file.read(64)
        if len(raw)>32:raise ValueError('TRIAL_ADMISSION_UNAVAILABLE')
        now=monotonic()
        if raw:
            try:previous=float(raw.decode('ascii'))
            except (ValueError,UnicodeError):raise ValueError('TRIAL_ADMISSION_UNAVAILABLE') from None
            if not math.isfinite(previous):raise ValueError('TRIAL_ADMISSION_UNAVAILABLE')
            if record_attempt and 0<=now-previous<10:raise ValueError('TRIAL_RATE_LIMITED')
        if record_attempt:
            file.seek(1);file.write(format(now,'.9f').encode('ascii'));file.truncate();file.flush()
        yield
