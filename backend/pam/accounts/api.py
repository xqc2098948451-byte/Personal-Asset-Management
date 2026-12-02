"""Only the five frozen routes; reuse owner sessions, real CSRF and error envelope."""

from functools import wraps
import json
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, OperationalError
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_protect
from pam.authentication.errors import error
from pam.authentication.owner import is_owner
from pam.core.errors import PersistenceError, StaleGeneration
from pam.core.transactions import read_generation, read_transaction
from pam.strategy.service import current_activation
from .confirmation import ARCHIVE, commit, context, preview, serialize_confirmation
from .errors import ConfirmationError

PREVIEW_KEYS = {"candidate", "base_revisions", "base_generation"}
COMMIT_KEYS = PREVIEW_KEYS | {"preview_id", "content_hash", "preview_binding", "challenge"}


def endpoint(method):
    def decorate(view):
        @csrf_protect
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method != method:
                response = error(request, "METHOD_NOT_ALLOWED", "Method not allowed.", 405)
                response["Allow"] = method
                return response
            try:
                if not is_owner(request.user):
                    return error(request, "OWNER_REQUIRED", "Owner access required.", 403)
                return view(request, *args, **kwargs)
            except ConfirmationError as exc:
                return error(request, exc.code, "Account confirmation rejected.", exc.status, details=exc.details)
            except StaleGeneration as exc:
                return error(request, exc.code, "Account generation is stale.", 409, details=exc.details)
            except PersistenceError as exc:
                return error(request, exc.code, "Account storage temporarily unavailable.", 503)
            except (ValidationError, IntegrityError, OperationalError):
                return error(request, "CONFIRMATION_UNAVAILABLE", "Account storage temporarily unavailable.", 503)
        return wrapped
    return decorate


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError()


def _body(request, keys, *, max_bytes=32768, optional=()):
    if request.content_type != "application/json":
        raise ConfirmationError("INVALID_CONTENT_TYPE", 415)
    try:
        if len(request.body) > max_bytes:
            raise ValueError()
        body = json.loads(request.body, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
        if not isinstance(body, dict):
            raise ValueError()
        missing = sorted(keys - body.keys())
        if missing or body.keys() - (keys | set(optional)):
            details = {"missing_fields": missing} if missing else None
            raise ConfirmationError(details=details)
        return body
    except (ValueError, UnicodeError, RecursionError, RequestDataTooBig):
        raise ConfirmationError() from None


def _response(request, data, *, generation=None, status=200, **extra):
    response = JsonResponse({"data": data, "request_id": request.request_id,
        "strategy_version_id": str(current_activation(request.user.pk).strategy_version_id),
        "data_generation": read_generation() if generation is None else generation, **extra}, status=status)
    response["Cache-Control"] = "no-store"
    return response


@endpoint("GET")
def confirmation_context(request):
    if set(request.GET) != {"module", "period"} or any(len(request.GET.getlist(key)) != 1 for key in request.GET):
        raise ConfirmationError()
    result = context(module=request.GET["module"], period=request.GET["period"], actor=request.user)
    return _response(request, result, generation=result["data_generation"])


@endpoint("POST")
def confirmation_preview(request):
    result = preview(**_body(request, PREVIEW_KEYS), actor=request.user, session_key=request.session.session_key)
    return _response(request, result, generation=result["base_generation"])


@endpoint("POST")
def investment_preview(request):
    from pam.authentication import managed_accounts
    from .investment_settlement import abandonment_proof, build_candidate
    body = _body(request, {'module', 'holding_id', 'instrument_code', 'bucket', 'kind', 'quantity', 'amount', 'as_of', 'base_generation'},
                 optional=('cash_position_id',))
    with read_transaction():
        candidate, bases = build_candidate(body, request.user)
        result = preview(candidate=candidate, base_revisions=bases, base_generation=body['base_generation'],
                         actor=request.user, session_key=request.session.session_key)
    if managed_accounts.enabled():
        result['abandonment_proof'] = abandonment_proof(
            request.user, result['preview_id'], result['content_hash'], result['base_generation'])
    return _response(request, result, generation=result['base_generation'])


@endpoint('GET')
def investment_settlements(request):
    from .investment_settlement import cash_account_receipt
    from .models import InvestmentSettlement
    from .funds import uuid_text
    from pam.api.metrics import scaled_fact
    if set(request.GET) - {'preview_id'} or any(len(request.GET.getlist(key)) != 1 for key in request.GET):
        raise ConfirmationError()
    selected = InvestmentSettlement.objects.filter(owner=request.user).select_related(
        'confirmation', 'fund_revision__holding__fund', 'bond_revision__holding__instrument',
        'cash_position_revision__previous_revision')
    lookup = request.GET.get('preview_id')
    if lookup is not None:
        selected = selected.filter(confirmation__preview_id=uuid_text(lookup))
    rows = list(selected.order_by('-created_at', '-pk')[:50])
    records = []
    for row in rows:
        code = row.fund_revision.holding.fund.fund_code if row.fund_revision_id else row.bond_revision.holding.instrument.bond_code
        records.append(dict(id=str(row.pk), preview_id=str(row.confirmation.preview_id), content_hash=row.confirmation.content_hash,
            module=row.confirmation.module, instrument_code=code, as_of_date=row.confirmation.as_of_date.isoformat(), kind=row.kind,
            **cash_account_receipt(row),
            **{name: scaled_fact(getattr(row, name + '_minor'), 2) for name in ('amount', 'removed_cost', 'realized_pl', 'interest')}))
    from .models import InvestmentResolution
    resolution=InvestmentResolution.objects.filter(owner=request.user,preview_id=lookup).first() if lookup is not None else None
    state=('FOUND' if rows else 'ABANDONED' if resolution else 'NOT_FOUND') if lookup is not None else None
    return _response(request, dict(records=records, lookup=state,resolution=None if resolution is None else
        dict(id=str(resolution.pk),preview_id=str(resolution.preview_id),content_hash=resolution.content_hash)))


def _commit_response(request, body, purpose=None):
    extra = {"purpose": purpose} if purpose else {}
    result = commit(**body, **extra, idempotency_key=request.headers.get("Idempotency-Key"),
        actor=request.user, session_key=request.session.session_key)
    data = serialize_confirmation(result.confirmation)
    settlement = body['candidate'].get('cash_settlement', {})
    if any(settlement.get(key) for key in ('close_to', 'reduce_to', 'buy_from')):
        from .investment_settlement import cash_account_receipt
        data.update(cash_account_receipt(result.confirmation.investmentsettlement))
    return _response(request, data, status=200 if result.replayed else 201,
        replayed=result.replayed)


@endpoint("POST")
def confirmation_commit(request):
    return _commit_response(request, _body(request, COMMIT_KEYS))


def _archive_body(request, keys, holding_id):
    body = _body(request, keys)
    value = body["candidate"]
    if not isinstance(value, dict):
        raise ConfirmationError("ARCHIVE_ID_MISMATCH")
    field = "position_id" if value.get("module") == "cash" else "holding_id"
    if value.get("changes") != [{"operation": "ARCHIVE", field: str(holding_id)}]:
        raise ConfirmationError("ARCHIVE_ID_MISMATCH")
    return body


@endpoint("POST")
def archive_preview(request, holding_id):
    result = preview(**_archive_body(request, PREVIEW_KEYS, holding_id), purpose=ARCHIVE,
        actor=request.user, session_key=request.session.session_key)
    return _response(request, result, generation=result["base_generation"])


@endpoint("POST")
def archive_commit(request, holding_id):
    return _commit_response(request, _archive_body(request, COMMIT_KEYS, holding_id), ARCHIVE)


@endpoint('POST')
def investment_abandon(request):
    from .investment_settlement import abandon_investment
    body = _body(request, {'preview_id', 'content_hash', 'base_generation'}, optional=('proof_token',))
    return _response(request,abandon_investment(request.user,**body))


urlpatterns = [
    path("investments/preview/", investment_preview),
    path("investments/abandon/", investment_abandon),
    path("investments/settlements/", investment_settlements),
    path("manual-confirmations/context/", confirmation_context),
    path("manual-confirmations/preview/", confirmation_preview),
    path("manual-confirmations/commit/", confirmation_commit),
    path("holdings/<uuid:holding_id>/archive/preview/", archive_preview),
    path("holdings/<uuid:holding_id>/archive/commit/", archive_commit),
]
