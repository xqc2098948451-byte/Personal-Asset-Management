from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections, close_old_connections

from tests.history.helpers import env, market_template, history_env, snapshot, confirmations


def test_simultaneous_initial_capture_returns_exactly_one_original(history_env, monkeypatch):
    from pam.history import snapshots
    from pam.history.models import MonthlySnapshot
    e = history_env
    original = snapshots._prepare
    barrier = Barrier(2)
    def prepare(*a, **k):
        result = original(*a, **k)
        barrier.wait(timeout=15)
        return result
    monkeypatch.setattr(snapshots, '_prepare', prepare)
    def capture():
        close_old_connections()
        try:
            return snapshot(e)
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: capture(), range(2)))
    assert len({r.snapshot.pk for r in results}) == MonthlySnapshot.objects.count() == 1
    assert {r.status for r in results} == {'CREATED', 'EXISTING'}


def test_new_confirmation_between_prepare_and_publish_is_reselected(history_env, monkeypatch):
    from pam.history import snapshots
    from pam.history.models import MonthlySnapshot
    original = snapshots._prepare
    calls = []
    def prepare(*a, **k):
        result = original(*a, **k)
        if not calls:
            calls.append(True)
            confirmations(history_env)
        return result
    monkeypatch.setattr(snapshots, '_prepare', prepare)
    result = snapshot(history_env)
    assert result.status == 'CREATED' and MonthlySnapshot.objects.count() == 1
    assert snapshot(history_env).status == 'EXISTING'
