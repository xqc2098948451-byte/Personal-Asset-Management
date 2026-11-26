"""Bounded stateless history amendment adapter, composed inside the shared receipt root."""
from dataclasses import replace
from datetime import datetime, timedelta
import json
from uuid import UUID

from django.core import signing
from django.core.exceptions import ObjectDoesNotExist, RequestDataTooBig, ValidationError
from django.utils.crypto import salted_hmac

from pam.calculation.context import digest
from pam.core.security_audit import audit_event
from pam.core.idempotency import (REQUEST_SCHEMA, MutationResult, IntegrityFailure,
    canonical_request_hash, execute_idempotent_mutation, validate_idempotency_key)
from pam.core.models import API_SHA256
from pam.core.transactions import read_transaction
from pam.core.values import require_utc, utc_now
from pam.history import amendments as domain
from .history import HistoryAPIError, endpoint, owned, response

CHALLENGE_PURPOSE = 'history-amendment-challenge-v1'
CHALLENGE_SECONDS = 300
MAX_BODY = 32768
PUBLIC_KEYS = {'owner_id', 'artifact_kind', 'artifact_id', 'base_latest_amendment_id',
    'original_effective_view_hash', 'original_strategy_bindings', 'preview_hash', 'corrected_payload_hash',
    'manifest_hash', 'correction_input_hash', 'corrected_at', 'reason', 'status', 'correction_scope',
    'calculation_reproduced', 'calculator_versions', 'rule_versions', 'correction_version',
    'schema_version', 'canonicalization_version', 'hash_algorithm_version', 'original_schema_version'}
TRANSPORT_KEYS = {'domain_token', 'challenge', 'challenge_expires_at'}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _reject_float(value):
    raise ValueError()


def body(request):
    try:
        if request.content_type != 'application/json' or len(request.body) > MAX_BODY:
            raise ValueError()
        value = json.loads(request.body, object_pairs_hook=_unique, parse_constant=_reject_float, parse_float=_reject_float)
        if type(value) is not dict:
            raise ValueError()
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError, RequestDataTooBig):
        raise HistoryAPIError() from None


def uuid_text(value, *, nullable=False):
    if nullable and value is None:
        return None
    try:
        if type(value) is not str:
            raise ValueError()
        parsed = UUID(value)
        if not parsed.int or str(parsed) != value:
            raise ValueError()
        return value
    except (ValueError, TypeError, AttributeError):
        raise HistoryAPIError() from None


def utc_text(value):
    try:
        if type(value) is not str or len(value) > 32:
            raise ValueError()
        parsed = require_utc(datetime.fromisoformat(value))
        if parsed.isoformat() != value:
            raise ValueError()
        return parsed
    except (ValueError, TypeError):
        raise HistoryAPIError() from None


def correction_request(value, kind):
    shared = {'base_latest_amendment_id', 'reason', 'requires_recompute'}
    keys = shared | ({'corrections'} if kind == 'SNAPSHOT' else {'snapshot_amendment_ids', 'include_new_snapshots'})
    if (type(value) is not dict or set(value) != keys or type(value['reason']) is not str or
            len(value['reason']) > 512 or type(value['requires_recompute']) is not bool):
        raise HistoryAPIError()
    uuid_text(value['base_latest_amendment_id'], nullable=True)
    if kind == 'SNAPSHOT':
        specs = value['corrections']
        if type(specs) is not list or len(specs) > 100:
            raise HistoryAPIError()
        for spec in specs:
            if (type(spec) is not dict or set(spec) != {'entity_type', 'revision_id', 'field'} or
                    spec['entity_type'] not in ('cash_position', 'holding', 'bond_holding', 'dca_plan') or
                    spec['field'] not in ('amount_minor', 'units_scaled', 'total_cost_minor', 'face_amount_minor')):
                raise HistoryAPIError()
            uuid_text(spec['revision_id'])
    else:
        ids = value['snapshot_amendment_ids']
        if type(value['include_new_snapshots']) is not bool or type(ids) is not list or len(ids) > 12:
            raise HistoryAPIError()
        for identity in ids:
            uuid_text(identity)
        if len(set(ids)) != len(ids):
            raise HistoryAPIError()
    return value


def _build(owner_id, kind, identity, req, *, corrected_at=None):
    _, latest, _ = domain.effective_artifact(kind, identity, owner_id)
    if (str(latest.pk) if latest else None) != req['base_latest_amendment_id']:
        raise domain.AmendmentConflict('AMENDMENT_CHAIN_CONFLICT')
    shared = dict(owner_id=owner_id, reason=req['reason'], requires_recompute=req['requires_recompute'])
    if corrected_at is not None:
        shared['clock'] = lambda: corrected_at
    if kind == 'SNAPSHOT':
        return domain.preview_snapshot_amendment(snapshot_id=identity,
            corrections=tuple(domain.AccountFact(**s) for s in req['corrections']), **shared)
    return domain.preview_report_amendment(report_id=identity, snapshot_amendment_ids=tuple(req['snapshot_amendment_ids']),
        include_new_snapshots=req['include_new_snapshots'], **shared)


def public_preview(preview, original):
    m = json.loads(preview.proposed_correction_manifest)
    return dict(owner_id=preview.owner_id, artifact_kind=preview.artifact_kind,
        artifact_id=preview.original_artifact_id, base_latest_amendment_id=preview.base_latest_amendment_id,
        original_effective_view_hash=preview.original_effective_view_hash,
        original_strategy_bindings=preview.original_strategy_bindings, preview_hash=preview.preview_hash,
        corrected_payload_hash=digest(preview.proposed_corrected_payload), manifest_hash=preview.manifest_hash,
        correction_input_hash=preview.correction_input_hash, corrected_at=preview.corrected_at,
        reason=preview.reason, status=preview.status, correction_scope=m['scope'],
        calculation_reproduced=m['calculation_reproduced'], calculator_versions=m['calculator_versions'],
        rule_versions=m['rule_versions'], correction_version=m['correction_version'],
        original_schema_version=original.schema_version, **domain.VERSIONS)


def semantic_hash(owner_id, kind, identity, req, public):
    try:
        return canonical_request_hash(dict(schema=REQUEST_SCHEMA, owner_id=owner_id,
            mutation_kind='HISTORY_' + kind + '_AMENDMENT', artifact_kind=kind, artifact_id=str(identity),
            correction_request=req, preview=public))
    except (ValueError, TypeError, RecursionError):
        raise HistoryAPIError() from None


def _fingerprint(request):
    if not request.session.session_key:
        raise HistoryAPIError('SESSION_EXPIRED', 403)
    return salted_hmac(CHALLENGE_PURPOSE + '-session', request.session.session_key).hexdigest()


def _challenge_claims(request, kind, identity, public, request_hash, expiry):
    return dict(purpose=CHALLENGE_PURPOSE, owner_id=request.user.pk, session_fingerprint=_fingerprint(request),
        artifact_kind=kind, artifact_id=str(identity), base_latest_amendment_id=public['base_latest_amendment_id'],
        preview_hash=public['preview_hash'], corrected_payload_hash=public['corrected_payload_hash'],
        manifest_hash=public['manifest_hash'], correction_input_hash=public['correction_input_hash'],
        request_hash=request_hash, expires_at=expiry)


def _preview(request, identity, kind):
    if request.GET:
        raise HistoryAPIError()
    req = correction_request(body(request), kind)
    with read_transaction():
        original = owned(kind, identity, request.user.pk)
        try:
            p = _build(request.user.pk, kind, identity, req)
        except domain.AmendmentConflict:
            raise
        except (ValueError, TypeError, ValidationError):
            raise HistoryAPIError() from None
        public = public_preview(p, original)
        request_hash = semantic_hash(request.user.pk, kind, identity, req, public)
        expiry = (utc_now() + timedelta(seconds=CHALLENGE_SECONDS)).isoformat()
        challenge = signing.Signer(salt=CHALLENGE_PURPOSE).sign_object(
            _challenge_claims(request, kind, identity, public, request_hash, expiry))
        return response(request, public | dict(domain_token=p.token, challenge=challenge, challenge_expires_at=expiry))


def _representation(request, kind, identity, value):
    if set(value) != {'correction_request', 'preview'}:
        raise HistoryAPIError()
    req = correction_request(value['correction_request'], kind)
    p = value['preview']
    if type(p) is not dict or set(p) != PUBLIC_KEYS | TRANSPORT_KEYS:
        raise HistoryAPIError()
    if (type(p['owner_id']) is not int or p['owner_id'] != request.user.pk or p['artifact_kind'] != kind or
            p['artifact_id'] != str(identity) or p['base_latest_amendment_id'] != req['base_latest_amendment_id'] or
            p['reason'] != req['reason']):
        raise HistoryAPIError()
    uuid_text(p['base_latest_amendment_id'], nullable=True)
    for key in ('original_effective_view_hash', 'preview_hash', 'corrected_payload_hash', 'manifest_hash', 'correction_input_hash'):
        if type(p[key]) is not str or not API_SHA256.fullmatch(p[key]):
            raise HistoryAPIError()
    utc_text(p['corrected_at'])
    utc_text(p['challenge_expires_at'])
    if (p['status'] not in ('READY', 'RECOMPUTE_UNAVAILABLE') or p['calculation_reproduced'] is not False or
            p['correction_scope'] != 'EXPLICIT_VERIFIABLE_CORRECTION_INPUT' or
            p['correction_version'] != domain.CORRECTION_VERSION or
            any(p[k] != v for k, v in domain.VERSIONS.items()) or
            type(p['original_strategy_bindings']) is not dict or type(p['calculator_versions']) is not dict or
            type(p['rule_versions']) is not dict or
            p['original_schema_version'] != ('wu022-snapshot-v1' if kind == 'SNAPSHOT' else 'wu023-report-v1') or
            any(type(p[k]) is not str or not 1 <= len(p[k]) <= 4096 for k in ('domain_token', 'challenge'))):
        raise HistoryAPIError()
    public = {k: p[k] for k in PUBLIC_KEYS}
    return req, p, public, semantic_hash(request.user.pk, kind, identity, req, public)


def amendment_dto(row, kind):
    identity = row.original_snapshot_id if kind == 'SNAPSHOT' else row.original_report_id
    return dict(id=str(row.pk), artifact_kind=kind, artifact_id=str(identity),
        previous_amendment_id=str(row.previous_amendment_id) if row.previous_amendment_id else None,
        correction_run_id=str(row.correction_run_id), manifest_hash=row.manifest_hash,
        corrected_payload_hash=row.corrected_payload_hash, corrected_at=row.corrected_at.isoformat(), reason=row.reason,
        original_value_hash=row.original_value_hash, original_strategy_bindings=row.original_strategy_bindings,
        correction_scope='EXPLICIT_VERIFIABLE_CORRECTION_INPUT', calculation_reproduced=False)


def _commit(request, identity, kind):
    if request.GET:
        raise HistoryAPIError()
    try:
        key = validate_idempotency_key(request.headers.get('Idempotency-Key'))
    except ValueError:
        raise HistoryAPIError('INVALID_IDEMPOTENCY_KEY') from None
    # All request/route/owner checks precede the root; no latest/base/expiry check does.
    req, representation, public, request_hash = _representation(request, kind, identity, body(request))
    owned(kind, identity, request.user.pk)

    def first_execution():
        try:
            expected = _challenge_claims(request, kind, identity, public, request_hash, representation['challenge_expires_at'])
            actual = signing.Signer(salt=CHALLENGE_PURPOSE).unsign_object(representation['challenge'])
            if actual != expected:
                raise HistoryAPIError('INVALID_PREVIEW', 409)
        except (signing.BadSignature, ValueError, TypeError, UnicodeError):
            raise HistoryAPIError('INVALID_PREVIEW', 409) from None
        if utc_now() >= utc_text(representation['challenge_expires_at']):
            raise HistoryAPIError('PREVIEW_EXPIRED', 409)
        if public['status'] != 'READY':
            raise HistoryAPIError('RECOMPUTE_UNAVAILABLE', 409)
        try:
            original = owned(kind, identity, request.user.pk)
            rebuilt = _build(request.user.pk, kind, identity, req, corrected_at=utc_text(public['corrected_at']))
            if public_preview(rebuilt, original) != public:
                raise HistoryAPIError('INVALID_PREVIEW', 409)
            # The domain verifies the supplied token against its exact semantic preview.
            rebuilt = replace(rebuilt, token=representation['domain_token'])
            commit = (domain.commit_snapshot_amendment_in_transaction if kind == 'SNAPSHOT'
                else domain.commit_report_amendment_in_transaction)
            result = commit(rebuilt, owner_id=request.user.pk, token=representation['domain_token'])
            return MutationResult(kind + '_AMENDMENT', result.pk, result.manifest_hash)
        except domain.AmendmentConflict:
            raise
        except (ValueError, TypeError, ValidationError):
            raise HistoryAPIError('INVALID_PREVIEW', 409) from None

    def resolve(result_kind, result_id, result_hash):
        try:
            model, field = domain._chain_model(kind)
            row = model.objects.select_related('correction_run', field).get(pk=result_id,
                owner_id=request.user.pk, **{field + '_id': identity})
            if (result_kind != kind + '_AMENDMENT' or row.manifest_hash != result_hash or
                    result_hash != public['manifest_hash'] or row.corrected_payload_hash != public['corrected_payload_hash'] or
                    row.previous_amendment_id != (UUID(public['base_latest_amendment_id']) if public['base_latest_amendment_id'] else None) or
                    row.original_value_hash != public['original_effective_view_hash'] or
                    row.original_strategy_bindings != public['original_strategy_bindings'] or
                    row.corrected_at.isoformat() != public['corrected_at'] or row.reason != public['reason']):
                raise ValueError()
            domain.validate_amendment_record(row)
            chain = domain.validate_amendment_chain(identity, owner_id=request.user.pk, artifact_kind=kind)
            if row.pk not in {a.pk for a in chain}:
                raise ValueError()
            return row
        except (ObjectDoesNotExist, ValueError, TypeError, KeyError, ValidationError):
            raise IntegrityFailure() from None

    result, replayed = execute_idempotent_mutation(owner=request.user, mutation_kind='HISTORY_' + kind + '_AMENDMENT',
        idempotency_key=key, request_hash=request_hash, first_execution_callback=first_execution,
        typed_result_resolver=resolve)
    if kind == 'SNAPSHOT' and not replayed:
        audit_event('history_correction_committed', actor_role=getattr(request, 'pam_user_role', None),
                    subject_id=request.user.pk, status=201)
    return response(request, amendment_dto(result, kind), status=200 if replayed else 201, replayed=replayed)


@endpoint('POST')
def snapshot_preview(request, id):
    return _preview(request, id, 'SNAPSHOT')


@endpoint('POST')
def snapshot_commit(request, id):
    return _commit(request, id, 'SNAPSHOT')


@endpoint('POST')
def report_preview(request, id):
    return _preview(request, id, 'REPORT')


@endpoint('POST')
def report_commit(request, id):
    return _commit(request, id, 'REPORT')
