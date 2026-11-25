"""Evidence-bound domain preview/commit. No HTTP and no current-data fallback.

The v1 narrow snapshot correction copies named monetary account facts from exact
accepted historical revisions. It does not rerun valuation/risk or rewrite their
frozen results. Report corrections explicitly select frozen monthly views.
"""
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date
import json
from uuid import UUID

from django.core import signing

from pam.accounts.models import HoldingRevision, BondHoldingRevision, CashPositionRevision, DCAPlanRevision
from pam.calculation.context import digest
from pam.calculation.inputs import row_data
from pam.calculation.models import checked_manifest, json_text
from pam.core.transactions import run_short_write, require_short_write_transaction
from pam.core.values import require_utc, utc_now

from .models import MonthlySnapshot, HistoricalReport, SnapshotAmendment, ReportAmendment, HistoryCorrectionRun
from .reports import owned_report, validate_report_integrity, compose_report, monthly_content
from .snapshots import _owned, validate_snapshot_integrity, period_bounds

VERSIONS = dict(schema_version='wu023-correction-v1', canonicalization_version='sorted-ascii-json-v1',
    hash_algorithm_version='sha256-v1')
CORRECTION_VERSION = 'wu023-verified-facts-v1'


class AmendmentConflict(ValueError):
    pass


@dataclass(frozen=True)
class AccountFact:
    entity_type: str
    revision_id: str
    field: str


@dataclass(frozen=True)
class AmendmentPreview:
    owner_id: int
    artifact_kind: str
    original_artifact_id: str
    base_latest_amendment_id: str | None
    original_effective_view_hash: str
    original_strategy_bindings: dict
    proposed_corrected_payload: str
    proposed_correction_manifest: str
    correction_input_manifest: str
    correction_input_hash: str
    manifest_hash: str
    reason: str
    corrected_at: str
    status: str
    preview_hash: str
    token: str


def _artifact(kind, identity, owner_id):
    if kind == 'SNAPSHOT':
        row = _owned(identity, owner_id)
        validate_snapshot_integrity(row, owner_id=owner_id)
    elif kind == 'REPORT':
        row = owned_report(identity, owner_id)
        validate_report_integrity(row, owner_id=owner_id)
    else:
        raise ValueError('UNKNOWN_HISTORY_ARTIFACT')
    return row


def _strategies(row, kind):
    p = json.loads(row.payload)
    return {row.period: p['strategy']} if kind == 'SNAPSHOT' else p['strategy_bindings_by_period']


def _versions(row, kind):
    m = json.loads(row.input_manifest)
    publications = {row.period: m['publication']} if kind == 'SNAPSHOT' else m['versions_by_period']
    return ({p: v['calculator'] if v else None for p, v in publications.items()},
        {p: v['rule_versions'] if v else [] for p, v in publications.items()})


def _chain_model(kind):
    return (SnapshotAmendment, 'original_snapshot') if kind == 'SNAPSHOT' else (ReportAmendment, 'original_report')


def _binding(row):
    kind = 'SNAPSHOT' if isinstance(row, SnapshotAmendment) else 'REPORT'
    original = row.original_snapshot if kind == 'SNAPSHOT' else row.original_report
    return kind, original


def validate_correction_run(run):
    checked_manifest(run.input_manifest, run.input_hash)
    checked_manifest(run.output_manifest, run.output_hash)
    m = json.loads(run.output_manifest)
    original = _artifact(run.artifact_kind, run.artifact_id, run.owner_id)
    calculators, rules = _versions(original, run.artifact_kind)
    expected = dict(owner_id=run.owner_id, artifact_kind=run.artifact_kind, original_artifact_id=str(run.artifact_id),
        original_artifact_hash=run.original_artifact_hash, base_latest_amendment_id=(
            str(run.base_amendment_id) if run.base_amendment_id else None),
        original_strategy_bindings=run.original_strategy_bindings, correction_input_hash=run.input_hash,
        calculator_versions=calculators, rule_versions=rules, correction_version=CORRECTION_VERSION,
        replay_mode='VERIFIED_CORRECTION', calculation_reproduced=False,
        scope='EXPLICIT_VERIFIABLE_CORRECTION_INPUT', **VERSIONS)
    if (any(m.get(k) != v for k, v in expected.items()) or run.original_artifact_hash != original.payload_hash or
            run.original_strategy_bindings != _strategies(original, run.artifact_kind) or
            run.calculator_versions != calculators or run.rule_versions != rules or
            run.replay_mode != 'VERIFIED_CORRECTION' or any(getattr(run, k) != v for k, v in VERSIONS.items()) or
            json.loads(run.input_manifest) != m['evidence']):
        raise ValueError('CORRECTION_RUN_BINDING_MISMATCH')
    # Acceptance and independent reads must prove the actual correction facts,
    # not merely hashes of caller-supplied, mutually consistent JSON. Account
    # evidence is immutable business history and is never managed by market GC.
    if run.base_amendment_id is None:
        base_payload, base_hash = json.loads(original.payload), original.payload_hash
    else:
        model, field = _chain_model(run.artifact_kind)
        previous = model.objects.get(**{field: original}, pk=run.base_amendment_id, owner_id=run.owner_id)
        checked_manifest(previous.corrected_payload, previous.corrected_payload_hash)
        base_payload, base_hash = json.loads(previous.corrected_payload), previous.corrected_payload_hash
    evidence = json.loads(run.input_manifest)
    if run.artifact_kind == 'SNAPSHOT':
        expected_evidence = _fact_evidence(original, base_payload,
            tuple(AccountFact(**spec) for spec in evidence['specs']), run.owner_id)
        corrected = _apply_patches(base_payload, expected_evidence['patches'])
    else:
        expected_evidence = _frozen_report_evidence(original, base_payload, evidence, run.owner_id)
        corrected = _report_from_evidence(original, expected_evidence, run.owner_id)
    if expected_evidence != evidence:
        raise ValueError('CORRECTION_EVIDENCE_MISMATCH')
    if (m['original_effective_view_hash'] != base_hash or corrected == base_payload or
            digest(json_text(corrected)) != m['corrected_payload_hash']):
        raise ValueError('CORRECTION_OUTPUT_MISMATCH')
    corrected_strategies = ({original.period: corrected['strategy']} if run.artifact_kind == 'SNAPSHOT'
        else corrected['strategy_bindings_by_period'])
    if m['corrected_strategy_bindings'] != corrected_strategies:
        raise ValueError('CORRECTION_STRATEGY_MISMATCH')
    return True


def validate_amendment_record(row):
    kind, original = _binding(row)
    checked_manifest(row.corrected_payload, row.corrected_payload_hash)
    checked_manifest(row.correction_manifest, row.manifest_hash)
    run = row.correction_run
    validate_correction_run(run)
    prev = row.previous_amendment
    base = original.payload_hash if prev is None else prev.corrected_payload_hash
    m = json.loads(row.correction_manifest)
    if (row.owner_id != original.owner_id or run.owner_id != row.owner_id or
            run.artifact_kind != kind or run.artifact_id != original.pk or
            run.base_amendment_id != row.previous_amendment_id or
            run.output_manifest != row.correction_manifest or run.output_hash != row.manifest_hash or
            row.original_value_hash != base or m['original_effective_view_hash'] != base or
            m['corrected_payload_hash'] != row.corrected_payload_hash or m['reason'] != row.reason or
            m['corrected_at'] != row.corrected_at.isoformat() or
            row.original_strategy_bindings != _strategies(original, kind) or
            any(getattr(row, k) != v for k, v in VERSIONS.items())):
        raise ValueError('AMENDMENT_BINDING_MISMATCH')
    if prev is not None and (_binding(prev)[1].pk != original.pk or prev.owner_id != row.owner_id or
            row.corrected_at < prev.corrected_at):
        raise ValueError('AMENDMENT_PREVIOUS_MISMATCH')
    return True


def validate_amendment_chain(artifact, *, owner_id, artifact_kind):
    original = _artifact(artifact_kind, artifact, owner_id)
    model, field = _chain_model(artifact_kind)
    rows = list(model.objects.filter(**{field: original}).select_related('correction_run', 'previous_amendment'))
    by_prev = {a.previous_amendment_id: a for a in rows}
    if len(by_prev) != len(rows):
        raise ValueError('AMENDMENT_CHAIN_FORK')
    chain, previous, payload = [], None, json.loads(original.payload)
    while previous in by_prev:
        a = by_prev[previous]
        if a.pk in {v.pk for v in chain}:
            raise ValueError('AMENDMENT_CHAIN_CYCLE')
        validate_amendment_record(a)
        m = json.loads(a.correction_manifest)
        if artifact_kind == 'SNAPSHOT':
            corrected = _apply_patches(payload, m['evidence']['patches'])
        else:
            corrected = _report_from_evidence(original, m['evidence'], owner_id)
        if json_text(corrected) != a.corrected_payload:
            raise ValueError('AMENDMENT_EFFECTIVE_PAYLOAD_MISMATCH')
        payload, previous = corrected, a.pk
        chain.append(a)
    if len(chain) != len(rows):
        raise ValueError('AMENDMENT_CHAIN_DISCONNECTED')
    return chain


def effective_artifact(kind, identity, owner_id, *, include_chain=False):
    """Resolve one immutable chain observation; optionally return that same list."""
    row = _artifact(kind, identity, owner_id)
    chain = validate_amendment_chain(row, owner_id=owner_id, artifact_kind=kind)
    latest = chain[-1] if chain else None
    result = row, latest, json.loads(latest.corrected_payload if latest else row.payload)
    return (*result, chain) if include_chain else result


def _apply_patches(payload, patches):
    result = deepcopy(payload)
    seen = set()
    for patch in patches:
        path = patch['path']
        # Only a named scalar fact inside an already frozen account is mutable
        # in this correction version. Strategy, periods, status and calculations
        # cannot be changed through a generic JSON patch.
        if (len(path) != 4 or path[0] != 'accounts' or type(path[1]) is not int or path[1] < 0 or
                path[2] != 'data' or path[3] not in _FACT_FIELDS or tuple(path) in seen):
            raise ValueError('UNSUPPORTED_CORRECTION_PATH')
        seen.add(tuple(path))
        target = result['accounts'][path[1]]['data']
        if digest(json_text(target[path[3]])) != patch['original_hash'] or type(patch['value']) is not int:
            raise ValueError('CORRECTION_FACT_MISMATCH')
        target[path[3]] = patch['value']
    return result


_FACT_FIELDS = {'amount_minor', 'units_scaled', 'total_cost_minor', 'face_amount_minor'}
_FACT_MODELS = {'cash_position': (CashPositionRevision, 'position_id'),
    'holding': (HoldingRevision, 'holding_id'), 'bond_holding': (BondHoldingRevision, 'holding_id'),
    'dca_plan': (DCAPlanRevision, 'plan_id')}


def _fact_evidence(original, payload, facts, owner_id):
    if not isinstance(facts, tuple) or not facts or len(facts) > 32 or any(type(f) is not AccountFact for f in facts):
        raise ValueError('EXPLICIT_HISTORICAL_EVIDENCE_REQUIRED')
    patches, specs = [], []
    for fact in facts:
        if fact.entity_type not in _FACT_MODELS or fact.field not in _FACT_FIELDS:
            raise ValueError('EXPLICIT_HISTORICAL_EVIDENCE_REQUIRED')
        model, identity_field = _FACT_MODELS[fact.entity_type]
        revision = model.objects.get(pk=fact.revision_id, confirmation__owner_id=owner_id)
        revision.clean()
        data = row_data(revision)
        if (revision.as_of_date > original.period_end or revision.confirmation.as_of_date > original.period_end or
                data.get('operation') == 'ARCHIVE' or fact.field not in data or type(data[fact.field]) is not int):
            raise ValueError('CORRECTION_EVIDENCE_NOT_HISTORICAL')
        matches = [(i, a) for i, a in enumerate(payload['accounts']) if
            a['reference']['entity_type'] == revision.reference.entity_type and
            a['data'].get(identity_field) == data[identity_field]]
        if len(matches) != 1:
            raise ValueError('CORRECTION_ACCOUNT_IDENTITY_MISMATCH')
        i, account = matches[0]
        # New dated/account/denomination context is not a scalar correction.
        # Revision/audit identities may change; business context may not. In
        # particular, a face amount from different bond units, or a weekly DCA
        # amount effective in the future, is not evidence for the old scalar.
        audit_fields = {'revision_id', 'previous_revision_id', 'confirmation_id', 'operation',
            'source_reference', 'evidence_reference'}
        context_fields = (set(account['data']) | set(data)) - _FACT_FIELDS - audit_fields
        if any(account['data'].get(k) != data.get(k) for k in context_fields):
            raise ValueError('CORRECTION_ACCOUNT_CONTEXT_MISMATCH')
        patches.append(dict(path=['accounts', i, 'data', fact.field], value=data[fact.field],
            original_hash=digest(json_text(account['data'][fact.field])),
            provenance=dict(reference=revision.reference.to_dict(), revision_hash=digest(json_text(data)),
                confirmation_id=str(revision.confirmation_id), confirmation_hash=revision.confirmation.content_hash,
                source_kind=revision.confirmation.source_kind, source_version=revision.confirmation.schema_version,
                source_reference=data.get('source_reference'), evidence_reference=data.get('evidence_reference'),
                business_date=revision.as_of_date.isoformat(), semantic_identity=fact.entity_type + ':' + fact.field,
                unit='CNY_MINOR' if fact.field.endswith('_minor') else 'SCALED_UNITS',
                basis='ACCEPTED_HISTORICAL_ACCOUNT_FACT')))
        specs.append(asdict(fact))
    return dict(kind='ACCOUNT_FACTS', specs=specs, patches=patches,
        affected_calculations='FROZEN_ORIGINAL_RESULTS_NOT_RECOMPUTED')


def _report_from_evidence(original, evidence, owner_id):
    if evidence['kind'] != 'FROZEN_MONTHLY_VIEWS':
        raise ValueError('REPORT_EVIDENCE_KIND_MISMATCH')
    content = {}
    for source in evidence['sources']:
        s = _artifact('SNAPSHOT', source['snapshot_id'], owner_id)
        payload, amendment_hash = json.loads(s.payload), None
        if source['amendment_id'] is not None:
            chain = validate_amendment_chain(s, owner_id=owner_id, artifact_kind='SNAPSHOT')
            amendment = next((a for a in chain if str(a.pk) == source['amendment_id']), None)
            if amendment is None:
                raise ValueError('REPORT_SNAPSHOT_AMENDMENT_MISMATCH')
            payload, amendment_hash = json.loads(amendment.corrected_payload), amendment.manifest_hash
        summary = monthly_content(s, owner_id=owner_id, payload=payload,
            amendment_id=source['amendment_id'], amendment_hash=amendment_hash)
        if source != _report_source(summary) or s.period in content:
            raise ValueError('REPORT_SOURCE_VIEW_MISMATCH')
        content[s.period] = summary
    p, _ = compose_report(original.report_kind, original.report_start_period, original.report_end_period, content)
    original_p = json.loads(original.payload)
    # Original identities remain original; only explicitly selected monthly views
    # and coverage are recomposed. Per-period strategy is checked at its source.
    return p | {k: original_p[k] for k in ('owner_id', 'report_version', 'created_at', 'selection_hash')}


def _report_source(summary):
    return dict(snapshot_id=summary['snapshot_id'], amendment_id=summary['snapshot_amendment_id'],
        view_hash=digest(json_text(summary)), snapshot_manifest_hash=summary['snapshot_manifest_hash'],
        snapshot_payload_hash=summary['snapshot_payload_hash'], amendment_hash=summary['snapshot_amendment_hash'],
        input_root=summary['snapshot_input_root'], strategy=summary['strategy'], versions=summary['versions'],
        publication_versions=summary['publication_versions'], date_vector=summary['date_vector'])


def _report_evidence(original, payload, amendment_ids, include_new, owner_id):
    if type(include_new) is not bool or not isinstance(amendment_ids, tuple) or len(amendment_ids) > 12:
        raise ValueError('EXPLICIT_REPORT_EVIDENCE_REQUIRED')
    sources = {period: _report_source(v) for period, v in payload['periods'].items()}
    if include_new:
        for s in MonthlySnapshot.objects.filter(owner_id=owner_id, period__in=payload['missing_periods']).order_by('period'):
            summary = monthly_content(s, owner_id=owner_id)
            sources[s.period] = _report_source(summary)
    seen = set()
    for identity in amendment_ids:
        a = SnapshotAmendment.objects.get(pk=identity, owner_id=owner_id)
        s = a.original_snapshot
        if s.period not in payload['expected_periods'] or s.period in seen:
            raise ValueError('REPORT_CORRECTION_PERIOD_MISMATCH')
        seen.add(s.period)
        validate_amendment_chain(s, owner_id=owner_id, artifact_kind='SNAPSHOT')
        summary = monthly_content(s, owner_id=owner_id, payload=json.loads(a.corrected_payload),
            amendment_id=str(a.pk), amendment_hash=a.manifest_hash)
        sources[s.period] = _report_source(summary)
    return dict(kind='FROZEN_MONTHLY_VIEWS', sources=[sources[p] for p in sorted(sources)],
        requested_amendments=[str(v) for v in amendment_ids], include_new_snapshots=include_new)


def _frozen_report_evidence(original, base_payload, evidence, owner_id):
    """Verify the declared source set; never rediscover later monthly originals."""
    if type(evidence['include_new_snapshots']) is not bool or type(evidence['requested_amendments']) is not list:
        raise ValueError('CORRECTION_EVIDENCE_MISMATCH')
    expected = _report_evidence(original, base_payload, tuple(evidence['requested_amendments']), False, owner_id)
    sources = {_artifact('SNAPSHOT', s['snapshot_id'], owner_id).period: s for s in expected['sources']}
    for source in evidence['sources']:
        snapshot = _artifact('SNAPSHOT', source['snapshot_id'], owner_id)
        if snapshot.period not in sources:
            if not evidence['include_new_snapshots'] or source['amendment_id'] is not None:
                raise ValueError('CORRECTION_EVIDENCE_MISMATCH')
            sources[snapshot.period] = _report_source(monthly_content(snapshot, owner_id=owner_id))
    return expected | dict(sources=[sources[p] for p in sorted(sources)],
        include_new_snapshots=evidence['include_new_snapshots'])


def _preview_hash(values):
    return digest(json_text({k: v for k, v in values.items() if k not in ('token', 'preview_hash')}))


def _preview(kind, identity, owner_id, *, reason, corrected_at, facts=(), amendment_ids=(),
        include_new=False, requires_recompute=False):
    row, latest, payload = effective_artifact(kind, identity, owner_id)
    if not isinstance(reason, str) or len(reason) > 512 or type(requires_recompute) is not bool:
        raise ValueError('INVALID_CORRECTION_REQUEST')
    corrected_at = require_utc(corrected_at)
    if latest and corrected_at < latest.corrected_at:
        raise ValueError('CORRECTION_TIME_PRECEDES_BASE')
    calculators, rules = _versions(row, kind)
    evidence, corrected = {}, payload
    status = 'RECOMPUTE_UNAVAILABLE' if requires_recompute else 'READY'
    if not requires_recompute:
        if kind == 'SNAPSHOT':
            evidence = _fact_evidence(row, payload, facts, owner_id)
            corrected = _apply_patches(payload, evidence['patches'])
        else:
            evidence = _report_evidence(row, payload, amendment_ids, include_new, owner_id)
            corrected = _report_from_evidence(row, evidence, owner_id)
        if corrected == payload:
            raise ValueError('NO_VERIFIED_CORRECTION_CHANGE')
    base = latest.corrected_payload_hash if latest else row.payload_hash
    inputs, output = json_text(evidence), json_text(corrected)
    m = dict(owner_id=owner_id, artifact_kind=kind, original_artifact_id=str(row.pk),
        original_artifact_hash=row.payload_hash, base_latest_amendment_id=str(latest.pk) if latest else None,
        original_effective_view_hash=base, original_strategy_bindings=_strategies(row, kind),
        corrected_payload_hash=digest(output), evidence=evidence, correction_input_hash=digest(inputs),
        calculator_versions=calculators, rule_versions=rules, correction_version=CORRECTION_VERSION,
        replay_mode='VERIFIED_CORRECTION', scope='EXPLICIT_VERIFIABLE_CORRECTION_INPUT',
        calculation_reproduced=False, corrected_at=corrected_at.isoformat(), reason=reason, **VERSIONS)
    m['corrected_strategy_bindings'] = ({row.period: corrected['strategy']} if kind == 'SNAPSHOT'
        else corrected['strategy_bindings_by_period'])
    manifest = json_text(m)
    values = dict(owner_id=owner_id, artifact_kind=kind, original_artifact_id=str(row.pk),
        base_latest_amendment_id=m['base_latest_amendment_id'], original_effective_view_hash=base,
        original_strategy_bindings=m['original_strategy_bindings'], proposed_corrected_payload=output,
        proposed_correction_manifest=manifest, correction_input_manifest=inputs,
        correction_input_hash=digest(inputs), manifest_hash=digest(manifest), reason=reason,
        corrected_at=corrected_at.isoformat(), status=status)
    h = _preview_hash(values)
    return AmendmentPreview(**values, preview_hash=h, token=signing.Signer(salt='wu023-amendment').sign(h))


def preview_snapshot_amendment(*, owner_id, snapshot_id, corrections=(), reason='', requires_recompute=False, clock=utc_now):
    return _preview('SNAPSHOT', snapshot_id, owner_id, facts=corrections, reason=reason,
        requires_recompute=requires_recompute, corrected_at=clock())


def preview_report_amendment(*, owner_id, report_id, snapshot_amendment_ids=(), include_new_snapshots=False,
        reason='', requires_recompute=False, clock=utc_now):
    return _preview('REPORT', report_id, owner_id, amendment_ids=snapshot_amendment_ids,
        include_new=include_new_snapshots, reason=reason, requires_recompute=requires_recompute, corrected_at=clock())


def _commit_in_transaction(preview, owner_id, token, kind):
    require_short_write_transaction()
    from django.core.exceptions import PermissionDenied
    from pam.authentication import managed_accounts
    if managed_accounts.enabled() and not managed_accounts.active_investor(owner_id):
        raise PermissionDenied()
    if type(preview) is not AmendmentPreview or owner_id != preview.owner_id:
        raise ValueError('PREVIEW_OWNER_MISMATCH')
    values = asdict(preview)
    try:
        verified = signing.Signer(salt='wu023-amendment').unsign(token)
    except signing.BadSignature:
        raise ValueError('PREVIEW_TOKEN_MISMATCH') from None
    if preview.artifact_kind != kind or preview.token != token or verified != _preview_hash(values) or verified != preview.preview_hash:
        raise ValueError('PREVIEW_BINDING_MISMATCH')
    if preview.status != 'READY':
        raise ValueError('RECOMPUTE_UNAVAILABLE')
    row, latest, _ = effective_artifact(kind, preview.original_artifact_id, owner_id)
    if (str(latest.pk) if latest else None) != preview.base_latest_amendment_id:
        raise AmendmentConflict('AMENDMENT_CHAIN_CONFLICT')
    evidence = json.loads(preview.correction_input_manifest)
    from datetime import datetime
    rebuilt = _preview(kind, row.pk, owner_id, reason=preview.reason,
        corrected_at=datetime.fromisoformat(preview.corrected_at),
        facts=tuple(AccountFact(**f) for f in evidence.get('specs', ())),
        amendment_ids=tuple(evidence.get('requested_amendments', ())), include_new=evidence.get('include_new_snapshots', False))
    if rebuilt.preview_hash != preview.preview_hash:
        raise ValueError('CORRECTION_EVIDENCE_CHANGED')
    m = json.loads(preview.proposed_correction_manifest)
    run = HistoryCorrectionRun.objects.create(owner_id=owner_id, artifact_kind=kind, artifact_id=row.pk,
        original_strategy_bindings=preview.original_strategy_bindings, original_artifact_hash=row.payload_hash,
        base_amendment_id=preview.base_latest_amendment_id, input_manifest=preview.correction_input_manifest,
        input_hash=preview.correction_input_hash, calculator_versions=m['calculator_versions'],
        rule_versions=m['rule_versions'], output_manifest=preview.proposed_correction_manifest,
        output_hash=preview.manifest_hash, replay_mode='VERIFIED_CORRECTION')
    model, field = _chain_model(kind)
    amendment = model.objects.create(**{field: row}, owner_id=owner_id, correction_run=run,
        previous_amendment_id=preview.base_latest_amendment_id, corrected_at=rebuilt.corrected_at,
        reason=preview.reason, original_value_hash=preview.original_effective_view_hash,
        corrected_payload=preview.proposed_corrected_payload, corrected_payload_hash=m['corrected_payload_hash'],
        correction_manifest=preview.proposed_correction_manifest, manifest_hash=preview.manifest_hash,
        original_strategy_bindings=preview.original_strategy_bindings)
    validate_amendment_chain(row, owner_id=owner_id, artifact_kind=kind)
    return amendment


def commit_snapshot_amendment(preview, *, owner_id, token):
    return run_short_write(lambda: commit_snapshot_amendment_in_transaction(preview, owner_id=owner_id, token=token))


def commit_report_amendment(preview, *, owner_id, token):
    return run_short_write(lambda: commit_report_amendment_in_transaction(preview, owner_id=owner_id, token=token))


def commit_snapshot_amendment_in_transaction(preview, *, owner_id, token):
    return _commit_in_transaction(preview, owner_id, token, 'SNAPSHOT')


def commit_report_amendment_in_transaction(preview, *, owner_id, token):
    return _commit_in_transaction(preview, owner_id, token, 'REPORT')
