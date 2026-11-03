"""Freshness explanations are immutable inputs, including for replay."""
import json

from tests.calculation.test_publication import publication_env, capture
from tests.collector.test_retention_foundation import env, market_template, add


def test_calendar_unknown_reason_survives_capture_and_reaches_risk_dependencies(publication_env):
    from pam.calculation.publication import calculate
    e = publication_env
    saved = capture(e, data_status='STALE', data_status_reason='CALENDAR_UNKNOWN')
    result = calculate(saved)
    issues = result.risk.data_evaluation.data_issues
    assert any(i.dependency_id == 'current' and i.reason == 'CALENDAR_UNKNOWN' for i in issues)
    assert json.loads(saved.manifest)['data_status_reason'] == 'CALENDAR_UNKNOWN'
    other = capture(e, data_status='STALE', data_status_reason='DISCLOSURE_OVERDUE')
    assert saved.context_hash != other.context_hash
    assert saved.input_hash != other.input_hash


def test_legacy_capture_omits_optional_reason_and_keeps_replay_compatible(publication_env):
    from pam.calculation.publication import calculate
    first = capture(publication_env, data_status='STALE')
    second = capture(publication_env, data_status='STALE', data_status_reason=None)
    assert 'data_status_reason' not in json.loads(first.manifest)
    assert first.context_hash == second.context_hash
    assert first.input_hash == second.input_hash
    assert calculate(first).risk.input_hash == calculate(second).risk.input_hash


def test_capture_conflict_overrides_an_incoming_calendar_reason(publication_env):
    e = publication_env
    first = add(e, value='1')
    add(e, value='2')
    saved = capture(e, observation_ids=(first.pk,), data_status='STALE', data_status_reason='CALENDAR_UNKNOWN')
    manifest = json.loads(saved.manifest)
    assert (manifest['data_status'], manifest['data_status_reason']) == ('CONFLICT', 'UNRESOLVED_CONFLICT')
