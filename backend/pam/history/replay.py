"""Strict replay proof above WU021; compact integrity never calls this module.

Only supported, exact original dependency/version sets are accepted. WU021's
evidence row alone (or an empty/nonexistent/partial pin group) is not proof.
"""
import json
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist, ValidationError

from pam.calculation.context import digest, TechnicalConventions
from pam.calculation.inputs import row_data, context_from, CALCULATOR, VERSION, REPLAY_OWNER
from pam.calculation.models import ExactReplayEvidence, json_text, checked_manifest
from pam.core.transactions import run_short_write
from pam.market.models import Observation, RawBody, BodyReference, RetentionPin, PinRelease, RetentionPolicy, MarketState
from pam.market.retention import pin_inputs, release_pin_group, _pin_body
from pam.strategy.service import configuration

from .models import HistoricalReplayEvidence, HistoricalEvidenceRelease
from .snapshots import _owned, validate_snapshot_integrity

OWNER = 'WU023_HISTORICAL_EVIDENCE'
_FAILURES = (ValueError, KeyError, TypeError, AttributeError, ObjectDoesNotExist, ValidationError, OSError)


def register_owners(owners):
    def resolve(reference):
        if reference == '__protection_scope__':
            return True
        try:
            identity = UUID(reference)
        except (ValueError, TypeError):
            return None
        row = HistoricalReplayEvidence.objects.filter(pk=identity).first()
        if row is None:
            return None
        return not HistoricalEvidenceRelease.objects.filter(evidence=row).exists()
    owners.register(OWNER, resolve)


def _requirements(snapshot, *, store=None):
    if snapshot.valuation_run_id is None:
        raise ValueError('RECOMPUTE_UNAVAILABLE')
    run = snapshot.valuation_run
    run.clean()
    p, compact = json.loads(run.input_manifest), json.loads(run.compact_manifest)
    ctx = context_from(run.capture)
    if (run.owner_id != snapshot.owner_id or run.strategy_version_id != snapshot.strategy_version_id or
            p['strategy_hash'] != snapshot.strategy_hash or configuration(run.strategy_version) != p['strategy_configuration'] or
            run.calculator_name != CALCULATOR or not run.calculator_version.startswith(VERSION + '.') or
            ctx.conventions != TechnicalConventions() or compact['version'] != 'wu021-compact-v1' or
            compact['rule_versions'] != ['wu021.v1'] or
            compact['component_versions'] != dict(pure_calculation='wu-008.v1', risk_evaluator='wu-009.v2',
                bond_dirty_price='wu010-dirty-price-v1', publication='wu021.v1')):
        raise ValueError('UNSUPPORTED_HISTORICAL_REPLAY_VERSION')
    # Non-GC immutable account/confirmation revisions remain required too.
    from pam.accounts.models import HoldingRevision, BondHoldingRevision, CashPositionRevision, DCAPlanRevision, AccountConfirmation
    models = {model.reference_type: model for model in (HoldingRevision, BondHoldingRevision, CashPositionRevision, DCAPlanRevision)}
    for a in p['accounts']:
        ref = a['reference']
        model = models.get(ref['entity_type'])
        if model is None:
            raise ValueError('UNSUPPORTED_REPLAY_ACCOUNT')
        revision = model.objects.get(pk=ref['id'], confirmation__owner_id=snapshot.owner_id)
        revision.clean()
        if row_data(revision) != a['data']:
            raise ValueError('REPLAY_ACCOUNT_CHANGED')
    for c in p['confirmations']:
        row = AccountConfirmation.objects.get(pk=c['id'], owner_id=snapshot.owner_id)
        row.clean()
        if row.content_hash != c['content_hash'] or row.as_of_date.isoformat() != c['as_of_date']:
            raise ValueError('REPLAY_CONFIRMATION_CHANGED')
    rows, dependencies, bodies = {}, [], set()
    for leaf in p['market']:
        # Other accepted market types currently have no complete declared replay
        # protection adapter. Fail closed rather than mistake one observation for
        # a proof of quote/convention/constraint replay.
        if leaf['model'] != 'observation' or leaf['identity'] in rows:
            raise ValueError('UNSUPPORTED_OR_DUPLICATE_REPLAY_DEPENDENCY')
        row = Observation.objects.get(pk=leaf['identity'])
        row.clean()
        if digest(json_text(row_data(row))) != leaf['leaf_hash']:
            raise ValueError('REPLAY_INPUT_CHANGED')
        source = row.source
        source.clean()
        if leaf['source_identity'] != dict(id=str(source.pk), identifier=source.identifier, version=source.version):
            raise ValueError('REPLAY_SOURCE_CHANGED')
        rows[str(row.pk)] = row
        required_bodies = sorted(set(BodyReference.objects.filter(observation=row).values_list('body_id', flat=True)))
        for body in required_bodies:
            metadata = RawBody.objects.get(pk=body)
            if metadata.availability != 'PRESENT' or store is None or len(store.read(body)) != metadata.size:
                raise ValueError('REPLAY_BODY_UNAVAILABLE')
            bodies.add(body)
        dependencies.append(dict(identity=str(row.pk), digest=leaf['leaf_hash'], bodies=required_bodies,
            source_identity=leaf['source_identity'], semantic_key=row.semantic_key,
            business_date=row.as_of_date.isoformat(), schema_version=row.schema_version))
    for window in p['windows']:
        if not window['history_complete'] or not window['calendar_version'] or not window['calendar_dates']:
            raise ValueError('REPLAY_WINDOW_INCOMPLETE')
        members = set(window['sample_ids']) | set(window['boundary_ids'])
        if not members or not members <= rows.keys():
            raise ValueError('REPLAY_WINDOW_DEPENDENCY_MISSING')
        selected = [rows[i] for i in window['sample_ids']]
        if (len(selected) != len(window['sample_ids']) or
                {r.as_of_date.isoformat() for r in selected} != set(window['calendar_dates'])):
            raise ValueError('REPLAY_WINDOW_MEMBERSHIP_MISMATCH')
    if not rows:
        raise ValueError('NO_EXPLICIT_REPLAY_DEPENDENCY_SET')
    manifest = json_text(dict(version='wu023-replay-proof-v1', snapshot_id=str(snapshot.pk),
        snapshot_manifest_hash=snapshot.manifest_hash, run_id=str(run.pk), input_hash=run.input_hash,
        strategy_id=str(run.strategy_version_id), strategy_hash=snapshot.strategy_hash,
        calculator=dict(name=run.calculator_name, version=run.calculator_version),
        component_versions=compact['component_versions'], rule_versions=compact['rule_versions'],
        convention_hash=digest(json_text(json.loads(run.context_manifest)['conventions'])),
        window_hash=digest(json_text(p['windows'])), dependencies=dependencies))
    return manifest, rows, bodies


def _protected(groups, *, owner, reference, observations, bodies):
    try:
        identities = [UUID(g) for g in groups]
        if not identities or len(set(identities)) != len(identities) or PinRelease.objects.filter(group__in=identities).exists():
            return False
        pins = list(RetentionPin.objects.filter(group__in=identities))
        if {p.group for p in pins} != set(identities):
            return False
        generation = MarketState.objects.get(pk=1).protection_generation
        present = set()
        for pin in pins:
            if (pin.owner_id != owner or pin.reference != reference or
                    pin.pin_class != 'EXPLICIT_HISTORICAL_EVIDENCE' or not pin.durable or not pin.reason or
                    not 0 <= pin.protection_version <= generation):
                return False
            RetentionPolicy.objects.get(version=pin.policy_version).clean()
            identity = str(UUID(pin.target_identity)) if pin.target_kind == 'observation' else pin.target_identity
            present.add((pin.target_kind, identity))
        required = {('observation', i) for i in observations} | {('body', i) for i in bodies}
        return required <= present
    except _FAILURES:
        return False


def snapshot_replay_availability(snapshot, *, owner_id, store=None):
    row = _owned(snapshot, owner_id)
    validate_snapshot_integrity(row, owner_id=owner_id)
    try:
        manifest, observations, bodies = _requirements(row, store=store)
        for e in HistoricalReplayEvidence.objects.filter(snapshot=row, owner_id=owner_id):
            checked_manifest(e.dependency_manifest, e.manifest_hash)
            if (not HistoricalEvidenceRelease.objects.filter(evidence=e).exists() and e.dependency_manifest == manifest and
                    _protected(e.pin_groups, owner=OWNER, reference=str(e.pk), observations=observations, bodies=bodies)):
                return 'AVAILABLE'
        for e in ExactReplayEvidence.objects.filter(run_id=row.valuation_run_id):
            if _protected(e.pin_groups, owner=REPLAY_OWNER, reference=str(e.pk), observations=observations, bodies=bodies):
                return 'AVAILABLE'
    except _FAILURES:
        pass
    return 'UNAVAILABLE'


def pin_historical_replay(snapshot_id, *, owner_id, owners, authorization_reference, store=None):
    if not isinstance(authorization_reference, str) or not authorization_reference.strip() or len(authorization_reference) > 256:
        raise ValueError('EXPLICIT_HISTORICAL_EVIDENCE_REQUIRED')
    def write():
        register_owners(owners)
        row = _owned(snapshot_id, owner_id)
        validate_snapshot_integrity(row, owner_id=owner_id)
        try:
            manifest, observations, bodies = _requirements(row, store=store)
        except _FAILURES as exc:
            raise ValueError('RECOMPUTE_UNAVAILABLE') from exc
        identity = uuid4()
        # Existing pin_inputs protects normalized members AND necessary bodies
        # under the same writer lock as evidence publication.
        group = pin_inputs(OWNER, str(identity), tuple(r.pk for r in observations.values()),
            pin_class='EXPLICIT_HISTORICAL_EVIDENCE', reason=authorization_reference, durable=True)
        for body in sorted(bodies):
            _pin_body(OWNER, str(identity), body, pin_class='EXPLICIT_HISTORICAL_EVIDENCE',
                reason=authorization_reference, durable=True, group=group)
        groups = [str(group)]
        return HistoricalReplayEvidence.objects.create(pk=identity, owner_id=owner_id, snapshot=row,
            run_id=row.valuation_run_id, authorization_reference=authorization_reference,
            dependency_manifest=manifest, manifest_hash=digest(manifest), pin_groups=groups)
    return run_short_write(write)


def release_historical_evidence(evidence_id, *, owner_id, owners, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 512:
        raise ValueError('EXPLICIT_RELEASE_REASON_REQUIRED')
    def retire():
        e = HistoricalReplayEvidence.objects.get(pk=evidence_id, owner_id=owner_id)
        register_owners(owners)
        if not HistoricalEvidenceRelease.objects.filter(evidence=e).exists():
            HistoricalEvidenceRelease.objects.create(evidence=e, reason=reason)
        return e
    e = run_short_write(retire)
    # A crash after retirement leaves protection conservative. Repeating this
    # operation completes any outstanding per-group audited releases.
    for group in e.pin_groups:
        release_pin_group(UUID(group), OWNER, reason, owners)
    return e


def snapshot_evidence_availability(snapshot, *, owner_id, store=None):
    row = _owned(snapshot, owner_id)
    p = json.loads(row.input_manifest)
    leaves = [v['metadata'] for v in p['leaves'] if v['item_type'] == 'MARKET_EVIDENCE']
    if not leaves:
        return 'NOT_REQUIRED'
    try:
        for leaf in leaves:
            if leaf['model'] != 'observation':
                return 'UNAVAILABLE'
            observation = Observation.objects.get(pk=leaf['identity'])
            if digest(json_text(row_data(observation))) != leaf['digest']:
                return 'UNAVAILABLE'
            required = BodyReference.objects.filter(observation=observation).values_list('body_id', flat=True)
            for body in required:
                if store is None:
                    return 'UNAVAILABLE'
                store.read(body)
    except _FAILURES:
        return 'UNAVAILABLE'
    return 'AVAILABLE'
