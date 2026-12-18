"""Forward reservations within the existing collection cgroup, no host writes."""
import subprocess

from . import calendar_collection_policy as policy
from .collection_schedule import ANNOUNCEMENT_LANES, ROLLING_ANNOUNCEMENT_TIMES

POOL_MIB=1280
POSTGRESQL_WORKERS = 2
HEAVY=policy.HEAVY_LANES|frozenset(('abc-bond','gold-fees','gold-returns'))
EID_COLLECTION_LANES = ANNOUNCEMENT_LANES | {
    'fund-portfolio', 'fund-nav', 'dividend-nav', 'gold-nav', 'fund-metadata', 'dividend-metadata', 'gold-metadata',
    'fund-fees', 'dividend-fees', 'gold-fees', 'fund-returns', 'dividend-returns', 'gold-returns',
}


def ordered_due(pending):
    from .collection_schedule import JOB_LANES,deadline
    from . import weekly_fund_policy as weekly
    from .formal_collection_scope import formal_policy_active
    from datetime import timedelta
    pending=list(pending)
    positions=[index for index,(_,slot)in enumerate(pending)if policy.active_at(slot)]
    def order(item):
        key, slot = item
        lane = JOB_LANES[key]
        priority = 2
        if weekly.weekend_active_at(slot):
            if lane.endswith('-nav') or lane in ANNOUNCEMENT_LANES:
                priority = 0
            elif lane.endswith('-returns'):
                priority = 1
        limit = slot + timedelta(days=1) if formal_policy_active() else policy.TRIAL_END
        until = deadline(lane, slot, limit)
        if lane == 'fund-fees' and weekly.staggered_active_at(slot):
            until = min(until, policy.fund_fee_claim_deadline(slot))
        return until, priority

    ordered=sorted((pending[index]for index in positions),
        key=order)
    for index,item in zip(positions,ordered):pending[index]=item
    return tuple(pending)


def limits(lane,slot):
    from pam.market import gold_scope
    if not policy.active_at(slot) and not (lane.startswith('gold-') and gold_scope.active_at(slot)):return None
    if lane not in policy.KNOWN_LANES:raise ValueError('COLLECTION_RESOURCE_LANE')
    # Ordinary announcement windows still contain an isolated PDF child; its
    # memory reservation must include both the Django caller and the parser.
    memory=512 if lane in HEAVY else 384 if lane in ANNOUNCEMENT_LANES else 192
    # Chrome's isolated renderer reached 73 tasks in the native offline proof;
    # 48 prevented Page.enable. This stays inside the existing 160-task pool.
    return dict(memory_mib=memory,tasks_max=96 if lane=='abc-bond'else 16)


def can_start(lane,slot,running):
    from . import weekly_fund_policy as weekly
    from .collection_schedule import uses_gap_window

    if (lane == 'fund-portfolio' and EID_COLLECTION_LANES.intersection(running)
            or 'fund-portfolio' in running and lane in EID_COLLECTION_LANES):
        return False
    if lane in ROLLING_ANNOUNCEMENT_TIMES and EID_COLLECTION_LANES.intersection(running):
        return False

    if uses_gap_window(lane, slot) and any(other in HEAVY for other in running):
        return False
    if weekly.active_at(slot) and lane in ('dividend-nav','dividend-metadata','gold-nav','gold-metadata'):
        family = lane.split('-')[0]
        if any(running.get(family+'-'+kind)==slot for kind in ('nav','metadata')):
            return False
    proposed=limits(lane,slot)
    if proposed is None:return True
    used=0
    for key,started_slot in running.items():
        bound=limits(key,started_slot)
        # A legacy child has no individual cap: let it drain before admission.
        if bound is None:return False
        used+=bound['memory_mib']
    return used+proposed['memory_mib']<=POOL_MIB


def postgres_worker_available(running):
    """Two workers, each with up to one ORM and one evidence-lock connection."""
    return len(running) < POSTGRESQL_WORKERS


def maintenance_clear(*,run=subprocess.run):
    """Allow reference work after both maintenance services have exited."""
    units = ('pam-trial-backup-check.service', 'pam-trial-restore-check.service')
    try:
        result = run(['/usr/bin/systemctl', '--user', 'show',
            '--property=Id,LoadState,ActiveState,MainPID,ControlPID', *units],
            capture_output=True,text=True,timeout=2)
    except (OSError, subprocess.SubprocessError):
        return False
    if result.returncode != 0:
        return False

    states = {}
    for block in result.stdout.strip().split('\n\n'):
        properties = dict(line.split('=', 1) for line in block.splitlines() if '=' in line)
        unit = properties.get('Id')
        if unit in states:
            return False
        states[unit] = properties

    return states.keys() == set(units) and all(
        properties.get('LoadState') == 'loaded'
        and properties.get('ActiveState') in ('inactive', 'failed')
        and properties.get('MainPID') == properties.get('ControlPID') == '0'
        for properties in states.values()
    )
