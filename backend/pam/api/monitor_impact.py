"""Administrator lineage projection. Never load run payloads, configuration or raw diagnostics."""
import csv
import hashlib
import io
import json
import re
from collections import defaultdict, deque
from datetime import datetime

from django.conf import settings
from django.core import signing
from django.http import HttpResponse

from pam.jobs.models import JobRun
from . import monitor_lineage, system
from .common import AssetReadError, envelope_response, single_query
from .monitor_http import admin_get, monitor_response
from .metrics import public_value

SCHEMA = 'system-lineage-v1'
PARAMS = {'root', 'direction', 'hops', 'observed', 'snapshot', 'limit', 'cursor', 'export', 'ids'}
GRADES = {'CONSUMPTION_CONFIRMED': '确认消费', 'RUN_RECEIPT': '运行回执',
          'WINDOW_MATCH': '窗口匹配', 'DECLARED': '目录声明'}
LEVELS = {'DIRECT_FAILURE': '直接故障', 'CONFIRMED_IMPACT': '已确认影响',
          'POTENTIAL_IMPACT': '潜在影响', 'UNKNOWN': '待核验', 'UNAFFECTED': '未受影响'}
TYPES = dict(host='宿主', source='来源', job='任务', dataset='数据集', derived='衍生指标', consumer='使用方', service='服务')
GROUPS = dict(dividend='红利基金', index_nasdaq_sp='纳指与标普', bond='债券与利率', macro='宏观与黄金',
              portfolio_ops='组合估值与运维', fund_nav='基金净值与资料')
LABELS = {'valuation': '账户估值', 'history': '历史报告', 'recovery': '备份恢复', 'daily-snapshot': '日资产快照',
          'backup': '备份', 'monthly-snapshot': '月末快照', 'funds': '基金资料', 'bonds': '债券分析',
          'fund-overlap': '持仓重合分析', 'purchase': '申购计划', 'cash': '固定支出', 'returns': '收益对比'}
FAULTS = {'FAILED', 'PARTIAL', 'DEGRADED', 'STALE', 'failed', 'inactive', 'OVERDUE'}


def _group(key):
    for group, pattern in (
        ('dividend', 'dividend'), ('index_nasdaq_sp', 'nasdaq|sp500'),
        ('bond', 'bond|yield|SOURCE0[56]|UDR015|chinamoney'), ('macro', 'gold|fx-rate|calendar|SGE_|XAU_|:cash'),
        ('portfolio_ops', 'fund-portfolio|fund-overlap|snapshot|valuation|backup|formal-account|retention'),
        ('fund_nav', 'fund|purchase|SOURCE0[124]|eid|announcement|:returns'),
    ):
        if re.search(pattern, key, re.I):
            return group
    return 'portfolio_ops'


def _receipts(jobs):
    ids = [job['run_id'] for job in jobs.values() if job.get('run_id') and job.get('enabled', True)]
    # Bind the single narrow read to the sampled runs, never to a newer "latest".
    runs = JobRun.objects.filter(pk__in=ids).values_list('definition__job_key', 'pk', 'started_at', 'finished_at')
    return {key: (str(pk), start, end) for key, pk, start, end in runs
            if key in jobs and str(pk) == jobs[key].get('run_id')}


def _grade(record, key, receipts):
    if (not record or record.get('enabled') is False or key not in receipts
            or record.get('producer_job_key') not in (None, key)):
        return 'DECLARED'
    pk, start, end = receipts[key]
    if run_id := record.get('evidence_run_id'):
        return 'RUN_RECEIPT' if run_id == pk else 'DECLARED'
    stamp = record.get('observed_at') or record.get('checked_at')
    if stamp and start and end and start <= datetime.fromisoformat(stamp) <= end:
        return 'WINDOW_MATCH'
    return 'DECLARED'


def _root(component):
    if component.startswith('fund-'):
        return re.sub('-(SP500|NASDAQ100|DIVIDEND|GOLD)$', '', component)
    return component


def _formal_signals(health):
    """Only the operational verdict leaves the aggregate health projection."""
    backup = health.get('formal_backup')
    if backup:
        states = {(backup.get(key) or {}).get('status') for key in ('daily', 'restore')}
        status = next((s for s in ('FAILED', 'OVERDUE') if s in states), None)
        yield 'service:backup', status or ('HEALTHY' if states == {'VERIFIED'} else 'PARTIAL')
    business = health.get('formal_business') or {}
    daily = business.get('daily_snapshot') or {}
    if daily.get('reason') in ('SNAPSHOT_SYNC_FAILED', 'DAILY_SNAPSHOT_MISSING'):
        yield 'service:daily-snapshot', 'FAILED'
    elif daily.get('status'):
        yield 'service:daily-snapshot', daily['status']
    for identifier, keys in (
        ('dataset:monthly-snapshot', ('snapshot_missing',)),
        ('derived:bond-metrics', ('bond_duration', 'bond_ytm')),
        ('consumer:purchase', ('purchase_execution',)),
    ):
        if any(business.get(key) for key in keys):
            yield identifier, 'PARTIAL'


def project(health):
    collectors = health['collectors']
    jobs = {j['job_key']: j for j in collectors['jobs']}
    manifest = collectors.get('lineage') or monitor_lineage.lineage(jobs=jobs.values())
    receipts = _receipts(jobs)
    reports = {r['source_id']: r for r in (collectors.get('confirmed_collection') or {}).get('sources', [])}
    checks = {c['lane']: c for row in collectors.get('lanes', []) for c in row.get('source_checks') or [row]}
    producers = {p['lane']: p for p in manifest['producers']}
    bindings = {b['component']: b for b in manifest.get('binding_scopes', [])}
    owners = {member: cluster['id'] for cluster in manifest.get('clusters', []) for member in cluster['members']}
    nodes, edges = {}, {}

    def node(identifier, record=None, label=None, *, abnormal=False, success=None):
        kind, key = identifier.split(':', 1)
        record = record or {}
        status = 'DISABLED' if record.get('enabled') is False else record.get('status') or 'UNKNOWN'
        fault = status != 'DISABLED' and (abnormal or status in FAULTS)
        level = ('DIRECT_FAILURE' if fault else 'UNKNOWN' if status in {'UNKNOWN', 'NEVER_RUN', 'PENDING'}
                 else 'UNAFFECTED')
        nodes[identifier] = dict(entity_id=identifier, entity_type=kind, label=label or LABELS.get(key, key),
                                 raw_status=status, impact_level=level, cluster=_group(owners.get(identifier, identifier)),
                                 last_success=success or record.get('last_success_at'))

    def link(source, target, scope=None, grade='DECLARED', relation=None):
        key = (source, target, scope or '')
        previous = edges.get(key)
        if previous:
            grade = min(previous[0], grade, key=tuple(GRADES).index)
        edges[key] = (grade, relation)

    for key, job in jobs.items():
        node('job:' + key, job)
    for unit, status in (health.get('formal_runtime') or {}).get('units', {}).items():
        node('service:' + unit, dict(status=status))
    for service in collectors.get('sources', []):
        key = service.get('identifier') or service.get('source_id')
        if key in ('fmsa_sync', 'email_alerts'):
            if service.get('terminal_failures') and service.get('status') in ('HEALTHY', 'SUCCEEDED'):
                service = dict(service, status='FAILED')
            node('service:' + key, service)
    channels = collectors.get('channel_groups', {})
    for key in channels.keys() | reports.keys() | {'UDR015_CLOSING_YIELD'}:
        channel = channels.get(key, {})
        fault = next((s.upper() for s in ('failed', 'degraded', 'partial') if channel.get(s)), None)
        record = reports.get(key) or (collectors.get('weighted_yield') if key == 'UDR015_CLOSING_YIELD' else None)
        if not record and channel:
            record = dict(status=fault or ('UNKNOWN' if channel.get('unknown') else 'HEALTHY'))
        node('source:' + key, record, abnormal=bool(fault))

    components = set(checks) | set(bindings)
    components.update(set(producers) - {_root(c) for c in components})
    datasets = defaultdict(list)
    for component in sorted(components):
        check = checks.get(component, {})
        producer = bindings.get(component) or producers.get(component) or producers.get(_root(component), {})
        key = producer.get('job_key') or check.get('producer_job_key')
        if not key:
            continue
        job = jobs.get(key, {})
        branch = _root(component) != component or component in ('gold-announcements', 'dividend-announcements', 'announcement-audit')
        scope = producer.get('scope') or (component if branch else
            {'abc-bond': 'bond_quote', 'bond-contract': 'bond_contract'}.get(component))
        task, dataset = 'job:' + key, 'dataset:' + component
        datasets[_root(component)].append(dataset)
        today = check.get('today') or {}
        unresolved = today.get('unresolved') or {}
        disabled = job.get('enabled') is False or 'DISABLED' in (today.get('status'), today.get('phase'))
        status = check.get('status')
        if today.get('status') == 'NOT_DUE' and not unresolved and status not in FAULTS:
            status = 'NOT_DUE'
        failure = today.get('status') in FAULTS or (bool(unresolved) and unresolved.get('recovery_status') != 'UNKNOWN')
        success = job.get('last_success_at') or (check.get('checked_at') if status in ('CHANGED', 'UNCHANGED') else None)
        node(dataset, dict(enabled=not disabled, status=status), check.get('name') or producer.get('label'),
             abnormal=failure, success=success)
        grade = 'DECLARED' if disabled else _grade(check, key, receipts)
        link(task, dataset, scope, grade)
        sources = producer.get('sources', [])
        for source in sources:
            report = reports.get(source)
            # A channel-wide receipt cannot witness every component of a shared job.
            if report and (not branch or key in monitor_lineage.ANNOUNCEMENT_GROUP_JOBS
                           or key in monitor_lineage.ROLLING_ANNOUNCEMENT_JOBS):
                evidence = _grade(report, key, receipts)
            else:
                evidence = grade if len(sources) == 1 and check.get('producer_job_key') == key else 'DECLARED'
            if report and report.get('enabled') is False:
                evidence = 'DECLARED'
            link('source:' + source, task, scope, 'DECLARED' if disabled else evidence)
        if component in ('abc-bond', 'bond-contract', 'yield-curve'):
            link(dataset, 'consumer:bonds')
        if component == 'valuation' or _root(component).endswith('-nav'):
            link(dataset, 'consumer:valuation')
        if component == 'announcement-audit':
            link(dataset, 'consumer:purchase')

    for host in manifest.get('hosts', []):
        for source in host['sources']:
            link('host:' + host['id'], 'source:' + source)
    for item in manifest.get('derived', []):
        node('derived:' + item['id'], label=item['label'])
    for identifier, status in _formal_signals(health):
        node(identifier, dict(status=status), nodes.get(identifier, {}).get('label'))

    def endpoints(identifier):
        if identifier.startswith('dataset:') and identifier != 'dataset:monthly-snapshot':
            return datasets.get(identifier[8:], [identifier] if identifier in nodes else [])
        return [identifier]

    for edge in [*manifest['links'], *manifest.get('extra_links', [])]:
        for source in endpoints(edge['source']):
            for target in endpoints(edge['target']):
                link(source, target, edge.get('scope'), edge.get('evidence', 'DECLARED'), edge.get('relation'))
    for source, target, _ in edges:
        for identifier in (source, target):
            if identifier not in nodes:
                node(identifier)
    return nodes, sorted((*key, *value) for key, value in edges.items())


def _neighbors(index, current, incoming):
    for neighbor, scope, grade, relation in index[current]:
        if incoming and incoming != scope:
            continue
        yield neighbor, scope if neighbor.startswith('job:') else '', grade, relation


def _propagate(nodes, forward):
    queue = deque((key, '', True) for key, node in nodes.items() if node['impact_level'] == 'DIRECT_FAILURE')
    visited = {}
    while queue:
        current, scope, confirmed = queue.popleft()
        state = (current, scope)
        if state in visited and (visited[state] or not confirmed):
            continue
        visited[state] = confirmed
        for target, binding, grade, relation in _neighbors(forward, current, scope):
            row = nodes[target]
            status = row['raw_status']
            if (relation == 'MONITORS' or row['impact_level'] == 'DIRECT_FAILURE'
                    or status in {'DISABLED', 'NOT_DUE', 'SKIPPED'}
                    or row['entity_type'] == 'dataset' and status in {'CHANGED', 'UNCHANGED', 'HEALTHY', 'SUCCEEDED'}):
                continue
            certain = confirmed and grade == 'CONSUMPTION_CONFIRMED'
            if row['impact_level'] != 'CONFIRMED_IMPACT':
                row['impact_level'] = 'CONFIRMED_IMPACT' if certain else 'POTENTIAL_IMPACT'
            queue.append((target, binding, certain))


def impact_rows(nodes, edges, root, direction, hops, observed):
    forward, reverse = defaultdict(list), defaultdict(list)
    for source, target, scope, grade, relation in edges:
        forward[source].append((target, scope, grade, relation))
        reverse[target].append((source, scope, grade, relation))
    # Impact always uses the full graph, even for a one-hop or observed-only view.
    _propagate(nodes, forward)
    path = {root: (0, '当前')}
    grades = defaultdict(set)
    for side, label, index in [('upstream', '上游', reverse), ('downstream', '下游', forward)]:
        if direction not in ('both', side):
            continue
        seen = set()
        queue = deque([(root, '', 0)])
        while queue:
            current, scope, depth = queue.popleft()
            if depth == hops:
                continue
            for target, binding, grade, _ in _neighbors(index, current, scope):
                if target == root or observed and grade not in ('RUN_RECEIPT', 'CONSUMPTION_CONFIRMED'):
                    continue
                grades[target].add(grade)
                if (target, binding) in seen:
                    continue
                seen.add((target, binding))
                if target not in path or path[target][0] > depth + 1:
                    path[target] = depth + 1, label
                queue.append((target, binding, depth + 1))
    reasons = dict(DIRECT_FAILURE='节点状态或当日检查异常', CONFIRMED_IMPACT='存在连续的确认消费证据',
                   POTENTIAL_IMPACT='上游异常，缺少完整消费证据', UNKNOWN='缺少可判定的状态记录',
                   UNAFFECTED='未发现传播至此的故障')
    return [dict(nodes[key], direction=path[key][1], hop_distance=path[key][0],
                 reason=reasons[nodes[key]['impact_level']],
                 evidence_grade=sorted(grades[key], key=tuple(GRADES).index))
            for key in sorted(path, key=lambda k: (path[k][0], k))]


def build(query, account):
    direction, hops = query.get('direction', 'both'), query.get('hops', 'full')
    observed, size = query.get('observed', '0'), query.get('limit', '100')
    export = query.get('export') == 'csv'
    if (direction not in ('both', 'upstream', 'downstream') or hops not in ('1', '2', '3', 'full')
            or observed not in ('0', '1') or not re.fullmatch('[1-9][0-9]?|100', size)
            or not export and ('export' in query or 'ids' in query) or export and 'cursor' in query):
        raise AssetReadError('INVALID_REQUEST')
    if settings.ENVIRONMENT == 'formal':
        health, _ = system._read_cached_formal_health(refresh=False)
        if not health['collectors'].get('lineage'):
            raise AssetReadError('NOT_FOUND', 404)
    else:
        with system.operational_read():
            health = public_value(system._health(None))
    with system.operational_read():
        nodes, edges = project(health)
    snapshot = hashlib.sha256(json.dumps([nodes, edges], sort_keys=True).encode()).hexdigest()
    if query.get('snapshot', snapshot) != snapshot:
        raise AssetReadError('SNAPSHOT_EXPIRED', 409)
    root = query.get('root', min(nodes))
    if root not in nodes:
        raise AssetReadError('INVALID_REQUEST')
    signer = signing.Signer(salt=f'{SCHEMA}:{account}:{root}:{direction}:{hops}:{observed}')
    offset = 0
    if 'cursor' in query:
        try:
            if len(query['cursor']) > 160:
                raise ValueError
            previous, position = signer.unsign(query['cursor']).split('.')
            offset = int(position)
        except (ValueError, signing.BadSignature):
            raise AssetReadError('INVALID_REQUEST') from None
        if previous != snapshot:
            raise AssetReadError('SNAPSHOT_EXPIRED', 409)
    rows = impact_rows(nodes, edges, root, direction, None if hops == 'full' else int(hops), observed == '1')
    if export and 'ids' in query:
        ids = query['ids'].split(',')
        selected = {row['entity_id']: row for row in rows}
        if len(ids) != len(set(ids)) or not selected.keys() >= set(ids):
            raise AssetReadError('INVALID_REQUEST')
        rows = [selected[key] for key in ids]
    end = len(rows) if export else offset + int(size)
    return dict(snapshot=snapshot, root=root, total=len(rows), rows=rows[offset:end],
                next_cursor=signer.sign(f'{snapshot}.{end}') if end < len(rows) else None)


def _cell(value):
    text = str(value)
    return "'" + text if re.match(r'^\s*[=+\-@\t\r\n]', text) else text


def serialize_csv(data):
    output = io.StringIO(newline='')
    output.write('\ufeff')
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow(['root', 'direction', 'hop_distance', 'entity_id', 'entity_type', 'label', 'raw_status',
                     'impact_level', 'evidence_grade', 'last_success', 'reason', 'cluster'])
    for row in data['rows']:
        badges = ' / '.join(GRADES[g] for g in row['evidence_grade']) or '当前焦点'
        writer.writerow(map(_cell, [data['root'], row['direction'], row['hop_distance'], row['entity_id'],
                                    TYPES[row['entity_type']], row['label'], row['raw_status'], LEVELS[row['impact_level']],
                                    badges, row['last_success'] or '', row['reason'], GROUPS[row['cluster']]]))
    return output.getvalue()


@admin_get
def lineage(request):
    query = single_query(request, PARAMS)
    data = build(query, request.user.pk)
    if query.get('export') == 'csv':
        response = HttpResponse(serialize_csv(data), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="lineage-impact.csv"'
        return monitor_response(request, response, data, SCHEMA + ':csv')
    return monitor_response(request, envelope_response(request, data, SCHEMA), data, SCHEMA)
