"""Declared monitor dependencies only. No handler construction or collection I/O."""
from pam.jobs import collection_scope
from pam.jobs.collection_schedule import (
    ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, ANNOUNCEMENT_LANE, JOB_LANES,
    ROLLING_ANNOUNCEMENT_JOBS, ROLLING_ANNOUNCEMENT_LANES,
)
from pam.jobs.formal_collection_scope import SUPPORTED_JOBS
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES

SOURCE_LABELS = {
    'fund-portfolio': '证监会基金披露与份额识别',
    'fund-returns': '证监会基金披露、Vanguard、Invesco 与外汇局',
    'dividend-returns': '证监会基金披露、中证指数与华证指数',
    'gold-returns': '证监会基金披露与上海黄金交易所',
    **{f'{pool}-{kind}': f'{name}基金{label}来源'
       for pool, name in (('dividend', '红利'), ('gold', '黄金'))
       for kind, label in (('nav', '净值'), ('fees', '费率'), ('metadata', '基础资料'))},
}

# The formal bond handler performs reference enrichment inside the quote job.
CHANNELS = {
    'abc-bond': tuple(QUOTE_SOURCE_PROFILES), 'bond-contract': ('SOURCE06',),
    'fund-nav': ('SOURCE01',), 'fund-metadata': ('SOURCE02',),
    'fund-fees': ('EID_PRODUCT_SUMMARIES',), 'yield-curve': ('UDR015_CLOSING_YIELD',),
    'calendar': ('calendar',), 'fx-rate': ('fx-rate',),
    **{lane: (lane,) for lane in SOURCE_LABELS},
}


def lineage(*, formal_profile=None, profile=None, jobs=()):
    # formal_market_handlers requires exactly profile.job_keys. Never enable
    # split producers just because an old definition remains in the database.
    formal = formal_profile is not None
    active = ({job['job_key'] for job in jobs if job.get('enabled')} if not formal else
              set(getattr(formal_profile, 'job_keys', ())) & SUPPORTED_JOBS)
    shared_bonds = formal or (profile is not None and collection_scope.enabled(profile))
    producers = []

    def declare(key, lane, channels, **extra):
        producers.append(dict(job_key=key, lane=lane, sources=list(channels),
                              source_label=SOURCE_LABELS.get(lane), **extra))

    for key, lane in JOB_LANES.items():
        if key == ANNOUNCEMENT_JOB or key in ANNOUNCEMENT_GROUP_JOBS or key in ROLLING_ANNOUNCEMENT_JOBS:
            continue
        if formal and key not in active:
            continue
        declare(key, lane, CHANNELS.get(lane, ()))
    declare('bond-quote-refresh' if shared_bonds else 'bond-contract-refresh', 'bond-contract', ['SOURCE06'])
    for key, group in ANNOUNCEMENT_GROUP_JOBS.items():
        declare(key if key in active else ANNOUNCEMENT_JOB, f'{ANNOUNCEMENT_LANE}-{group}', ['SOURCE04'])
    for key, group in ROLLING_ANNOUNCEMENT_JOBS.items():
        declare(key if key in active else ANNOUNCEMENT_JOB, ROLLING_ANNOUNCEMENT_LANES[group], ['SOURCE04'])
    if active.intersection(ANNOUNCEMENT_GROUP_JOBS):
        declare(ANNOUNCEMENT_JOB, 'announcement-audit', ['SOURCE04'], label='公告复核（22:20）')
    else:
        declare(ANNOUNCEMENT_JOB, ANNOUNCEMENT_LANE, ['SOURCE04'])

    links = [dict(source='dataset:' + lane, target='consumer:valuation')
             for lane in ('fund-nav', 'gold-nav', 'dividend-nav', 'abc-bond', 'bond-contract', 'yield-curve', 'fx-rate')]
    links.extend(dict(source=source, target=target) for source, target in (
        ('consumer:valuation', 'service:fmsa_sync'), ('consumer:valuation', 'service:email_alerts'),
        ('consumer:valuation', 'service:daily-snapshot'), ('service:daily-snapshot', 'consumer:history'),
        ('dataset:monthly-snapshot', 'consumer:history'), ('service:daily-snapshot', 'service:backup'),
        ('service:backup', 'consumer:recovery'),
    ))
    return dict(producers=producers, links=links)
