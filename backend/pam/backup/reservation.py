"""Conservative forecast envelope; actual occupancy remains profile-bound."""
import shutil

from .trial import TrialBackupError

# Owner permits raising this conservative forecast peak. This does not change
# the original actual-occupancy, point-count or minimum-free-space limits.
RESERVATION_LIMIT_BYTES = 4 * 1024**3


def reserved_capacity(original, profile, packages, restores, *, reserve, new_point=False):
    used = original(profile, packages, restores, reserve=0, new_point=new_point)
    if reserve:
        if type(reserve) is not int or reserve <= 0 or used + reserve > RESERVATION_LIMIT_BYTES:
            raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
        if any(shutil.disk_usage(path).free < reserve + profile.limits['minimum_free_bytes']
                for path in (packages, restores)):
            raise TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')
    return used
