"""Administrator review of exact purchase-monitor documents."""

from datetime import date
from decimal import Decimal
import json
import re

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import DatabaseError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect

from pam.authentication import managed_accounts
from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceError
from pam.core.security_audit import audit_event
from pam.core.transactions import run_short_write
from pam.jobs.models import SystemSetting
from pam.market.models import PurchaseNoticeOverride
from pam.market.purchase_monitor_collection import CHECK_PREFIX, SHANGHAI
from pam.market.purchase_monitor_scope import DOCUMENT_ID, MonitorEIDRequest, universe
from pam.market.purchase_monitor_store import latest_notices, latest_overrides
from .common import AssetReadError, validated_query
from .system import clear_formal_health_cache


AMOUNT = re.compile(r'(?:0|[1-9][0-9]{0,10})(?:\.[0-9]{1,4})?')
REQUIRED = {'parent_code', 'document_id', 'disposition', 'operation', 'note'}
OPTIONAL = {'effective_date', 'limit_amount'}


def pending_notices(parents, *, at, overrides, document=None):
    day = at.astimezone(SHANGHAI).date().isoformat()
    pending = {}
    checks = SystemSetting.objects.filter(key__in=[CHECK_PREFIX + parent for parent in parents])
    for key, check in checks.values_list('key', 'value'):
        parent = key.removeprefix(CHECK_PREFIX)
        for identity, item in check.get('pending_documents', {}).items():
            if (document is None or identity == document) and item['published'] <= day:
                pending[parent, identity] = dict(published_on=item['published'], title=item.get('title'),
                    reason=item['reason'], catalog_row_sha256=item.get('catalog_row_sha256'))
    for parent, identity, payload, _ in latest_notices(parents, at=at, document=document):
        key = parent, identity
        queued = pending.get(key)
        if payload['source_date'] > day or (queued and queued['catalog_row_sha256'] != payload['catalog_row_sha256']):
            continue
        if payload['disposition'] == 'PENDING':
            pending[key] = dict(published_on=payload['source_date'], title=payload['title'],
                                reason=queued['reason'] if queued else payload['reason'])
        else:
            pending.pop(key, None)
    return {(parent, identity): item for (parent, identity), item in pending.items()
            if DOCUMENT_ID.fullmatch(identity) and identity not in overrides.get(parent, {})}


def _body(request, parents):
    if request.content_type != 'application/json' or len(request.body) > 4096:
        raise ValueError()
    data = json.loads(request.body, object_pairs_hook=_unique_keys, parse_float=_reject_number,
                      parse_constant=_reject_number)
    if type(data) is not dict or not REQUIRED <= data.keys() <= REQUIRED | OPTIONAL:
        raise ValueError()
    if any(type(data[key]) is not str for key in REQUIRED):
        raise ValueError()
    if (data['parent_code'] not in parents or not DOCUMENT_ID.fullmatch(data['document_id'])
            or not 0 < len(data['note'].strip()) <= 500 or '\x00' in data['note']):
        raise ValueError()
    data['note'] = data['note'].strip()
    data['note'].encode('utf-8')
    amount, effective = data.get('limit_amount'), data.get('effective_date')
    disposition, operation = data['disposition'], data['operation']
    if (disposition, operation) == ('SKIP', 'NONE') and amount is None and effective is None:
        return data
    if (disposition != 'APPLICABLE' or operation not in ('OPEN', 'LIMITED', 'SUSPENDED')
            or type(effective) is not str or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', effective)):
        raise ValueError()
    data['effective_date'] = date.fromisoformat(effective)
    if operation == 'LIMITED':
        if type(amount) is not str or not AMOUNT.fullmatch(amount) or Decimal(amount) <= 0:
            raise ValueError()
        data['limit_amount'] = Decimal(amount)
    elif amount is not None:
        raise ValueError()
    return data


def _reject_number(_):
    raise ValueError()


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


def _response(request, data, status=200):
    response = JsonResponse(dict(data=data, schema_version='purchase-notice-override-v1',
                                 request_id=request.request_id), status=status)
    response['Cache-Control'] = 'no-store'
    return response


@csrf_protect
def purchase_overrides(request, resource):
    if not request.user.is_authenticated:
        return error(request, 'AUTH_REQUIRED', 'Authentication required.', 403)
    managed = managed_accounts.enabled()
    allowed = (managed_accounts.role_for(request.user) == managed_accounts.ACCOUNT_ADMIN if managed
               else is_owner(request.user))
    if not allowed:
        return error(request, 'OWNER_REQUIRED', 'Administrator access required.', 403)
    if request.method not in ('GET', 'POST'):
        response = error(request, 'METHOD_NOT_ALLOWED', 'Method not allowed.', 405)
        response['Allow'] = 'GET, POST'
        return response
    parents = universe()
    try:
        if request.method == 'GET':
            pool = validated_query(request, {'pool'}, False).get('pool')
            if pool is not None and pool not in ('DIVIDEND', 'GOLD', 'US_EQUITY'):
                raise AssetReadError('INVALID_REQUEST')
            included = {parent for parent, entry in parents.items() if pool is None or entry['pool'] == pool}
            at = timezone.now()
            pending = pending_notices(included, at=at, overrides=latest_overrides(included, at=at))
            notices = [dict(published_on=item['published_on'], title=item['title'], reason=item['reason'],
                            parent_code=parent, document_id=identity, pool=parents[parent]['pool'],
                            source_url=MonitorEIDRequest.document(parent, identity).url)
                       for (parent, identity), item in sorted(pending.items(), key=lambda entry: (
                           entry[1]['published_on'], entry[0]), reverse=True)]
            return _response(request, dict(notices=notices))
        validated_query(request, set(), False)
        try:
            data = _body(request, parents)
        except (ValueError, RecursionError, RequestDataTooBig):
            raise AssetReadError('INVALID_REQUEST') from None

        def commit():
            parent, identity = data['parent_code'], data['document_id']
            at = timezone.now()
            previous = latest_overrides((parent,), at=at).get(parent, {}).get(identity)
            if previous is not None:
                published = previous.published_on
            else:
                item = pending_notices((parent,), at=at, overrides={}, document=identity).get((parent, identity))
                if item is None:
                    return None
                published = date.fromisoformat(item['published_on'])
            return PurchaseNoticeOverride.objects.create(**data, published_on=published,
                operator_id=request.user.pk, created_at=at)

        saved = run_short_write(commit)
        if saved is None:
            return error(request, 'PURCHASE_NOTICE_NOT_FOUND', 'Notice is not awaiting manual review.', 404)
        audit_event('purchase_notice_override_committed', actor_role='ACCOUNT_ADMIN' if managed else 'OWNER',
                    subject_id=request.user.pk, status=201)
        clear_formal_health_cache()
        return _response(request, dict(id=str(saved.pk), parent_code=saved.parent_code,
            document_id=saved.document_id, disposition=saved.disposition, operation=saved.operation,
            limit_amount=format(saved.limit_amount, 'f') if saved.limit_amount is not None else None,
            effective_date=saved.effective_date, note=saved.note, created_at=saved.created_at), 201)
    except (AssetReadError, ValidationError):
        return error(request, 'INVALID_REQUEST', 'Invalid purchase notice review.', 400)
    except (DatabaseError, PersistenceError):
        return error(request, 'PURCHASE_OVERRIDE_UNAVAILABLE', 'Purchase notice review unavailable.', 503)
