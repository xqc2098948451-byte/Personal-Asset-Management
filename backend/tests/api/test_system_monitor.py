from tests.api.test_managed_accounts import managed  # noqa: F401


def test_formal_monitor_excludes_retired_reference_lanes(managed, settings, tmp_path, monkeypatch):
    from pam.jobs import formal_collection_scope

    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _root: None)
    monkeypatch.setattr(formal_collection_scope, 'require_collection', lambda at:
                        formal_collection_scope.FormalMarketProfile(at, tmp_path))

    response = managed.get('/api/v1/system/health/', secure=True)
    assert response.status_code == 200, response.json()
    collectors = response.json()['data']['collectors']
    rows = {row['lane']: row for row in collectors['lanes']}
    assert len(collectors['lanes']) == len(rows) == 23
    assert rows['gold-announcements']['status'] == 'PENDING'
    assert {'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'}.isdisjoint(rows)
    assert 'gold-returns' in rows
    assert 'formal_reference_history' not in collectors


def test_legacy_intraday_scope_cannot_report_source_failures(monkeypatch):
    from django.utils import timezone
    from pam.api.daily_reference_health import reference_health
    from pam.market import intraday_reference_scope

    monkeypatch.setattr(intraday_reference_scope, 'enabled', lambda: True)
    state = reference_health(at=timezone.now())
    assert state['enabled'] is False
    assert state['status'] == 'SKIPPED'
    assert state['expected_count'] == state['item_count'] == 0
