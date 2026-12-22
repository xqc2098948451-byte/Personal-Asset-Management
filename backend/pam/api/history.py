"""History HTTP boundary; immutable domain services remain the sole history authority."""
from collections import defaultdict
from functools import wraps
from hashlib import sha256
import json

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import DatabaseError
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.gzip import gzip_page

from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceBusy, PersistenceError
from pam.core.idempotency import IdempotencyConflict, IntegrityFailure
from pam.core.transactions import read_transaction
from pam.history.amendments import AmendmentConflict, effective_artifact
from pam.history.daily_assets import period_daily_series
from pam.history.models import MonthlySnapshot, HistoricalReport, SnapshotAmendment, ReportAmendment
from pam.history.views import HistoryView
from .common import (AssetReadError, PAGINATION_PARAMETERS, envelope_response, method_not_allowed,
    page, queryset_page, pagination_query, single_query)
from .metrics import public_value
from .read_cache import ReadCache

HISTORY_READ_SCHEMA_VERSION = 'history-read-v1'
TREND_METRICS = {
    'allocation.personal_total', 'allocation.equity', 'allocation.bond', 'allocation.gold',
    'allocation.cash_total', 'allocation.active_cash', 'cashflow.balance', 'finance.net_assets',
}
_verified_cache = ReadCache(max_entries=12)
_summary_cache = ReadCache(max_entries=128)
_review_cache = ReadCache(max_entries=32)
_CHAIN_FIELDS = ('pk', 'previous_amendment_id', 'correction_run_id', 'manifest_hash', 'corrected_payload_hash')


class HistoryAPIError(Exception):
    def __init__(self, code='INVALID_REQUEST', status=400):
        self.code, self.status = code, status


def endpoint(method):
    def decorate(view):
        @csrf_protect
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            try:
                if not request.user.is_authenticated:
                    raise HistoryAPIError('AUTH_REQUIRED', 403)
                if not is_owner(request.user):
                    raise HistoryAPIError('OWNER_REQUIRED', 403)
                if request.method != method:
                    return method_not_allowed(request, method)
                return view(request, *args, **kwargs)
            except HistoryAPIError as exc:
                return error(request, exc.code, 'History request rejected.', exc.status)
            except PermissionDenied:
                return error(request, 'OWNER_REQUIRED', 'Account access required.', 403)
            except IdempotencyConflict:
                return error(request, 'IDEMPOTENCY_CONFLICT', 'Idempotency key already consumed.', 409)
            except AmendmentConflict:
                return error(request, 'AMENDMENT_CHAIN_CONFLICT', 'History base changed.', 409)
            except IntegrityFailure:
                return error(request, 'INTEGRITY_FAILURE', 'History result integrity failed.', 503)
            except PersistenceBusy:
                return error(request, 'PERSISTENCE_BUSY', 'History storage temporarily busy.', 503)
            except ObjectDoesNotExist:
                return error(request, 'NOT_FOUND', 'History artifact not found.', 404)
            except (DatabaseError, ValidationError, PersistenceError, ValueError, TypeError, KeyError, OverflowError):
                return error(request, 'HISTORY_UNAVAILABLE', 'History temporarily unavailable.', 503)
        return wrapped
    return decorate


def response(request, data, *, status=200, **extra):
    return envelope_response(request, data, HISTORY_READ_SCHEMA_VERSION, status=status, **extra)


def query(request, *, detail=False):
    prefix = 'amendment_' if detail else ''
    pagination_keys = tuple(prefix + key for key, *_ in PAGINATION_PARAMETERS)
    allowed = set(pagination_keys)
    if detail:
        allowed.update(('mode', 'review'))
    else:
        allowed.add('category')
    try:
        values = single_query(request, allowed)
        result = pagination_query(values, prefix=prefix)
    except AssetReadError:
        raise HistoryAPIError() from None
    if detail:
        mode = values.get('mode', 'CURRENT_CORRECTED_VIEW')
        if mode not in ('ORIGINAL', 'CURRENT_CORRECTED_VIEW'):
            raise HistoryAPIError()
        if values.get('review', '0') not in ('0', '1'):
            raise HistoryAPIError()
        result['review'] = values.get('review') == '1'
        result['mode'] = mode
    elif 'category' in values:
        if values['category'] not in ('SNAPSHOT', 'SEMI_ANNUAL', 'ANNUAL'):
            raise HistoryAPIError()
        result['category'] = values['category']
    return result


def owned(kind, identity, owner_id):
    model = MonthlySnapshot if kind == 'SNAPSHOT' else HistoricalReport
    return model.objects.get(pk=identity, owner_id=owner_id)


def original_metadata(row, kind, payload):
    manifest = json.loads(row.input_manifest)
    shared = dict(coverage_status=row.coverage_status, manifest_hash=row.manifest_hash,
        original_hash=row.payload_hash,
        strategy_bindings=({row.period: payload['strategy']} if kind == 'SNAPSHOT' else payload['strategy_bindings_by_period']))
    if kind == 'SNAPSHOT':
        return shared | dict(period=row.period, period_end=row.period_end.isoformat(),
            captured_at=row.captured_at.isoformat(), business_dates=manifest['business_date_vector'])
    return shared | dict(report_kind=row.report_kind, report_start_period=row.report_start_period,
        report_end_period=row.report_end_period, created_at=row.created_at.isoformat(),
        business_dates=manifest['date_vectors'])


def list_summary(payload, kind):
    closing = payload or {}
    if payload is not None and kind == 'REPORT':
        closing = payload['periods'].get(payload['report_end_period'], {}).get('frozen_payload', {})
    publication = closing.get('publication') or {}
    values = {
        metric['metric_key']: public_value(metric['value']) if metric['state'] == 'EVALUATED' else None
        for metric in publication.get('metrics', ()) if metric['metric_key'] in TREND_METRICS
    }
    return dict(valuation_date=publication.get('valuation_date'), personal_total=values.get('allocation.personal_total'),
        trend_metrics=values, data_status=closing.get('data_status'),
        investment_risk_status=closing.get('investment_risk_status'), missing_reasons=closing.get('missing_reasons', []))


def immutable_key(row):
    return (row.pk, row.payload_hash, row.manifest_hash,
        sha256(row.payload.encode()).digest(), sha256(row.input_manifest.encode()).digest(), row.input_root)


def artifact_key(row, kind, chain=None):
    # Original mode also shows amendment counts and validates the full chain.
    if chain is None:
        chain = row.amendments.order_by('pk').values_list(*_CHAIN_FIELDS)
    return (row.owner_id, kind, immutable_key(row), tuple(chain))


def verified_artifact(key, kind, identity, owner_id):
    return _verified_cache.get_or_build(key,
        lambda: effective_artifact(kind, identity, owner_id, include_chain=True))


def list_row(row, kind, key):
    try:
        _, _, _, chain = verified_artifact(key, kind, row.pk, row.owner_id)
        integrity = 'VALID'
    except (ValueError, KeyError, TypeError, ValidationError, ObjectDoesNotExist):
        chain, integrity = [], 'INVALID'
    original = json.loads(row.payload)
    return original_metadata(row, kind, original) | list_summary(original if integrity == 'VALID' else None, kind) | dict(
        artifact_kind=kind, artifact_id=str(row.pk), amendment_count=len(chain), has_corrections=bool(chain),
        integrity_status=integrity)


def read_view(kind, identity, owner_id, key, **kwargs):
    # No runtime supplies a proven controlled BodyStore here. The domain honestly
    # reports UNAVAILABLE when exact replay/evidence files cannot be proved present.
    def resolve(kind, identity, owner_id, *, include_chain):
        return verified_artifact(key, kind, identity, owner_id)

    view = HistoryView(owner_id=owner_id, resolve_artifact=resolve)
    return (view.snapshot if kind == 'SNAPSHOT' else view.report)(identity, **kwargs)


@endpoint('GET')
def history_list(request):
    q = query(request)
    with read_transaction():
        snapshots = MonthlySnapshot.objects.filter(owner=request.user)
        category = q.pop('category', None)
        if category == 'SNAPSHOT':
            monthly, pagination = queryset_page(snapshots.order_by('-period', 'pk'), q)
            selected = [('SNAPSHOT', row.pk, row.period) for row in monthly]
            artifacts = {'SNAPSHOT': {row.pk: row for row in monthly}}
        else:
            reports = HistoricalReport.objects.filter(owner=request.user)
            if category:
                snapshots = snapshots.none()
                reports = reports.filter(report_kind=category.replace('_', ''))
            rows = [('SNAPSHOT', pk, period) for pk, period in snapshots.values_list('pk', 'period')]
            rows += [('REPORT', pk, period) for pk, period in reports.values_list('pk', 'report_end_period')]
            rows.sort(key=lambda v: (-int(v[2].replace('-', '')), v[0], str(v[1])))
            selected, pagination = page(rows, q)
            artifacts = {
                kind: queryset.in_bulk([pk for row_kind, pk, _ in selected if row_kind == kind])
                for kind, queryset in [('SNAPSHOT', snapshots), ('REPORT', reports)]
            }
        chains = defaultdict(list)
        for kind, model, field in [('SNAPSHOT', SnapshotAmendment, 'original_snapshot_id'),
                                  ('REPORT', ReportAmendment, 'original_report_id')]:
            if not artifacts.get(kind):
                continue
            for pk, *binding in model.objects.filter(**{field + '__in': artifacts[kind]}).order_by('pk').values_list(
                    field, *_CHAIN_FIELDS):
                chains[kind, pk].append(tuple(binding))
        result = []
        for kind, pk, _ in selected:
            row = artifacts[kind][pk]
            key = artifact_key(row, kind, chains[kind, pk])
            result.append(_summary_cache.get_or_build(key, lambda: list_row(row, kind, key),
                cacheable=lambda item: item['integrity_status'] == 'VALID'))
        return response(request, result, pagination=pagination)


@gzip_page
def review_response(request, data):
    return response(request, data)


def detail(request, identity, kind):
    q = query(request, detail=True)
    with read_transaction():
        row = owned(kind, identity, request.user.pk)
        key = artifact_key(row, kind)
        view = read_view(kind, identity, request.user.pk, key, mode=q['mode'])
        data = vars(view).copy()
        data['effective'] = data.pop('payload')
        same_payload = q['mode'] == 'ORIGINAL' and view.integrity_status == 'VALID'
        payload = view.payload if same_payload else json.loads(row.payload)
        meta = original_metadata(row, kind, payload)
        data['original'] = meta | dict(artifact_kind=kind, artifact_id=str(row.pk), payload=payload)
        data.update(meta)
        if q['review'] and view.integrity_status == 'VALID':
            from pam.history.period_review import opening_snapshot, period_review, review_periods
            start, end = review_periods(data['effective'])
            prior = opening_snapshot(row, start, row.owner_id)
            review_key = (key, view.effective_hash, immutable_key(prior) if prior else None)
            data['period_review'] = _review_cache.get_or_build(review_key,
                lambda: period_review(row, data['effective'], row.owner_id, prior=prior))
            data['period_review']['daily_series'] = public_value(period_daily_series(row.owner_id, start, end))
            if same_payload:
                data['original'].update(payload=None, payload_matches_effective=True)
        data['integrity_reason'] = None if view.integrity_status == 'VALID' else 'HISTORY_ARTIFACT_INVALID'
        data['amendment_chain'], data['amendment_pagination'] = page(data['amendment_chain'], q, prefix='amendment_')
    return (review_response if q['review'] else response)(request, data)


@endpoint('GET')
def snapshot_detail(request, id):
    return detail(request, id, 'SNAPSHOT')


@endpoint('GET')
def report_detail(request, id):
    return detail(request, id, 'REPORT')
