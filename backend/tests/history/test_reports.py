"""WU023 frozen report contract; all data is synthetic."""
from copy import copy
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from tests.history.helpers import env, market_template, history_env, snapshot, cash, historical_run


def report(e, **changes):
    from pam.history.reports import publish_report
    return publish_report(**(dict(owner_id=e['owner'].pk, report_kind='SEMIANNUAL',
        report_start_period='2026-05', report_end_period='2026-10') | changes))


@pytest.mark.parametrize('kind,start,end,count', [('SEMIANNUAL', '2026-05', '2026-10', 6),
    ('SEMIANNUAL', '2025-11', '2026-04', 6), ('ANNUAL', '2025-11', '2026-10', 12)])
def test_expected_periods_are_explicit_consecutive_months(history_env, kind, start, end, count):
    row = report(history_env, report_kind=kind, report_start_period=start, report_end_period=end).report
    p, m = json.loads(row.payload), json.loads(row.input_manifest)
    assert len(m['expected_periods']) == p['expected_snapshot_count'] == count
    assert m['expected_periods'][0] == start and m['expected_periods'][-1] == end
    assert m['missing_periods'] == m['expected_periods']
    assert p['coverage_status'] == 'INCOMPLETE' and p['present_snapshot_count'] == 0
    assert p['attribution'] == 'NO_INVESTMENT_RETURN_ATTRIBUTION'


@pytest.mark.parametrize('kind,start,end', [('SEMIANNUAL', '2026-01', '2026-05'),
    ('SEMIANNUAL', '2026-01', '2026-07'), ('ANNUAL', '2026-01', '2026-11'),
    ('ANNUAL', '2026-01', '2027-01'), ('H1', '2026-01', '2026-06'),
    ('SEMIANNUAL', '2026-5', '2026-10'), ('ANNUAL', '2026-10', '2025-11')])
def test_invalid_period_ranges_rejected(history_env, kind, start, end):
    with pytest.raises(ValueError):
        report(history_env, report_kind=kind, report_start_period=start, report_end_period=end)


def test_present_incomplete_snapshot_is_not_a_missing_month(history_env):
    s = snapshot(history_env).snapshot
    row = report(history_env).report
    p, m = json.loads(row.payload), json.loads(row.input_manifest)
    assert p['present_snapshot_count'] == 1 and p['expected_snapshot_count'] == 6
    assert m['missing_periods'] == ['2026-05', '2026-06', '2026-07', '2026-08', '2026-09']
    assert p['periods']['2026-10']['snapshot_id'] == str(s.pk)
    assert p['periods']['2026-10']['snapshot_coverage_status'] == 'INCOMPLETE'
    assert p['coverage_status'] == 'INCOMPLETE'


def test_same_report_retry_idempotent_and_late_snapshot_requires_amendment(history_env):
    a = report(history_env)
    b = report(history_env)
    assert b.status == 'EXISTING' and a.report.pk == b.report.pk
    frozen = (a.report.payload_hash, a.report.manifest_hash)
    snapshot(history_env)
    c = report(history_env)
    assert c.status == 'REPORT_AMENDMENT_REQUIRED' and c.report.pk == a.report.pk
    c.report.refresh_from_db()
    assert frozen == (c.report.payload_hash, c.report.manifest_hash)


def test_report_only_reads_immutable_history(history_env, monkeypatch):
    from pam.market.models import Observation, RawBody
    from pam.accounts.models import CashPosition, CashPositionRevision
    from pam.calculation.models import CurrentAssessment
    from pam.strategy.models import StrategyActivation
    from pam.history.reports import validate_report_integrity
    cash(history_env)
    historical_run(history_env)
    s = snapshot(history_env).snapshot
    def forbidden(*a, **k):
        pytest.fail('Report must only consume frozen monthly history')
    for model in (Observation, RawBody, CashPosition, CashPositionRevision, CurrentAssessment, StrategyActivation):
        for method in ('get', 'filter', 'all'):
            monkeypatch.setattr(model.objects, method, forbidden)
    r = report(history_env).report
    assert json.loads(r.payload)['periods']['2026-10']['frozen_payload'] == json.loads(s.payload)
    assert validate_report_integrity(r, owner_id=history_env['owner'].pk)


@pytest.mark.parametrize('field', ['input_root', 'payload_hash', 'manifest_hash', 'selection_hash', 'coverage_status'])
def test_report_integrity_checks_all_bindings(history_env, field):
    from pam.history.reports import validate_report_integrity
    row = copy(report(history_env).report)
    setattr(row, field, 'tampered')
    with pytest.raises(Exception):
        validate_report_integrity(row, owner_id=history_env['owner'].pk)


def test_report_owner_isolation(history_env):
    from pam.history.models import HistoricalReport
    from pam.history.reports import validate_report_integrity
    row = report(history_env).report
    with pytest.raises(HistoricalReport.DoesNotExist):
        validate_report_integrity(row, owner_id=history_env['owner'].pk + 1)


def append_strategy(e, when, value='0.60'):
    from pam.core.transactions import run_short_write, bump_generation
    from pam.strategy.models import StrategyVersion, StrategyActivation
    from pam.strategy.service import configuration, _write_parameters_and_goal, current_activation
    from pam.strategy.schema import normalize_candidate, content_hash
    parent = current_activation()
    candidate = configuration(parent.strategy_version)
    candidate['parameters']['allocation.equity.upper']['value'] = value
    candidate = normalize_candidate(candidate)
    def write():
        version = StrategyVersion.objects.create(parent_version=parent.strategy_version, schema_version=candidate['schema_version'],
            content_hash=content_hash(candidate), created_at=when, effective_at=when,
            change_summary={'kind': 'USER_CHANGE', 'changes': []}, source='USER_CHANGE',
            created_by=e['owner'], preview_id=uuid4(), idempotency_key=str(uuid4()), request_hash='1'*64,
            published_generation=bump_generation())
        _write_parameters_and_goal(version, candidate)
        StrategyActivation.objects.create(strategy_version=version, previous_activation=parent,
            effective_at=when, created_at=when)
        return version
    return run_short_write(write)


def test_multi_strategy_bindings_preserved_and_current_strategy_cannot_rewrite_history(history_env):
    e = history_env
    a = snapshot(e).snapshot
    b_strategy = append_strategy(e, datetime(2026, 11, 1, tzinfo=timezone.utc))
    b = snapshot(e, period='2026-11', clock=lambda: datetime(2026, 12, 6, tzinfo=timezone.utc)).snapshot
    r = report(e, report_start_period='2026-10', report_end_period='2027-03').report
    p = json.loads(r.payload)
    assert p['strategy_bindings_by_period']['2026-10']['id'] == str(a.strategy_version_id)
    assert p['strategy_bindings_by_period']['2026-11']['id'] == str(b_strategy.pk) == str(b.strategy_version_id)
    assert a.strategy_hash != b.strategy_hash
    append_strategy(e, datetime(2026, 12, 1, tzinfo=timezone.utc), value='0.61')
    again = report(e, report_start_period='2026-10', report_end_period='2027-03')
    assert again.status == 'EXISTING' and again.report.payload == r.payload


@pytest.mark.parametrize('kind,end,count', [('SEMIANNUAL', '2027-03', 6), ('ANNUAL', '2027-09', 12)])
def test_every_expected_complete_month_required_for_complete_report(kind, end, count):
    # Pure coverage composition receives contract summaries. This does not publish
    # fabricated MonthlySnapshots or relax any WU021/WU022 eligibility semantics.
    from pam.history.reports import expected_periods, compose_report
    periods = expected_periods(kind, '2026-10', end)
    content = {p: dict(snapshot_id=str(uuid4()), snapshot_manifest_hash='a'*64, snapshot_payload_hash='b'*64,
        snapshot_input_root='c'*64, snapshot_coverage_status='COMPLETE', strategy=None, publication_versions=None,
        date_vector=[], snapshot_amendment_id=None, snapshot_amendment_hash=None) for p in periods}
    p, m = compose_report(kind, '2026-10', end, {k: v for k, v in content.items() if k != periods[-1]})
    assert p['present_snapshot_count'] == count - 1 and p['coverage_status'] == 'INCOMPLETE'
    assert p['missing_periods'] == [periods[-1]]
    p, m = compose_report(kind, '2026-10', end, content)
    assert p['present_snapshot_count'] == count and p['coverage_status'] == 'COMPLETE'
