"""History HTTP boundary; immutable domain services remain the sole history authority."""
from dataclasses import asdict
from functools import wraps
import json
import re

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect

from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceBusy, PersistenceError
from pam.core.idempotency import IdempotencyConflict, IntegrityFailure
from pam.core.transactions import read_transaction
from pam.history.amendments import AmendmentConflict
from pam.history.models import MonthlySnapshot, HistoricalReport
from pam.history.views import HistoryView

HISTORY_READ_SCHEMA_VERSION = 'history-read-v1'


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
                    response = error(request, 'METHOD_NOT_ALLOWED', 'Method not allowed.', 405)
                    response['Allow'] = method
                    return response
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
    result = JsonResponse(dict(data=data, schema_version=HISTORY_READ_SCHEMA_VERSION,
        request_id=request.request_id, **extra), status=status)
    result['Cache-Control'] = 'no-store'
    return result


def query(request, *, detail=False):
    limits = (('amendment_limit', 50, 1, 100), ('amendment_offset', 0, 0, 2**63-1)) if detail else (
        ('limit', 50, 1, 100), ('offset', 0, 0, 2**63-1))
    allowed = {k for k, *_ in limits} | ({'mode', 'review'} if detail else set())
    if any(k not in allowed or len(request.GET.getlist(k)) != 1 for k in request.GET):
        raise HistoryAPIError()
    result = {}
    for key, default, minimum, maximum in limits:
        v = request.GET.get(key, str(default))
        if not re.fullmatch('[0-9]{1,19}', v) or not minimum <= int(v) <= maximum:
            raise HistoryAPIError()
        result[key] = int(v)
    if detail:
        mode = request.GET.get('mode', 'CURRENT_CORRECTED_VIEW')
        if mode not in ('ORIGINAL', 'CURRENT_CORRECTED_VIEW'):
            raise HistoryAPIError()
        if request.GET.get('review', '0') not in ('0', '1'):
            raise HistoryAPIError()
        result['review'] = request.GET.get('review') == '1'
        result['mode'] = mode
    return result


def owned(kind, identity, owner_id):
    model = MonthlySnapshot if kind == 'SNAPSHOT' else HistoricalReport
    return model.objects.get(pk=identity, owner_id=owner_id)


def original_metadata(row, kind):
    payload, manifest = json.loads(row.payload), json.loads(row.input_manifest)
    shared = dict(coverage_status=row.coverage_status, manifest_hash=row.manifest_hash,
        original_hash=row.payload_hash,
        strategy_bindings=({row.period: payload['strategy']} if kind == 'SNAPSHOT' else payload['strategy_bindings_by_period']))
    if kind == 'SNAPSHOT':
        return shared | dict(period=row.period, period_end=row.period_end.isoformat(),
            captured_at=row.captured_at.isoformat(), business_dates=manifest['business_date_vector'])
    return shared | dict(report_kind=row.report_kind, report_start_period=row.report_start_period,
        report_end_period=row.report_end_period, created_at=row.created_at.isoformat(),
        business_dates=manifest['date_vectors'])


def read_view(kind, identity, owner_id, **kwargs):
    # No runtime supplies a proven controlled BodyStore here. The domain honestly
    # reports UNAVAILABLE when exact replay/evidence files cannot be proved present.
    view = HistoryView(owner_id=owner_id)
    return (view.snapshot if kind == 'SNAPSHOT' else view.report)(identity, **kwargs)


@endpoint('GET')
def history_list(request):
    q = query(request)
    with read_transaction():
        rows = [('SNAPSHOT', r, r.period) for r in MonthlySnapshot.objects.filter(owner=request.user)]
        rows += [('REPORT', r, r.report_end_period) for r in HistoricalReport.objects.filter(owner=request.user)]
        rows.sort(key=lambda v: (-int(v[2].replace('-', '')), v[0], str(v[1].pk)))
        result = []
        for kind, row, _ in rows[q['offset']:q['offset']+q['limit']]:
            view = read_view(kind, row.pk, request.user.pk)
            result.append(original_metadata(row, kind) | dict(artifact_kind=kind, artifact_id=str(row.pk),
                amendment_count=len(view.amendment_chain), has_corrections=bool(view.amendment_chain),
                integrity_status=view.integrity_status))
        return response(request, result, pagination=q | dict(count=len(rows)))


def detail(request, identity, kind):
    q = query(request, detail=True)
    with read_transaction():
        row = owned(kind, identity, request.user.pk)
        view = read_view(kind, identity, request.user.pk, mode=q['mode'])
        data = asdict(view)
        data['effective'] = data.pop('payload')
        meta = original_metadata(row, kind)
        data['original'] = meta | dict(artifact_kind=kind, artifact_id=str(row.pk), payload=json.loads(row.payload))
        data.update(meta)
        if q['review'] and view.integrity_status == 'VALID':
            from pam.history.period_review import period_review
            data['period_review'] = period_review(row, data['effective'], request.user.pk)
        data['integrity_reason'] = None if view.integrity_status == 'VALID' else 'HISTORY_ARTIFACT_INVALID'
        data['amendment_pagination'] = dict(limit=q['amendment_limit'], offset=q['amendment_offset'],
            count=len(data['amendment_chain']))
        data['amendment_chain'] = data['amendment_chain'][q['amendment_offset']:q['amendment_offset']+q['amendment_limit']]
        return response(request, data)


@endpoint('GET')
def snapshot_detail(request, id):
    return detail(request, id, 'SNAPSHOT')


@endpoint('GET')
def report_detail(request, id):
    return detail(request, id, 'REPORT')
