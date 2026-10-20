"""Real SQLite file and separate interpreters; no threads pretending to be processes."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from pam.market import source_policy as p
from pam.market.models import SourceRefreshAttempt, SourceRefreshState

WORKER = Path(__file__).resolve().parents[1] / 'source_refresh_worker.py'
NOW = datetime(2026, 10, 19, 1, tzinfo=timezone.utc)


@pytest.fixture
def database(strategy_disk):
    p.configure_policy('bond_refresh', expected_version=1, enabled=True)
    return strategy_disk


def child(database, args, *, cwd=None):
    env = dict(os.environ)
    env['PAM_DB_PATH'] = str(database)
    env.pop('PAM_AUTH_DB_PATH', None)
    return subprocess.Popen([sys.executable, str(WORKER), *args], cwd=cwd, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(process, *, expected=0):
    stdout, stderr = process.communicate(timeout=30)
    assert process.returncode == expected, (process.returncode, stdout, stderr)
    assert not stderr, stderr
    return json.loads(stdout) if stdout.strip() else None


def race(database, tmp_path, action, extra=()):
    barrier = tmp_path / 'go'
    processes = []
    for i in range(2):
        cwd = tmp_path / f'different-cwd-{i}'
        cwd.mkdir()
        ready = tmp_path / f'ready-{i}'
        processes.append(child(database, ['--action', action, '--barrier', str(barrier), '--ready', str(ready), *extra], cwd=cwd))
    end = time.monotonic() + 20
    while not all((tmp_path / f'ready-{i}').exists() for i in range(2)):
        assert time.monotonic() < end, 'Children did not reach the actual process barrier'
        time.sleep(.01)
    barrier.write_text('go', encoding='ascii')
    return [finish(process) for process in processes]


def test_two_processes_different_cwd_cannot_consume_same_opportunity(database, tmp_path):
    results = race(database, tmp_path, 'reserve')
    assert sorted(r['status'] for r in results) == ['OK', 'REJECTED']
    assert SourceRefreshAttempt.objects.count() == 1
    assert SourceRefreshState.objects.get(pk='policy:bond_refresh').payload['consumed_count'] == 1
    assert SourceRefreshState.objects.get(pk='policy:fund_refresh').payload['consumed_count'] == 0


def test_reconstructed_attempt_in_two_actual_processes_has_only_one_claim(database, tmp_path):
    coordinator = p.SourceCoordinator(clock=lambda: p.ClockSample(NOW, 1000))
    attempt = coordinator.acquire_one_shot('CHINABOND_ABC_0002')
    results = race(database, tmp_path, 'claim', ['--attempt', str(attempt.opportunity_id)])
    assert sorted(r['status'] for r in results) == ['OK', 'REJECTED']
    assert SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id).phase == 'CLAIMED'
    assert SourceRefreshState.objects.get(pk='policy:bond_refresh').payload['metrics']['claimed'] == 1


@pytest.mark.parametrize('stage,spent,phase', [
    ('before_reserve_commit', 0, None),
    ('after_reserve_commit', 1, 'RESERVED'),
    ('before_claim', 1, 'RESERVED'),
    ('after_claim', 1, 'CLAIMED'),
    ('before_completion_commit', 1, 'CLAIMED'),
    ('after_completion_commit', 1, 'COMPLETED'),
])
def test_actual_process_crash_matrix_has_no_refund_or_free_without_debt(database, stage, spent, phase):
    finish(child(database, ['--action', 'crash', '--stage', stage]), expected=71)
    assert SourceRefreshAttempt.objects.count() == spent
    if phase:
        assert SourceRefreshAttempt.objects.get().phase == phase
    state = SourceRefreshState.objects.get(pk='policy:bond_refresh')
    if phase == 'COMPLETED':
        assert state.status == 'READY' and state.payload['interval_seconds'] == 3600
        with pytest.raises(p.PolicyRejected, match='DEBT'):
            p.SourceCoordinator(clock=lambda: p.ClockSample(NOW + timedelta(hours=2), 900000)).acquire_one_shot('CHINABOND_ABC_0002')
    elif spent:
        assert state.status == 'PENDING' and state.payload['consumed_count'] == 1
        with pytest.raises(p.PolicyRejected, match='PENDING'):
            p.SourceCoordinator(clock=lambda: p.ClockSample(NOW + timedelta(days=7), 2000)).acquire_one_shot('CHINABOND_ABC_0002')
    else:
        assert state.status == 'READY' and state.payload['consumed_count'] == 0
        assert p.SourceCoordinator(clock=lambda: p.ClockSample(NOW, 1000)).acquire_one_shot('CHINABOND_ABC_0002')


@pytest.mark.parametrize('epoch', [1, 900000000])
def test_new_interpreter_reanchors_complete_debt_without_foreign_monotonic_comparison(database, epoch):
    coordinator = p.SourceCoordinator(clock=lambda: p.ClockSample(NOW, 1000))
    attempt = coordinator.acquire_one_shot('CHINABOND_ABC_0002')
    coordinator._claim_send(attempt)
    coordinator._complete(attempt, outcome='OK', feedback=(), wire=None)
    result = finish(child(database, ['--action', 'reserve', '--utc', (NOW + timedelta(hours=2)).isoformat(), '--mono', str(epoch)]))
    assert result == {'status': 'REJECTED', 'reason': 'DEBT'}
    assert SourceRefreshAttempt.objects.count() == 1


def test_missing_configured_application_database_does_not_bootstrap_a_new_budget(database, tmp_path):
    missing = tmp_path / 'absent.sqlite3'
    result = finish(child(missing, ['--action', 'reserve']))
    assert result == {'status': 'REJECTED', 'reason': 'PERSISTENCE'}
    assert not missing.exists()
