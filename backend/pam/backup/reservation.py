"""Conservative forecast envelope; actual occupancy keeps its separate guard."""
import shutil

from .trial import TrialBackupError
from pam.config.trial_resource_policy import forecast_limit, minimum_free_bytes, postgresql_backup_uses_disk

# Historical callers retain this literal. The explicit policy supplies an
# effective limit without rewriting original profile/authority records.
RESERVATION_LIMIT_BYTES = 4 * 1024**3


def reserved_capacity(original, profile, packages, restores, *, reserve, new_point=False):
    if reserve and (type(reserve) is not int or reserve <= 0):
        raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
    if postgresql_backup_uses_disk(packages, restores, profile=profile):
        return original(profile, packages, restores, reserve=reserve, new_point=new_point)
    used = original(profile, packages, restores, reserve=0, new_point=new_point)
    if reserve:
        if used + reserve > forecast_limit(profile):
            raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
        if any(shutil.disk_usage(path).free < reserve + minimum_free_bytes(profile)
                for path in (packages, restores)):
            raise TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')
    return used
