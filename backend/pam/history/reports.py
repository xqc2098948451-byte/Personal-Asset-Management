"""Reports consume published monthly originals only. No current state selection."""
from dataclasses import dataclass
import json

from pam.calculation.context import digest
from pam.calculation.models import json_text, checked_manifest
from pam.core.transactions import run_short_write
from pam.core.values import utc_now, require_utc

from .models import HistoricalReport, HistoricalReportItem, MonthlySnapshot
from .snapshots import period_bounds, validate_snapshot_integrity

VERSIONS = dict(schema_version='wu023-report-v1', canonicalization_version='sorted-ascii-json-v1',
    hash_algorithm_version='sha256-v1')
ATTRIBUTION = 'NO_INVESTMENT_RETURN_ATTRIBUTION'


@dataclass(frozen=True)
class ReportResult:
    report: HistoricalReport
    status: str


def expected_periods(report_kind, start, end):
    period_bounds(start)
    period_bounds(end)
    counts = {'SEMIANNUAL': 6, 'ANNUAL': 12}
    count = counts.get(report_kind)
    y, m = map(int, start.split('-'))
    first = y * 12 + m - 1
    ey, em = map(int, end.split('-'))
    if count is None or ey * 12 + em - first != count:
        raise ValueError('REPORT_REQUIRES_EXACT_CONSECUTIVE_MONTHS')
    return [f'{n // 12:04d}-{n % 12 + 1:02d}' for n in range(first, first + count)]


def monthly_content(snapshot, *, owner_id, payload=None, amendment_id=None, amendment_hash=None):
    validate_snapshot_integrity(snapshot, owner_id=owner_id)
    m = json.loads(snapshot.input_manifest)
    p = json.loads(snapshot.payload) if payload is None else payload
    return dict(period=snapshot.period, snapshot_id=str(snapshot.pk),
        snapshot_manifest_hash=snapshot.manifest_hash, snapshot_payload_hash=snapshot.payload_hash,
        snapshot_input_root=snapshot.input_root, snapshot_coverage_status=p['coverage_status'],
        strategy=p['strategy'], versions={k: m[k] for k in VERSIONS},
        publication_versions=m['publication'], date_vector=m['business_date_vector'],
        provenance=[l['metadata'] for l in m['leaves'] if l['item_type'] == 'MARKET_EVIDENCE'],
        canonical_leaf_digests=[[l['item_key'], l['leaf_digest']] for l in m['leaves']],
        history_windows=m['windows'],
        frozen_payload=p, snapshot_amendment_id=amendment_id, snapshot_amendment_hash=amendment_hash)


def compose_report(kind, start, end, contents):
    periods = expected_periods(kind, start, end)
    if set(contents) - set(periods):
        raise ValueError('REPORT_PERIOD_MISMATCH')
    missing = [p for p in periods if p not in contents]
    incomplete = [p for p in periods if p in contents and contents[p]['snapshot_coverage_status'] != 'COMPLETE']
    coverage = 'INCOMPLETE' if missing or incomplete else 'COMPLETE'
    reasons = (['MISSING_MONTHS'] if missing else []) + (['INCOMPLETE_SNAPSHOTS'] if incomplete else [])
    leaves = [dict(period=p, digest=digest(json_text(contents[p]))) for p in periods if p in contents]
    root = digest(json_text(leaves))
    payload = dict(report_kind=kind, report_start_period=start, report_end_period=end,
        expected_periods=periods, expected_snapshot_count=len(periods), present_snapshot_count=len(contents),
        missing_periods=missing, incomplete_snapshot_periods=incomplete, coverage_status=coverage,
        reasons=reasons, attribution=ATTRIBUTION, periods=contents,
        strategy_bindings_by_period={p: contents[p]['strategy'] for p in periods if p in contents},
        **VERSIONS)
    manifest = {k: payload[k] for k in payload if k != 'periods'}
    manifest.update(present_snapshots=[dict(period=p, snapshot_id=contents[p]['snapshot_id'],
        manifest_hash=contents[p]['snapshot_manifest_hash'], payload_hash=contents[p]['snapshot_payload_hash'],
        input_root=contents[p]['snapshot_input_root'], amendment_id=contents[p]['snapshot_amendment_id'],
        amendment_hash=contents[p]['snapshot_amendment_hash']) for p in periods if p in contents],
        versions_by_period={p: contents[p]['publication_versions'] for p in periods if p in contents},
        date_vectors={p: contents[p]['date_vector'] for p in periods if p in contents},
        provenance_by_period={p: contents[p].get('provenance', []) for p in periods if p in contents},
        window_summaries={p: contents[p].get('history_windows', []) for p in periods if p in contents},
        canonical_leaves=leaves, input_root=root)
    return payload, manifest


def _selection(owner_id, periods):
    return {s.period: monthly_content(s, owner_id=owner_id) for s in MonthlySnapshot.objects.filter(
        owner_id=owner_id, period__in=periods, snapshot_kind='INITIAL').order_by('period')}


def publish_report(*, owner_id, report_kind, report_start_period, report_end_period, clock=utc_now,
                   write_guard=None):
    periods = expected_periods(report_kind, report_start_period, report_end_period)
    created_at = require_utc(clock())
    identity = dict(owner_id=owner_id, report_kind=report_kind,
        report_start_period=report_start_period, report_end_period=report_end_period, report_version='INITIAL')
    # Only immutable history is read in this bounded DB writer transaction. This
    # also fences newly arriving monthly originals against report idempotency.
    def write():
        if write_guard is not None:
            write_guard()
        content = _selection(owner_id, periods)
        p, m = compose_report(report_kind, report_start_period, report_end_period, content)
        selection_hash = digest(json_text(m['present_snapshots']))
        existing = HistoricalReport.objects.filter(**identity).first()
        if existing:
            validate_report_integrity(existing, owner_id=owner_id)
            return ReportResult(existing, 'EXISTING' if selection_hash == existing.selection_hash
                else 'REPORT_AMENDMENT_REQUIRED')
        binding = identity | dict(created_at=created_at.isoformat(), selection_hash=selection_hash)
        payload = json_text(p | binding)
        manifest = json_text(m | binding | dict(payload_hash=digest(payload)))
        row = HistoricalReport.objects.create(**identity, created_at=created_at, coverage_status=p['coverage_status'],
            payload=payload, payload_hash=digest(payload), input_manifest=manifest, input_root=m['input_root'],
            manifest_hash=digest(manifest), selection_hash=selection_hash)
        for period, summary in content.items():
            HistoricalReportItem.objects.create(report=row, period=period, snapshot_id=summary['snapshot_id'],
                summary=summary, leaf_digest=digest(json_text(summary)))
        validate_report_integrity(row, owner_id=owner_id)
        if write_guard is not None:
            write_guard()
        return ReportResult(row, 'CREATED')
    return run_short_write(write)


def owned_report(report, owner_id):
    if isinstance(report, HistoricalReport):
        if report.owner_id != owner_id:
            raise HistoricalReport.DoesNotExist()
        return report
    return HistoricalReport.objects.get(pk=report, owner_id=owner_id)


def validate_report_integrity(report, *, owner_id):
    row = owned_report(report, owner_id)
    checked_manifest(row.payload, row.payload_hash)
    checked_manifest(row.input_manifest, row.manifest_hash)
    p, m = json.loads(row.payload), json.loads(row.input_manifest)
    contents = {}
    for item in row.items.select_related('snapshot').order_by('period'):
        summary = monthly_content(item.snapshot, owner_id=owner_id)
        if (item.period != item.snapshot.period or item.summary != summary or
                item.leaf_digest != digest(json_text(summary))):
            raise ValueError('REPORT_ITEM_MISMATCH')
        contents[item.period] = summary
    expected_p, expected_m = compose_report(row.report_kind, row.report_start_period, row.report_end_period, contents)
    binding = dict(owner_id=row.owner_id, report_kind=row.report_kind, report_start_period=row.report_start_period,
        report_end_period=row.report_end_period, report_version=row.report_version,
        created_at=row.created_at.isoformat(), selection_hash=row.selection_hash)
    if (row.report_version != 'INITIAL' or p != expected_p | binding or
            m != expected_m | binding | dict(payload_hash=row.payload_hash) or
            row.selection_hash != digest(json_text(expected_m['present_snapshots'])) or
            row.coverage_status != expected_p['coverage_status'] or row.input_root != expected_m['input_root'] or
            any(getattr(row, k) != v for k, v in VERSIONS.items())):
        raise ValueError('REPORT_COMPACT_INTEGRITY_MISMATCH')
    return True
