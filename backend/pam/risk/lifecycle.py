"""Append resolution events; never rewrite the previous assessment's findings."""
import json

from pam.calculation.assessment import packed
from pam.calculation.models import Finding, ResolvedRiskEvent

REASONS = ('MARKET_RECOVERED', 'ACCOUNT_UPDATED', 'STRATEGY_SUPERSEDED')


def resolution_reason(previous_run, new_run):
    if previous_run.strategy_version_id != new_run.strategy_version_id:
        return 'STRATEGY_SUPERSEDED'
    old, new = json.loads(previous_run.input_manifest), json.loads(new_run.input_manifest)
    if (old['accounts'], old['confirmations']) != (new['accounts'], new['confirmations']):
        return 'ACCOUNT_UPDATED'
    return 'MARKET_RECOVERED'


def append_findings(assessment, evaluations, *, payloads=None):
    payloads = payloads if payloads is not None else tuple(packed(r) for r in evaluations)
    return tuple(Finding.objects.create(assessment=assessment, rule_id=r.rule_id, rule_version=r.rule_version,
        module=r.module, scope=r.scope, lifecycle=r.lifecycle, status=r.status, payload=payload, input_hash=r.input_hash)
        for r, payload in zip(evaluations, payloads, strict=True))


def append_resolutions(previous, assessment):
    if previous is None:
        return ()
    reason = resolution_reason(previous.run, assessment.run)
    def key(f):
        return f.rule_id, f.rule_version, f.module, f.scope
    active = {key(f) for f in assessment.findings.filter(lifecycle='CURRENT', status__in=('RED', 'YELLOW', 'NOT_EVALUATED'))}
    events = []
    for old in previous.findings.filter(lifecycle='CURRENT', status__in=('RED', 'YELLOW', 'NOT_EVALUATED')):
        if reason == 'STRATEGY_SUPERSEDED' or key(old) not in active:
            event, _ = ResolvedRiskEvent.objects.get_or_create(previous_finding=old, new_assessment=assessment,
                reason=reason)
            events.append(event)
    return tuple(events)
