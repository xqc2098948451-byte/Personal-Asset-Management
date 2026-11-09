"""Forward reservations within the existing collection cgroup, no host writes."""
import subprocess

from . import calendar_collection_policy as policy

POOL_MIB=1280
HEAVY=policy.HEAVY_LANES|frozenset(('abc-bond','gold-fees','gold-returns'))


def ordered_due(pending):
    from .collection_schedule import JOB_LANES,deadline
    pending=list(pending)
    positions=[index for index,(_,slot)in enumerate(pending)if policy.active_at(slot)]
    ordered=sorted((pending[index]for index in positions),
        key=lambda item:deadline(JOB_LANES[item[0]],item[1],policy.TRIAL_END))
    for index,item in zip(positions,ordered):pending[index]=item
    return tuple(pending)


def limits(lane,slot):
    from pam.market import gold_scope
    if not policy.active_at(slot) and not (lane.startswith('gold-') and gold_scope.active_at(slot)):return None
    if lane not in policy.KNOWN_LANES:raise ValueError('COLLECTION_RESOURCE_LANE')
    # Ordinary announcement windows still contain an isolated PDF child; its
    # memory reservation must include both the Django caller and the parser.
    memory=512 if lane in HEAVY else 384 if lane=='fund-announcements' else 192
    # Chrome's isolated renderer reached 73 tasks in the native offline proof;
    # 48 prevented Page.enable. This stays inside the existing 160-task pool.
    return dict(memory_mib=memory,tasks_max=96 if lane=='abc-bond'else 16)


def can_start(lane,slot,running):
    proposed=limits(lane,slot)
    if proposed is None:return True
    used=0
    for key,started_slot in running.items():
        bound=limits(key,started_slot)
        # A legacy child has no individual cap: let it drain before admission.
        if bound is None:return False
        used+=bound['memory_mib']
    return used+proposed['memory_mib']<=POOL_MIB


def maintenance_clear(*,run=subprocess.run):
    """Unknown or active maintenance denies a new reference opportunity."""
    try:
        result=run(['/usr/bin/systemctl','--user','is-active',
            'pam-trial-backup-check.service','pam-trial-restore-check.service'],
            capture_output=True,text=True,timeout=2)
    except (OSError,subprocess.SubprocessError):return False
    return result.returncode in(0,3) and result.stdout.splitlines()==['inactive','inactive']
