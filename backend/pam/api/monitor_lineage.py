"""Declared monitor dependencies only. No handler construction or collection I/O."""
from pam.jobs import collection_scope
from pam.jobs.collection_schedule import (
    ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, ANNOUNCEMENT_LANE, JOB_LANES,
    ROLLING_ANNOUNCEMENT_JOBS, ROLLING_ANNOUNCEMENT_LANES,
)
from pam.jobs.formal_collection_scope import SUPPORTED_JOBS
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES

from .fund_collection_monitor import FREQUENCIES, GROUP_NAMES, SHARED_FUND_TASKS

SOURCE_LABELS = {
    'fund-portfolio': '证监会基金披露与份额识别',
    'fund-returns': '证监会基金披露、Vanguard、Invesco 与外汇局',
    'dividend-returns': '证监会基金披露同表对比',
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


MARKET_INPUTS = ('fund-nav', 'gold-nav', 'dividend-nav', 'abc-bond', 'bond-contract', 'yield-curve', 'fx-rate')
HOST_CHANNELS = {
    'eid.csrc.gov.cn': ('SOURCE01', 'SOURCE02', 'SOURCE04', 'EID_PRODUCT_SUMMARIES', *SOURCE_LABELS),
    'www.chinamoney.com.cn': ('SOURCE06', 'UDR015_CLOSING_YIELD', 'fx-rate', 'calendar'),
}


def _directory(producers):
    # Each component keeps its own check and receipt even when the UI groups them.
    bindings, clusters, edges = [], [], []
    by_lane = {p['lane']: p for p in producers}
    channels = {source for p in producers for source in p['sources']}
    hosts = [dict(id=host, sources=[s for s in sources if s in channels])
             for host, sources in HOST_CHANNELS.items()]

    def edge(source, target, relation='CONSUMES', scope=None):
        edges.append(dict(source=source, target=target, relation=relation, scope=scope, evidence='DECLARED'))

    def bind(producer, lane, component, scope):
        key = producer['job_key']
        bindings.append(dict(job_key=key, lane=lane, component=component,
                             sources=producer['sources'], scope=scope))
        for source in producer['sources']:
            edge('source:' + source, 'job:' + key, 'READS', scope)
        edge('job:' + key, 'dataset:' + component, 'PRODUCES', scope)

    for lane, scope in (('abc-bond', 'bond_quote'), ('bond-contract', 'bond_contract')):
        if lane in by_lane:
            bind(by_lane[lane], lane, lane, scope)
    # Index checks share their producer, except when a split announcement job owns the component.
    for root in FREQUENCIES:
        for group in GROUP_NAMES:
            component = f'{root}-{group}'
            producer = by_lane.get(component) or by_lane.get(root)
            if producer:
                bind(producer, component, component, component)
    for lane in (*ROLLING_ANNOUNCEMENT_LANES.values(), 'announcement-audit'):
        if lane in by_lane:
            bind(by_lane[lane], lane, lane, lane)
    for lane, (component, label, _) in SHARED_FUND_TASKS.items():
        root = component.rsplit('-', 1)[0]
        if root not in by_lane or lane not in by_lane:
            continue
        bind(by_lane[lane], lane, lane, lane)
        bind(by_lane[root], lane, component, component)
        clusters.append(dict(id=lane, label=label, members=['dataset:' + lane, 'dataset:' + component]))
        edge('dataset:' + component, 'consumer:funds')

    for lane in by_lane:
        dataset = 'dataset:' + lane
        if lane.endswith(('-nav', '-metadata', '-fees')):
            edge(dataset, 'consumer:funds')
        if lane.endswith('-returns'):
            edge(dataset, 'consumer:returns')
        if 'announcements' in lane or lane in ('calendar', 'announcement-audit') or lane.endswith('-fees'):
            edge(dataset, 'consumer:purchase')
        if lane == 'fund-portfolio':
            edge(dataset, 'consumer:fund-overlap')
        if lane == 'fx-rate':
            edge(dataset, 'consumer:cash')
        if lane in ('abc-bond', 'bond-contract', 'yield-curve'):
            edge(dataset, 'derived:bond-metrics', 'DERIVES')
        if lane in MARKET_INPUTS:
            edge(dataset, 'job:formal-account-refresh')
        if lane != 'valuation':
            edge('job:market-data-retention', dataset, 'MONITORS')
    edge('derived:bond-metrics', 'consumer:bonds')
    edge('derived:bond-metrics', 'job:formal-account-refresh')
    for target in ('consumer:valuation', 'service:daily-snapshot', 'dataset:monthly-snapshot'):
        edge('job:formal-account-refresh', target, 'PRODUCES')
    return dict(hosts=hosts, binding_scopes=bindings, clusters=clusters, extra_links=edges,
                derived=[dict(id='bond-metrics', label='债券收益率与久期')])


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
             for lane in MARKET_INPUTS]
    links.extend(dict(source=source, target=target) for source, target in (
        ('service:fmsa_sync', 'consumer:valuation'), ('service:fmsa_sync', 'service:email_alerts'),
        ('consumer:valuation', 'service:email_alerts'),
        ('consumer:valuation', 'service:daily-snapshot'), ('service:daily-snapshot', 'consumer:history'),
        ('dataset:monthly-snapshot', 'consumer:history'), ('service:daily-snapshot', 'service:backup'),
        ('service:backup', 'consumer:recovery'),
    ))
    return dict(producers=producers, links=links, **_directory(producers))
