"""WU022 cutoff capture, compact publication and DB-only historical integrity."""
import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
import re
from uuid import UUID, uuid4

from pam.calculation.context import digest
from pam.calculation.models import json_text, checked_manifest
from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.scheduler import BatchResult, commit_batch

from .models import (MonthlySnapshot, MonthlySnapshotItem, SCHEMA_VERSION,
    CANONICALIZATION_VERSION, HASH_VERSION)
from .provenance import MODULES, selection, _business_dates

OWNER = 'WU022_SNAPSHOT_CAPTURE'
VERSIONS = dict(schema_version=SCHEMA_VERSION, canonicalization_version=CANONICALIZATION_VERSION,
    hash_algorithm_version=HASH_VERSION)
ITEM_FIELDS = ('item_key', 'item_type', 'status', 'frozen_value', 'unit', 'reason',
    'business_dates', 'provenance', 'metadata')


class CaptureNotEligible(ValueError):
    pass


class SelectionChanged(ValueError):
    pass


@dataclass(frozen=True)
class SnapshotResult:
    snapshot: MonthlySnapshot
    status: str


def period_bounds(period):
    if not isinstance(period, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', period):
        raise ValueError('Canonical YYYY-MM period required.')
    year, month = map(int, period.split('-'))
    end = date(year, month, calendar.monthrange(year, month)[1])
    next_month = end + timedelta(days=1)
    # Model, integrity and restore validation accept formal originals from day 2.
    earliest = datetime(next_month.year, next_month.month, 2, tzinfo=timezone(timedelta(hours=8)))
    return end, earliest.astimezone(timezone.utc)


def register_owners(owners):
    # Compact-only construction has no GC-managed live dependency. The stable
    # owner is explicit; never infer this owner's release from a process timeout.
    def resolve(reference):
        if reference == '__protection_scope__':
            return True
        try:
            row = MonthlySnapshot.objects.filter(pk=UUID(reference)).first()
            return False if row is not None and validate_snapshot_integrity(row, owner_id=row.owner_id) else None
        except (ValueError, TypeError):
            return None
    owners.register(OWNER, resolve)


def item_summary(item):
    return {key: getattr(item, key) for key in ITEM_FIELDS}


def _item(key, kind, status, value=None, *, unit='', reason=None, dates=(), refs=(), metadata=None):
    return dict(item_key=key, item_type=kind, status=status, frozen_value=value, unit=unit,
        reason=reason, business_dates=list(dates), provenance=list(refs), metadata=metadata or {})


def _assessment(a):
    return dict(id=str(a.pk), aggregate_hash=a.aggregate_hash, aggregate_manifest=a.aggregate_manifest,
        investment_risk_status=a.investment_risk_status, data_status=a.data_status, worst_known_risk=a.worst_known_risk,
        coverage=a.coverage, data_evaluation=a.data_evaluation, known_findings=a.known_findings,
        unknown_rules=a.unknown_rules, not_applicable_rules=a.not_applicable_rules, info_items=a.info_items,
        findings=list(a.findings.order_by('rule_id', 'rule_version', 'module', 'scope').values(
            'rule_id', 'rule_version', 'module', 'scope', 'lifecycle', 'status', 'payload', 'input_hash')))


def _prepare(owner_id, period, captured_at, selected):
    end, _ = period_bounds(period)
    strategy, confirmations, accounts = (selected[k] for k in ('strategy', 'confirmations', 'accounts'))
    items, reasons = [], []
    if not strategy:
        reasons.append('CUTOFF_STRATEGY_UNAVAILABLE')
    items.append(_item('strategy', 'STRATEGY', 'BOUND' if strategy else 'MISSING', strategy,
        reason=None if strategy else 'CUTOFF_STRATEGY_UNAVAILABLE'))
    by_module = {c['module']: c for c in confirmations}
    for module in MODULES:
        c = by_module.get(module)
        if c is None:
            reasons.append(module + ':MISSING_EXPLICIT_CONFIRMATION')
        items.append(_item('confirmation:' + module, 'ACCOUNT_CONFIRMATION', 'CONFIRMED' if c else 'MISSING', c,
            reason=None if c else 'MISSING_EXPLICIT_CONFIRMATION', dates=[c['as_of_date']] if c else [],
            refs=[dict(type='account_confirmation', id=c['id'])] if c else []))
    for a in accounts:
        ref = a['reference']
        items.append(_item('account:' + ref['entity_type'] + ':' + ref['id'], 'ACCOUNT_REVISION',
            'ARCHIVED' if a['data'].get('operation') == 'ARCHIVE' else 'CONFIRMED', a,
            dates=[a['data']['as_of_date']], refs=[ref], metadata=dict(confirmed_at=a['confirmed_at'])))
    publication, date_vector, windows = None, [], []
    run, assessment = None, None
    if selected['selected'] is None:
        reasons.append('HISTORICAL_VALUATION_RUN_UNAVAILABLE')
        items.append(_item('publication', 'VALUATION', 'NOT_EVALUATED', reason='HISTORICAL_VALUATION_RUN_UNAVAILABLE'))
    else:
        run, compact, metrics = selected['selected']
        assessment = run.assessment
        date_vector = compact['date_vector']
        full_market = {(l['model'], l['identity']): l['data'] for l in json.loads(run.input_manifest)['market']}
        for leaf in compact['leaves']:
            # Retain canonical digest/provenance summaries, never full normalized
            # input values, time series or raw response bodies.
            original = full_market[(leaf['model'], leaf['identity'])]
            unit_keys = ('currency', 'unit', 'price_basis', 'face_unit', 'quoted_unit', 'base', 'counter')
            unit_metadata = {k: v for data in (original, original.get('payload', {}))
                for k, v in data.items() if k in unit_keys}
            items.append(_item('market:' + leaf['model'] + ':' + leaf['identity'], 'MARKET_EVIDENCE',
                'BOUND', dates=[leaf['business_date']], refs=[dict(type=leaf['model'], id=leaf['identity'])],
                metadata=leaf | dict(unit_metadata=unit_metadata)))
        for i, w in enumerate(compact['windows']):
            identities = set(w['sample_ids']) | set(w['boundary_ids'])
            leaves = sorted((l['identity'], l['digest']) for l in compact['leaves'] if l['identity'] in identities)
            window = {key: w[key] for key in ('source_id', 'semantic_key', 'start', 'end', 'calendar',
                'required_complete', 'calculator', 'adjustment_basis', 'return_basis', 'calendar_version', 'history_complete')}
            window.update(sample_count=len(w['sample_ids']), boundary_ids=w['boundary_ids'], window_input_root=digest(json_text(leaves)))
            windows.append(window)
            items.append(_item('window:' + str(i), 'HISTORY_WINDOW', 'COMPLETE' if w['history_complete'] else 'INCOMPLETE',
                window, dates=[w['start'], w['end']]))
        metric_values = []
        for m in metrics:
            value = dict(metric_key=m.metric_key, value=m.value, unit=m.unit, state=m.state,
                not_evaluated_reason=m.not_evaluated_reason, as_of_date=m.as_of_date.isoformat() if m.as_of_date else None,
                input_dates=m.input_dates, provenance=m.provenance, input_hash=m.input_hash,
                context_hash=m.context_hash, calculator_version=m.calculator_version)
            metric_values.append(value)
            items.append(_item('metric:' + m.metric_key, 'METRIC', m.state, m.value, unit=m.unit,
                reason=m.not_evaluated_reason, dates=[value['as_of_date']] if m.as_of_date else [],
                refs=m.provenance, metadata=dict(input_hash=m.input_hash)))
        publication = dict(run_id=str(run.pk), risk_assessment_id=str(assessment.pk),
            context_hash=run.context_hash, input_hash=run.input_hash, compact_hash=run.compact_hash,
            calculator=dict(name=run.calculator_name, version=run.calculator_version),
            component_versions=compact['component_versions'], rule_versions=compact['rule_versions'],
            valuation_date=run.valuation_date.isoformat(), valuation_at=run.valuation_at.isoformat(),
            valuation_date_vector=date_vector, metrics=metric_values, risk_assessment=_assessment(assessment),
            data_evaluation=assessment.data_evaluation, coverage=assessment.coverage,
            rebalance_assessment=assessment.rebalance)
        items.append(_item('publication', 'VALUATION', 'BOUND', dict(run_id=str(run.pk),
            risk_assessment_id=str(assessment.pk), context_hash=run.context_hash, input_hash=run.input_hash,
            compact_hash=run.compact_hash)))
        items.append(_item('risk', 'RISK_ASSESSMENT', assessment.investment_risk_status,
            publication['risk_assessment']))
        items.append(_item('rebalance', 'REBALANCE', 'ASSESSED', assessment.rebalance))
        items.append(_item('data_evaluation', 'DATA_EVALUATION', assessment.data_status, assessment.data_evaluation))
        if not assessment.coverage.get('complete') or assessment.data_status != 'FRESH':
            reasons.append('HISTORICAL_ASSESSMENT_INCOMPLETE')
    coverage = 'INCOMPLETE' if reasons else 'COMPLETE'
    binding = dict(owner_id=owner_id, period=period, snapshot_kind='INITIAL', period_end=end.isoformat(),
        captured_at=captured_at.isoformat(), strategy=strategy, coverage_status=coverage,
        selection_hash=selected['token'], **VERSIONS)
    payload = json_text(binding | dict(historical_valuation_run='BOUND' if run else 'UNAVAILABLE',
        confirmations=confirmations, accounts=accounts, publication=publication, missing_reasons=reasons,
        data_status=assessment.data_status if assessment else 'MISSING',
        investment_risk_status=assessment.investment_risk_status if assessment else 'NOT_EVALUATED'))
    leaves = [v | dict(leaf_digest=digest(json_text(v))) for v in sorted(items, key=lambda i: i['item_key'])]
    root = digest(json_text([[l['item_key'], l['leaf_digest']] for l in leaves]))
    manifest = json_text(binding | dict(publication=None if not run else {k: publication[k] for k in (
        'run_id', 'risk_assessment_id', 'context_hash', 'input_hash', 'compact_hash', 'calculator',
        'component_versions', 'rule_versions')}, business_date_vector=date_vector, windows=windows,
        coverage=dict(status=coverage, reasons=reasons), leaves=leaves, input_root=root, payload_hash=digest(payload)))
    row = MonthlySnapshot(id=uuid4(), owner_id=owner_id, period=period, period_end=end,
        captured_at=captured_at, strategy_version_id=strategy['id'] if strategy else None,
        strategy_hash=strategy['content_hash'] if strategy else '', valuation_run=run, risk_assessment=assessment,
        coverage_status=coverage, payload=payload, payload_hash=digest(payload), input_manifest=manifest,
        input_root=root, manifest_hash=digest(manifest), selection_hash=selected['token'])
    return row, leaves


def _owned(snapshot, owner_id):
    if isinstance(snapshot, MonthlySnapshot):
        if snapshot.owner_id != owner_id:
            raise MonthlySnapshot.DoesNotExist()
        return snapshot
    return MonthlySnapshot.objects.get(pk=snapshot, owner_id=owner_id)


def validate_snapshot_integrity(snapshot, *, owner_id):
    """Validate only history rows; no join to any old market row/body or current state."""
    row = _owned(snapshot, owner_id)
    checked_manifest(row.payload, row.payload_hash)
    checked_manifest(row.input_manifest, row.manifest_hash)
    p, m = json.loads(row.payload), json.loads(row.input_manifest)
    binding = dict(owner_id=row.owner_id, period=row.period, snapshot_kind=row.snapshot_kind,
        period_end=row.period_end.isoformat(), captured_at=row.captured_at.isoformat(),
        coverage_status=row.coverage_status, selection_hash=row.selection_hash,
        schema_version=row.schema_version, canonicalization_version=row.canonicalization_version,
        hash_algorithm_version=row.hash_algorithm_version)
    if any(binding[k] != p[k] or binding[k] != m[k] for k in binding) or any(m[k] != v for k, v in VERSIONS.items()):
        raise ValueError('SNAPSHOT_VERSION_OR_IDENTITY_MISMATCH')
    end, earliest = period_bounds(row.period)
    if end != row.period_end or row.captured_at < earliest or m['payload_hash'] != row.payload_hash:
        raise ValueError('SNAPSHOT_BOUNDARY_OR_PAYLOAD_MISMATCH')
    strategy = m['strategy']
    if strategy != p['strategy'] or (strategy and (strategy['id'] != str(row.strategy_version_id) or
            strategy['content_hash'] != row.strategy_hash)) or (strategy is None and row.strategy_version_id is not None):
        raise ValueError('SNAPSHOT_STRATEGY_MISMATCH')
    publication = m['publication']
    if publication is None:
        if row.valuation_run_id or row.risk_assessment_id or p['publication'] is not None:
            raise ValueError('SNAPSHOT_PUBLICATION_MISMATCH')
    elif (publication['run_id'] != str(row.valuation_run_id) or
            publication['risk_assessment_id'] != str(row.risk_assessment_id) or
            any(p['publication'][k] != v for k, v in publication.items())):
        raise ValueError('SNAPSHOT_PUBLICATION_MISMATCH')
    leaves = []
    for item in row.items.order_by('item_key'):
        summary = item_summary(item)
        if digest(json_text(summary)) != item.leaf_digest:
            raise ValueError('SNAPSHOT_LEAF_MISMATCH')
        leaves.append(summary | dict(leaf_digest=item.leaf_digest))
    if leaves != m['leaves'] or not leaves:
        raise ValueError('SNAPSHOT_ITEMS_MISMATCH')
    root = digest(json_text([[l['item_key'], l['leaf_digest']] for l in leaves]))
    if root != row.input_root or root != m['input_root']:
        raise ValueError('SNAPSHOT_INPUT_ROOT_MISMATCH')
    by_key = {l['item_key']: l for l in leaves}
    if (by_key['strategy']['frozen_value'] != strategy or m['coverage'] != dict(status=row.coverage_status, reasons=p['missing_reasons']) or
            (row.coverage_status == 'COMPLETE') != (not p['missing_reasons'])):
        raise ValueError('SNAPSHOT_COVERAGE_OR_STRATEGY_LEAF_MISMATCH')
    if strategy:
        cutoff = datetime.combine(end+timedelta(days=1), datetime.min.time(), tzinfo=timezone(timedelta(hours=8)))
        if any(datetime.fromisoformat(strategy[k]) >= cutoff for k in (
                'created_at', 'effective_at', 'activated_at', 'activation_effective_at')):
            raise ValueError('SNAPSHOT_STRATEGY_CUTOFF_MISMATCH')
    confirmations = {c['module']: c for c in p['confirmations']}
    for module in MODULES:
        c = confirmations.get(module)
        if by_key['confirmation:' + module]['frozen_value'] != c or (c and
                (date.fromisoformat(c['as_of_date']) > end or datetime.fromisoformat(c['confirmed_at']) > row.captured_at)):
            raise ValueError('SNAPSHOT_CONFIRMATION_MISMATCH')
    for a in p['accounts']:
        ref = a['reference']
        if by_key['account:' + ref['entity_type'] + ':' + ref['id']]['frozen_value'] != a:
            raise ValueError('SNAPSHOT_ACCOUNT_LEAF_MISMATCH')
    if publication:
        pub = p['publication']
        if by_key['risk']['frozen_value'] != pub['risk_assessment'] or by_key['rebalance']['frozen_value'] != pub['rebalance_assessment']:
            raise ValueError('SNAPSHOT_ASSESSMENT_LEAF_MISMATCH')
        risk = pub['risk_assessment']
        checked_manifest(risk['aggregate_manifest'], risk['aggregate_hash'])
        if (risk['id'] != str(row.risk_assessment_id) or risk['data_status'] != p['data_status'] or
                risk['investment_risk_status'] != p['investment_risk_status'] or risk['coverage'] != pub['coverage'] or
                by_key['data_evaluation']['frozen_value'] != pub['data_evaluation'] or
                m['business_date_vector'] != pub['valuation_date_vector']):
            raise ValueError('SNAPSHOT_RISK_OR_DATE_VECTOR_MISMATCH')
        for metric in pub['metrics']:
            leaf = by_key['metric:' + metric['metric_key']]
            if (leaf['frozen_value'], leaf['unit'], leaf['status'], leaf['reason'], leaf['metadata']['input_hash']) != (
                    metric['value'], metric['unit'], metric['state'], metric['not_evaluated_reason'], metric['input_hash']):
                raise ValueError('SNAPSHOT_METRIC_LEAF_MISMATCH')
            if (metric['context_hash'] != pub['context_hash'] or metric['calculator_version'] != pub['calculator']['version'] or
                    any(d > end for d in _business_dates(metric['input_dates']))):
                raise ValueError('SNAPSHOT_METRIC_BINDING_MISMATCH')
    market = [l['metadata'] for l in leaves if l['item_type'] == 'MARKET_EVIDENCE']
    if any(date.fromisoformat(l['business_date']) > end for l in market) or any(d > end for d in _business_dates(m['business_date_vector'])):
        raise ValueError('SNAPSHOT_MARKET_CUTOFF_MISMATCH')
    for i, w in enumerate(m['windows']):
        if w != by_key['window:' + str(i)]['frozen_value']:
            raise ValueError('SNAPSHOT_WINDOW_LEAF_MISMATCH')
        samples = [l for l in market if l['model'] == 'observation' and l['source_identity']['id'] == w['source_id'] and
            l['semantic_key'] == w['semantic_key'] and w['start'] <= l['business_date'] <= w['end']]
        members = sorted((l['identity'], l['digest']) for l in market if l in samples or l['identity'] in w['boundary_ids'])
        if len(samples) != w['sample_count'] or digest(json_text(members)) != w['window_input_root'] or date.fromisoformat(w['end']) > end:
            raise ValueError('SNAPSHOT_WINDOW_ROOT_MISMATCH')
    return True


def snapshot_checkpoint(row):
    return dict(target_period=row.period, period_end=row.period_end.isoformat(), snapshot_id=str(row.pk),
        snapshot_kind=row.snapshot_kind, coverage_status=row.coverage_status, manifest_hash=row.manifest_hash)


def capture_snapshot(*, owner_id, period, owners, clock=utc_now, run_id=None, job_context=None,
                     formal=False, write_guard=None):
    captured_at = require_utc(clock())
    end, earliest = period_bounds(period)
    if not formal:
        earliest += timedelta(days=4)
    if captured_at < earliest:
        day = 2 if formal else 6
        raise CaptureNotEligible(f'Confirmation window ends on next-month day {day} Asia/Shanghai.')
    for attempt in range(3):
        selected = run_short_write(lambda: selection(owner_id, end, captured_at, run_id))
        existing = MonthlySnapshot.objects.filter(owner_id=owner_id, period=period, snapshot_kind='INITIAL').first()
        if existing:
            validate_snapshot_integrity(existing, owner_id=owner_id)
            row, leaves = existing, None
            status = 'EXISTING' if existing.selection_hash == selected['token'] else 'AMENDMENT_REQUIRED'
        else:
            row, leaves = _prepare(owner_id, period, captured_at, selected)
            status = 'CREATED'
        expected_checkpoint = snapshot_checkpoint(row)
        def write():
            if write_guard is not None:
                write_guard()
            register_owners(owners)
            actual = MonthlySnapshot.objects.filter(owner_id=owner_id, period=period, snapshot_kind='INITIAL').first()
            created = False
            if actual is None:
                if leaves is None or selection(owner_id, end, captured_at, run_id)['token'] != selected['token']:
                    raise SelectionChanged('Historical selection changed before publication.')
                row.save()
                for leaf in leaves:
                    MonthlySnapshotItem.objects.create(snapshot=row, **leaf)
                actual, created = MonthlySnapshot.objects.get(pk=row.pk), True
            validate_snapshot_integrity(actual, owner_id=owner_id)
            # Actual saved rows are the source of truth before commit_batch writes
            # its immutable ledger/checkpoint. Never persist an unverified candidate.
            if snapshot_checkpoint(actual) != expected_checkpoint:
                raise SelectionChanged('Concurrent INITIAL differs from prepared identity.')
            if write_guard is not None:
                write_guard()
            return BatchResult(accepted=int(created), skipped=int(not created))
        try:
            if job_context is None:
                run_short_write(write)
            else:
                key = f'monthly-snapshot:{owner_id}:{period}' if formal else 'monthly-snapshot:' + period
                commit_batch(job_context, key, expected_checkpoint, write)
            actual = MonthlySnapshot.objects.get(pk=row.pk, owner_id=owner_id)
            validate_snapshot_integrity(actual, owner_id=owner_id)
            return SnapshotResult(actual, status)
        except SelectionChanged:
            if attempt == 2:
                raise
    raise AssertionError('Unreachable capture retry')


def snapshot_replay_status(snapshot, *, owner_id):
    row = _owned(snapshot, owner_id)
    validate_snapshot_integrity(row, owner_id=owner_id)
    if row.valuation_run_id is None:
        return 'UNAVAILABLE'
    from pam.calculation.inputs import exact_replay_available
    return 'AVAILABLE' if exact_replay_available(row.valuation_run_id) else 'UNAVAILABLE'
