"""Stateless previews and atomic, idempotent, append-only strategy publication."""

import base64
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import hmac
import json
import re
from uuid import UUID, uuid4

from django.conf import settings
from django.db.models import Q

from pam.authentication import managed_accounts as managed
from pam.authentication.owner import get_owner, is_owner
from pam.core.transactions import bump_generation, publish, read_generation, run_short_write
from pam.core.values import DecimalValue, INT64_MAX, ValueUnit, utc_now, utc_text
from pam.core.references import require_uuid
from .errors import StrategyError

from .models import GoalDefinition, StrategyActivation, StrategyParameter, StrategyVersion
from .schema import (MONEY_UNIT, ALL_PARAMETERS, canonical_json, change_summary,
                     content_hash as strategy_hash, normalize_candidate)

PREVIEW_SECONDS = 600
HASH_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
IDEMPOTENCY_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")


@dataclass(frozen=True)
class CreationResult:
    version: StrategyVersion
    replayed: bool


def visible_versions(owner_id):
    versions = StrategyVersion.objects.all()
    if managed.enabled():
        versions = versions.filter(Q(created_by_id=owner_id) | Q(created_by__isnull=True, source='INITIAL'))
    return versions


def find_activation(owner_id=None, *, before=None):
    shared = StrategyActivation.objects.select_related('strategy_version')
    if managed.enabled():
        if type(owner_id) is not int or owner_id <= 0:
            raise StrategyError('OWNER_REQUIRED', 403)
        from pam.managed_accounts.models import ManagedStrategyActivation

        personal = ManagedStrategyActivation.objects.select_related('strategy_version').filter(
            owner_id=owner_id, strategy_version__created_by_id=owner_id)
        activation = _eligible_activations(personal, before).first()
        if activation is not None:
            return activation
        shared = shared.filter(strategy_version__created_by__isnull=True, strategy_version__source='INITIAL')
    return _eligible_activations(shared, before).first()


def _eligible_activations(query, before):
    if before is not None:
        query = query.filter(effective_at__lt=before, created_at__lt=before,
                             strategy_version__effective_at__lt=before, strategy_version__created_at__lt=before)
    return query


def current_activation(owner_id=None):
    activation = find_activation(owner_id)
    if activation is None:
        from pam.core.errors import PersistenceError
        raise PersistenceError()
    return activation


def configuration(version):
    result = normalize_candidate({"schema_version": version.schema_version,
        "parameters": {parameter.key: parameter.typed_value for parameter in version.parameters.all()},
        "goal": version.goal.configuration()})
    if strategy_hash(result) != version.content_hash:
        from pam.core.errors import PersistenceError
        raise PersistenceError()
    return result


def _uuid(value):
    try:
        parsed = value if isinstance(value, UUID) else UUID(value)
        require_uuid(parsed)
        if isinstance(value, str) and str(parsed) != value:
            raise ValueError("Noncanonical UUID.")
        return parsed
    except (ValueError, TypeError, AttributeError):
        raise StrategyError("INVALID_REQUEST") from None


def _base(base_version, generation):
    version_id = _uuid(base_version)
    if type(generation) is not int or not 0 <= generation <= INT64_MAX:
        raise StrategyError("INVALID_REQUEST")
    return version_id


def _candidate(value):
    # New writes retire this control. Canonical historical decoding and backup
    # verification keep their original values and hashes.
    parameters = value.get('parameters') if isinstance(value, dict) else None
    if isinstance(parameters, dict):
        mode = parameters.get('bond.ytm.mode')
        if isinstance(mode, dict) and mode.get('value') == 'MARKET_MEDIAN':
            raise StrategyError('YTM_MODE_RETIRED')
        if any(key.startswith('bond.ytm.reference.') and isinstance(entry, dict)
               and entry.get('value') is not None for key, entry in parameters.items() if isinstance(key, str)):
            raise StrategyError('YTM_REFERENCE_RETIRED')
    try:
        return normalize_candidate(value)
    except (ValueError, TypeError):
        raise StrategyError("INVALID_STRATEGY_SCHEMA") from None


def _signing_key():
    if not settings.PAM_AUTH_KEY_CONFIGURED:
        raise StrategyError("AUTH_UNAVAILABLE", 503)
    return settings.SECRET_KEY.encode("utf-8")


def _identity(actor, session_key):
    if not is_owner(actor):
        raise StrategyError("OWNER_REQUIRED", 403)
    if not isinstance(session_key, str) or not 1 <= len(session_key) <= 128:
        raise StrategyError("INVALID_PREVIEW")
    fingerprint = hmac.new(_signing_key(), ("strategy-session-v1:" + session_key).encode("utf-8"), hashlib.sha256).hexdigest()
    return {"owner": actor.pk, "session": fingerprint}


def _token(binding):
    body = base64.urlsafe_b64encode(canonical_json(binding).encode("ascii")).decode("ascii").rstrip("=")
    signature = hmac.new(_signing_key(), ("strategy-preview-v1:" + body).encode("ascii"), hashlib.sha256).hexdigest()
    return body + "." + signature


def _verify_token(token, expected):
    if not isinstance(token, str) or not 1 <= len(token) <= 2048:
        raise StrategyError("INVALID_PREVIEW")
    try:
        body, signature = token.split(".")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", body) or not HASH_PATTERN.fullmatch(signature):
            raise ValueError()
        actual = hmac.new(_signing_key(), ("strategy-preview-v1:" + body).encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(actual, signature):
            raise ValueError()
        binding = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if not isinstance(binding, dict) or set(binding) != set(expected) | {"expires_at"}:
            raise ValueError()
        if any(binding[key] != value for key, value in expected.items()):
            raise ValueError()
        if type(binding["expires_at"]) is not int or binding["expires_at"] <= 0 or _token(binding) != token:
            raise ValueError()
        return binding["expires_at"]
    except (ValueError, TypeError, UnicodeError):
        raise StrategyError("INVALID_PREVIEW") from None


def _check_tier_change(owner_id, old, new, *, lock=False):
    from decimal import Decimal
    from .models import CapitalState
    from pam.calculation.models import RiskAssessment

    def exposure(config):
        params = config['parameters']
        lower, upper = (Decimal(params[f'allocation.equity.{side}']['value']) for side in ('lower', 'upper'))
        return (lower + upper) / 2, upper

    def mode(config):
        return config['parameters'].get('goal.downshift_mode', {}).get('value')

    # Leaving v4 removes the drawdown guard even for an equal or lower target.
    if old['schema_version'] == new['schema_version']:
        disabling = mode(new) == 'OFF' and mode(old) != 'OFF'
        if not disabling and all(after <= before for after, before in zip(exposure(new), exposure(old))):
            return
    states = CapitalState.objects.filter(owner_id=owner_id)
    state = (states.select_for_update() if lock else states).first()
    if not state:
        return
    compact = RiskAssessment.objects.filter(
        run__owner_id=owner_id, pk=state.assessment_id,
    ).values_list('run__compact_manifest', flat=True).first()
    try:
        capital = json.loads(compact)['financial']['capital']
        alert = capital['drawdown_alert']
        if type(alert) is not bool:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise StrategyError('CAPITAL_EVIDENCE_UNAVAILABLE', 409) from None
    if state.phase != 'ACTIVE' or alert:
        raise StrategyError('TIER_UPSHIFT_FROZEN', 409)


def preview(*, candidate, base_version, base_generation, actor, session_key):
    normalized = _candidate(candidate)
    version_id = _base(base_version, base_generation)
    identity = _identity(actor, session_key)
    before_generation = read_generation()
    activation = current_activation(actor.pk)
    if activation.strategy_version_id != version_id:
        raise StrategyError("STALE_VERSION", 409)
    if before_generation != base_generation:
        from pam.core.errors import StaleGeneration
        raise StaleGeneration()
    old = configuration(activation.strategy_version)
    _check_tier_change(actor.pk, old, normalized)
    if read_generation() != base_generation:
        from pam.core.errors import StaleGeneration
        raise StaleGeneration()
    preview_id, content_hash = str(uuid4()), strategy_hash(normalized)
    expires_at = int(utc_now().timestamp()) + PREVIEW_SECONDS
    binding = {"purpose": "STRATEGY_CREATE_V1", "preview_id": preview_id, "content_hash": content_hash,
               "base_version": str(version_id), "base_generation": base_generation,
               "expires_at": expires_at, **identity}
    return {"preview_id": preview_id, "content_hash": content_hash, "candidate": normalized,
            "change_summary": change_summary(old, normalized), "base_version": str(version_id),
            "base_generation": base_generation, "challenge": _token(binding),
            "expires_at": expires_at}


def _effective_time(previous):
    # Monotonic event ordering even if the wall clock has moved backwards.
    return max(utc_now(), previous.effective_at + timedelta(microseconds=1))


def _write_parameters_and_goal(version, normalized):
    for key, entry in normalized["parameters"].items():
        spec = ALL_PARAMETERS[key]
        scaled = (DecimalValue(entry["value"], ValueUnit(spec.unit, spec.scale)).to_scaled().integer
                  if spec.type == "decimal" and entry["value"] is not None else None)
        StrategyParameter.objects.create(strategy_version=version, key=key, value_type=spec.type,
            unit=spec.unit, canonical_value=canonical_json(entry["value"]), scaled_value=scaled)
    goal = normalized["goal"]
    scaled_fields = {}
    for key, field in (("target_assets", "target_assets_minor"), ("monthly_living_expense", "monthly_living_expense_minor"),
                       ("planning_return", "planning_return_scaled"), ("annual_contribution", "annual_contribution_minor")):
        value = goal[key]
        unit = ValueUnit.fraction(6) if key == "planning_return" else MONEY_UNIT
        scaled_fields[field] = DecimalValue(value, unit).to_scaled().integer if value is not None else None
    GoalDefinition.objects.create(strategy_version=version, enabled=goal["enabled"], currency=goal["currency"],
        target_age=goal["target_age"], age_reference_age=goal["age_reference_age"],
        age_reference_date=date.fromisoformat(goal["age_reference_date"]) if goal["age_reference_date"] else None,
        target_date=date.fromisoformat(goal["target_date"]) if goal["target_date"] else None, **scaled_fields)


def create_version(*, candidate, base_version, base_generation, preview_id, content_hash, challenge,
                   idempotency_key, actor, session_key):
    normalized = _candidate(candidate)
    version_id = _base(base_version, base_generation)
    preview_uuid = _uuid(preview_id)
    if not isinstance(idempotency_key, str) or not IDEMPOTENCY_PATTERN.fullmatch(idempotency_key):
        raise StrategyError("INVALID_IDEMPOTENCY_KEY")
    computed_hash = strategy_hash(normalized)
    if not isinstance(content_hash, str) or not HASH_PATTERN.fullmatch(content_hash) or not hmac.compare_digest(content_hash, computed_hash):
        raise StrategyError("CONTENT_HASH_MISMATCH", 409)
    identity = _identity(actor, session_key)
    expected_binding = {"purpose": "STRATEGY_CREATE_V1", "preview_id": str(preview_uuid), "content_hash": computed_hash,
                        "base_version": str(version_id), "base_generation": base_generation, **identity}
    expiry = _verify_token(challenge, expected_binding)
    # A semantic request includes its base and preview identity, but not token spelling/time.
    request_hash = hashlib.sha256(canonical_json({"base_version": str(version_id), "base_generation": base_generation,
        "preview_id": str(preview_uuid), "content_hash": computed_hash, "owner": actor.pk}).encode("ascii")).hexdigest()
    formal = managed.enabled()
    if formal:
        idempotency_key = hashlib.sha256(f'{actor.pk}:{idempotency_key}'.encode('ascii')).hexdigest()
    try:
        parent = visible_versions(actor.pk).get(pk=version_id)
    except StrategyVersion.DoesNotExist:
        raise StrategyError("STALE_VERSION", 409) from None
    original = configuration(parent)
    summary = change_summary(original, normalized)

    def mutate():
        if formal and not is_owner(actor):
            raise StrategyError('OWNER_REQUIRED', 403)
        replay = visible_versions(actor.pk).filter(idempotency_key=idempotency_key).first()
        if replay is not None:
            if not hmac.compare_digest(replay.request_hash, request_hash):
                raise StrategyError("IDEMPOTENCY_CONFLICT", 409)
            return CreationResult(replay, True)
        if StrategyVersion.objects.filter(preview_id=preview_uuid).exists():
            raise StrategyError("PREVIEW_CONSUMED", 409)
        if int(utc_now().timestamp()) >= expiry:
            raise StrategyError("PREVIEW_EXPIRED", 409)
        previous = current_activation(actor.pk)
        if previous.strategy_version_id != version_id:
            raise StrategyError("STALE_VERSION", 409)
        _check_tier_change(actor.pk, configuration(previous.strategy_version), normalized, lock=True)
        # Same bounded CAS primitive used by publish(); replay must precede the bump.
        generation = bump_generation(base_generation)
        timestamp = _effective_time(previous)
        version = StrategyVersion.objects.create(parent_version=parent, content_hash=computed_hash,
            created_at=timestamp, effective_at=timestamp, change_summary=summary, source="USER_CHANGE",
            authority=None, created_by=actor, preview_id=preview_uuid, idempotency_key=idempotency_key,
            request_hash=request_hash, published_generation=generation,
            schema_version=normalized['schema_version'])
        _write_parameters_and_goal(version, normalized)
        if formal:
            from pam.managed_accounts.models import ManagedStrategyActivation

            ManagedStrategyActivation.objects.create(owner=actor, strategy_version=version,
                previous_activation=previous if isinstance(previous, ManagedStrategyActivation) else None,
                effective_at=timestamp, created_at=timestamp)
        else:
            StrategyActivation.objects.create(strategy_version=version, previous_activation=previous,
                                              effective_at=timestamp, created_at=timestamp)
        return CreationResult(version, False)
    return run_short_write(mutate)


def reactivate(*, version_id, base_version, expected_generation):
    """Internal rollback foundation only: append an event, retain all original history."""
    if managed.enabled():
        raise StrategyError('OWNER_REQUIRED', 403)
    target_id = _uuid(version_id)
    base_id = _base(base_version, expected_generation)
    try:
        target = StrategyVersion.objects.get(pk=target_id)
    except StrategyVersion.DoesNotExist:
        raise StrategyError("NOT_FOUND", 404) from None
    normalized = configuration(target)
    def mutate():
        previous = current_activation()
        if previous.strategy_version_id != base_id:
            raise StrategyError("STALE_VERSION", 409)
        owner = get_owner()
        if owner is None:
            raise StrategyError('OWNER_REQUIRED', 403)
        _check_tier_change(owner.pk, configuration(previous.strategy_version), normalized, lock=True)
        timestamp = _effective_time(previous)
        return StrategyActivation.objects.create(strategy_version=target, previous_activation=previous,
                                                 effective_at=timestamp, created_at=timestamp)
    return publish(expected_generation, mutate)


def serialize_version(version):
    activations = (version.managed_activations.filter(owner_id=version.created_by_id)
                   if managed.enabled() and version.created_by_id is not None else version.activations.all())
    return {"id": str(version.pk), "schema_version": version.schema_version,
        "parent_version": str(version.parent_version_id) if version.parent_version_id else None,
        "content_hash": version.content_hash, "created_at": utc_text(version.created_at),
        "effective_at": utc_text(version.effective_at), "source": version.source, "authority": version.authority,
        "change_summary": version.change_summary, "published_generation": version.published_generation,
        "configuration": configuration(version), "activations": [serialize_activation(event) for event in activations]}


def serialize_activation(event):
    return {"id": str(event.pk), "strategy_version_id": str(event.strategy_version_id),
        "effective_at": utc_text(event.effective_at), "created_at": utc_text(event.created_at),
        "previous_activation": str(event.previous_activation_id) if event.previous_activation_id else None}
