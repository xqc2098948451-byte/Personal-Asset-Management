from datetime import timedelta
from unittest.mock import MagicMock

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.test import Client
from django.utils import timezone

from pam.api import system_health
from pam.authentication.models import LoginAttempt
from pam.calculation.context import digest
from pam.calculation.models import CurrentAssessment, InputCapture, RiskAssessment, ValuationRun
from pam.history.models import DailyAssetSnapshot
from pam.strategy.models import StrategyVersion
from tests.api.test_managed_accounts import managed
from tests.conftest import synthetic_auth_key
from tests.strategy_conftest import strategy_disk


def test_formal_monitor_privacy_coverage_and_per_request_metadata(managed, settings):
    from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent

    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    now = timezone.now()
    strategy = StrategyVersion.objects.get(source='INITIAL')
    owners = []
    for index in range(6):
        owner = get_user_model().objects.create(username=f'private-investor-{index}')
        account = ManagedAccount.objects.create(user=owner, state=ManagedAccount.ACTIVE, activated_at=now)
        day = now.date() - timedelta(days=index)
        facts = dict(owner=owner, strategy_version=strategy, valuation_at=now, valuation_date=day,
            context_manifest='{}', context_hash=digest('{}'), input_hash=digest('{}'))
        capture = InputCapture.objects.create(**facts, generation=1, manifest='{}')
        run = ValuationRun.objects.create(**facts, capture=capture, data_generation=1, calculator_name='test',
            calculator_version='1', input_manifest='{}', compact_manifest='{}', compact_hash=digest('{}'))
        assessment = RiskAssessment.objects.create(run=run, strategy_version=strategy,
            investment_risk_status='NOT_EVALUATED', data_status='MISSING', coverage={}, data_evaluation={},
            known_findings=[], unknown_rules=[], not_applicable_rules=[], info_items=[], rebalance={},
            aggregate_manifest='{}', aggregate_hash=digest('{}'))
        CurrentAssessment.objects.create(owner=owner, assessment=assessment)
        owners.append((owner, day))
        if index < 3:
            ManagedAccountEvent.objects.create(account=account, action='ACTIVATED')
        DailyAssetSnapshot.objects.create(owner=owner, business_date=day - timedelta(days=1), total_assets='987654321.01')
        LoginAttempt.objects.create(dimension='ip', identifier=f'private-bucket-{index}', failures=1,
            last_attempt_at=now, cooldown_until=now + timedelta(minutes=5) if index < 3 else now)

    def fetch(query=''):
        response = managed.get('/api/v1/system/health/' + query, secure=True)
        assert response.status_code == 200, response.json()
        assert not any(value in response.content.decode() for value in ('private-investor', 'private-bucket', '987654321.01'))
        return response.json()

    first = fetch()
    collectors = first['data']['collectors']
    assert 'channel_groups' in collectors
    assert {'fmsa_sync', 'email_alerts'} <= {r['identifier'] for r in collectors['sources']} <= {
        'fmsa_sync', 'email_alerts', 'EID_PRODUCT_SUMMARIES'}
    assert first['data']['database']['connections'] is None
    assert first['data']['formal_business']['daily_snapshot'] == {
        'status': 'UNKNOWN', 'reason': 'PRIVACY_THRESHOLD', 'missing': None}
    assert first['data']['security_audit'] == dict(pending_accounts=0, disabled_accounts=0,
        accounts_changed_24h=4, account_cooldowns=None, ip_cooldowns=3)
    assert first['api_health']['cache_hit'] is False and first['api_health']['elapsed_ms'] >= 0
    cached = fetch()
    assert cached['data'] == first['data'] and cached['api_health']['cache_hit'] is True

    for start, end, status, reason, missing in (
        (0, 3, 'PARTIAL', 'DAILY_SNAPSHOT_MISSING', 3), (3, 6, 'HEALTHY', None, 0),
    ):
        for owner, day in owners[start:end]:
            DailyAssetSnapshot.objects.create(owner=owner, business_date=day)
        refreshed = fetch('?refresh=1')
        assert refreshed['api_health']['cache_hit'] is False
        assert refreshed['data']['formal_business']['daily_snapshot'] == dict(status=status, reason=reason, missing=missing)


def test_formal_calendar_reuses_public_evidence_with_admin_authorization(managed, settings):
    settings.ENVIRONMENT = 'formal'
    path = '/api/v1/system/settings/?calendar=1'
    assert Client().get(path, secure=True).status_code == 403
    assert managed.get('/api/v1/calendars/', secure=True).status_code == 403
    response = managed.get(path, secure=True)
    assert response.status_code == 200, response.json()
    assert response.json()['schema_version'] == 'trading-calendars-read-v1'
    assert response.json()['data']['groups']
    assert response['Cache-Control'] == 'no-store'
    assert managed.get(path + '&calendar=1', secure=True).status_code == 400


def test_connection_metrics_are_postgresql_only_and_optional_on_error(monkeypatch):
    connection = MagicMock(vendor='sqlite')
    monkeypatch.setattr(system_health, 'connection', connection)
    assert system_health.database_connections() is None
    connection.cursor.assert_not_called()
    connection.vendor = 'postgresql'
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (5, 2, 1)
    assert system_health.database_connections() == {'total': 5, 'active': 2, 'waiting': 1}
    sql = cursor.execute.call_args.args[0]
    assert 'pg_catalog.pg_stat_activity' in sql and 'datname = current_database()' in sql
    assert "state = 'active' AND wait_event IS NOT NULL" in sql
    cursor.execute.side_effect = DatabaseError('stats unavailable')
    assert system_health.database_connections() is None

