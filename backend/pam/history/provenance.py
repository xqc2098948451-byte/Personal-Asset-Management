"""Historical selections from append-only account/strategy/WU021 publications.

Market evidence is inspected only inside immutable WU021 manifests. This module
does not import/query live observations, bodies, current pointers or source clients.
"""
from datetime import date, datetime, time, timedelta, timezone
import json

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, ObjectDoesNotExist

from pam.accounts.models import (AccountConfirmation, HoldingRevision, BondHoldingRevision,
    CashPositionRevision, DCAPlanRevision)
from pam.calculation.context import digest
from pam.calculation.inputs import row_data, market_leaf_business_date, legacy_market_leaf_business_date
from pam.calculation.models import ValuationRun, json_text
from pam.strategy.models import StrategyActivation
from pam.strategy.service import configuration

MODULES = ('bond', 'cash', 'equity', 'gold')


def strategy_at(owner_id, end, captured_at):
    # End is inclusive in Asia/Shanghai, represented as an exclusive UTC instant.
    cutoff = datetime.combine(end + timedelta(days=1), time(), tzinfo=timezone(timedelta(hours=8))).astimezone(timezone.utc)
    activation = StrategyActivation.objects.select_related('strategy_version').filter(
        effective_at__lt=cutoff, created_at__lt=cutoff, strategy_version__effective_at__lt=cutoff,
        strategy_version__created_at__lt=cutoff).order_by('-effective_at', '-id').first()
    if activation is None or activation.strategy_version.created_by_id not in (None, owner_id):
        return None
    version = activation.strategy_version
    configuration(version)  # Existing strategy hash validation, never current_strategy.
    return dict(id=str(version.pk), content_hash=version.content_hash, schema_version=version.schema_version,
        created_at=version.created_at.isoformat(),
        effective_at=version.effective_at.isoformat(), activation_id=str(activation.pk),
        activated_at=activation.created_at.isoformat(), activation_effective_at=activation.effective_at.isoformat())


def account_at(owner_id, end, captured_at):
    confirmations = []
    for module in MODULES:
        c = AccountConfirmation.objects.filter(owner_id=owner_id, module=module,
            as_of_date__lte=end, confirmed_at__lte=captured_at).first()
        if c:
            confirmations.append(dict(id=str(c.pk), module=module, as_of_date=c.as_of_date.isoformat(),
                confirmed_at=c.confirmed_at.isoformat(), content_hash=c.content_hash,
                generation=c.published_generation, source_kind=c.source_kind))
    accounts, archived_holdings = [], set()
    for model, field in ((HoldingRevision, 'holding'), (BondHoldingRevision, 'holding'),
            (CashPositionRevision, 'position'), (DCAPlanRevision, 'plan')):
        rows = model.objects.filter(confirmation__owner_id=owner_id, confirmation__confirmed_at__lte=captured_at,
            as_of_date__lte=end, created_at__lte=captured_at).select_related('confirmation', field).order_by(
                '-confirmation__published_generation', '-revision_id')
        seen = set()
        for row in rows:
            identity = getattr(row, field + '_id')
            if identity in seen:
                continue
            seen.add(identity)
            row.clean()
            entity = getattr(row, field)
            identity_owner = entity.owner_id
            if identity_owner != owner_id:
                raise ValueError('HISTORICAL_ACCOUNT_OWNER_MISMATCH')
            if model is HoldingRevision and row.operation == 'ARCHIVE':
                archived_holdings.add(entity.pk)
            if model is DCAPlanRevision and (row.removed or entity.holding_id in archived_holdings):
                # WU021 excludes a retired holding's DCA. Use the selected
                # historical revision, never the identity's current archived_at.
                continue
            accounts.append(dict(reference=row.reference.to_dict(), data=row_data(row),
                confirmed_at=row.confirmation.confirmed_at.isoformat(), module=row.confirmation.module))
            if len(accounts) > 2048:
                raise ValueError('HISTORICAL_ACCOUNT_BOUND_EXCEEDED')
    return confirmations, sorted(accounts, key=lambda a: json_text(a['reference']))


def _business_dates(value):
    if isinstance(value, list):
        for v in value:
            yield from _business_dates(v)
    elif isinstance(value, dict):
        for key, v in value.items():
            if key == 'as_of_date':
                yield date.fromisoformat(v['$date'] if isinstance(v, dict) else v)
            else:
                yield from _business_dates(v)


def eligible_publication(run, *, owner_id, end, captured_at, strategy, confirmations, accounts):
    """Return verified immutable evidence, or None when this exact run is ineligible."""
    if (strategy is None or run.owner_id != owner_id or str(run.strategy_version_id) != strategy['id'] or
            run.valuation_date != end or run.valuation_at > captured_at or run.created_at > captured_at):
        return None
    try:
        run.clean()
        p, compact = json.loads(run.input_manifest), json.loads(run.compact_manifest)
        if (compact['version'] != 'wu021-compact-v1' or p['owner_id'] != owner_id or p['strategy_id'] != strategy['id'] or
                p['strategy_hash'] != strategy['content_hash'] or compact['run_id'] != str(run.pk) or
                compact['strategy_version_id'] != strategy['id'] or compact['valuation_date'] != end.isoformat() or
                compact['context_hash'] != run.context_hash or compact['input_hash'] != run.input_hash or
                compact['calculator'] != dict(name=run.calculator_name, version=run.calculator_version)):
            return None
        expected_accounts = {json_text(a['reference']): a for a in accounts if a['data'].get('operation') != 'ARCHIVE'}
        if {json_text(a['reference']) for a in p['accounts']} != set(expected_accounts):
            return None
        for a in p['accounts']:
            if a['data'] != expected_accounts[json_text(a['reference'])]['data']:
                return None
        expected_confirmations = {c['module']: c for c in confirmations}
        if {c['module'] for c in p['confirmations']} != set(expected_confirmations):
            return None
        for c in p['confirmations']:
            if c['id'] != expected_confirmations[c['module']]['id']:
                return None
        if compact['accounts'] != [dict(reference=a['reference'], digest=digest(json_text(a))) for a in p['accounts']]:
            return None
        full = {(l['model'], l['identity']): l for l in p['market']}
        if len(full) != len(compact['leaves']):
            return None
        for leaf in compact['leaves']:
            original = full[(leaf['model'], leaf['identity'])]
            if leaf['digest'] != original['leaf_hash'] or digest(json_text(original['data'])) != leaf['digest']:
                return None
            day = market_leaf_business_date(original)
            if not day or date.fromisoformat(day) > end:
                return None
            if leaf['business_date'] != day:
                if leaf['business_date'] is not None or legacy_market_leaf_business_date(original) is not None:
                    return None
                # Legacy compact manifests omitted these dates. The new snapshot
                # cites the verified input without changing the stored publication.
                leaf['business_date'] = day
        if any(d > end for d in _business_dates(compact['date_vector'])):
            return None
        for window in compact['windows']:
            if date.fromisoformat(window['end']) > end:
                return None
        a = run.assessment
        a.clean()
        if (a.aggregate_hash != compact['summary']['aggregate_hash'] or
                a.investment_risk_status != compact['summary']['investment_risk_status'] or
                a.data_status != compact['summary']['data_status']):
            return None
        aggregate = json.loads(a.aggregate_manifest)
        expected_findings = {json_text(r[0]): r for r in aggregate['current_rules']}
        findings = list(a.findings.filter(lifecycle='CURRENT'))
        if (len(findings) != len(expected_findings) or len(findings) != a.coverage['total_current_rules'] or
                aggregate['data_evaluation'] != a.data_evaluation or aggregate['info_items'] != a.info_items):
            return None
        for finding in findings:
            key = dict(rule_id=finding.rule_id, rule_version=finding.rule_version,
                module=finding.module, scope=finding.scope)
            expected = expected_findings.get(json_text(key))
            if (expected is None or finding.input_hash != expected[1] or finding.status != expected[2] or
                    any(finding.payload['definition'][k] != v for k, v in key.items()) or
                    finding.payload['input_hash'] != finding.input_hash):
                return None
        metrics = list(run.metrics.order_by('metric_key'))
        if {m.metric_key for m in metrics} != set(compact['summary']['metrics']):
            return None
        for m in metrics:
            m.clean()
            summary = compact['summary']['metrics'][m.metric_key]
            if (summary != dict(value=None if m.value is None else {'$decimal': m.value}, state=m.state,
                    reason=m.not_evaluated_reason, unit=m.unit, input_hash=m.input_hash) or
                    (m.as_of_date is not None and m.as_of_date > end) or
                    any(d > end for d in _business_dates(m.input_dates))):
                return None
        return run, compact, metrics
    except (ValueError, KeyError, TypeError, AttributeError, LookupError, ValidationError, ObjectDoesNotExist):
        return None


def selection(owner_id, end, captured_at, run_id=None):
    get_user_model().objects.get(pk=owner_id)
    strategy = strategy_at(owner_id, end, captured_at)
    confirmations, accounts = account_at(owner_id, end, captured_at)
    candidates = ValuationRun.objects.filter(owner_id=owner_id, valuation_date=end,
        created_at__lte=captured_at, valuation_at__lte=captured_at).order_by('-valuation_at', '-created_at', '-id')
    if run_id is not None:
        # Explicit foreign/nonexistent runs are caller errors, never silently ignored.
        requested = ValuationRun.objects.get(pk=run_id, owner_id=owner_id)
        candidates = [requested]
    selected = None
    for run in candidates.iterator(chunk_size=32) if run_id is None else candidates:
        selected = eligible_publication(run, owner_id=owner_id, end=end, captured_at=captured_at,
            strategy=strategy, confirmations=confirmations, accounts=accounts)
        if selected:
            break
    token = digest(json_text(dict(strategy=strategy, confirmations=confirmations, accounts=accounts,
        run=None if not selected else dict(id=str(selected[0].pk), compact_hash=selected[0].compact_hash))))
    return dict(strategy=strategy, confirmations=confirmations, accounts=accounts, selected=selected, token=token)
