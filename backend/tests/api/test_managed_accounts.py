from datetime import timedelta
from hashlib import sha256

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone


ADMIN_PASSWORD = 'Candidate administrator secret 31!'
INVESTOR_PASSWORD = 'Candidate personal passphrase 43!'
ACCOUNTS = '/api/v1/admin/accounts/'


@pytest.fixture
def managed(strategy_disk, settings, monkeypatch, request):
    from pam.api.system import clear_formal_health_cache
    clear_formal_health_cache()
    request.addfinalizer(clear_formal_health_cache)
    settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, 'pam.managed_accounts']
    settings.PAM_MANAGED_ACCOUNTS = True
    settings.ROOT_URLCONF = 'pam.config.formal_urls'
    call_command('migrate', 'managed_accounts', verbosity=0, interactive=False)
    monkeypatch.setattr('getpass.getpass', lambda _: ADMIN_PASSWORD)
    call_command('manage_account_administrator', 'candidate-admin', verbosity=0)
    return client_for('candidate-admin', ADMIN_PASSWORD)


def post(client, route, body, **headers):
    csrf = client.get('/auth/csrf/', secure=True).json()['csrfToken']
    return client.post(route, body, content_type='application/json', secure=True,
                       HTTP_X_CSRFTOKEN=csrf, HTTP_ORIGIN='https://testserver', **headers)


def client_for(username, password):
    client = Client(enforce_csrf_checks=True)
    assert post(client, '/auth/login/', {'username': username, 'password': password}).status_code == 200
    client.defaults['HTTP_X_PAM_ACCOUNT_ID'] = str(client.get('/auth/session/', secure=True).json()['account_id'])
    return client


def provision(admin, username):
    response = post(admin, ACCOUNTS, {'username': username})
    assert response.status_code == 201, response.json()
    return response.json()


def activate(token, password=INVESTOR_PASSWORD):
    return post(Client(enforce_csrf_checks=True), '/auth/activate/', {'token': token, 'password': password})


def test_disclosure_role_is_checked_once_per_request(managed, monkeypatch):
    from pam.authentication import managed_accounts

    account = provision(managed, 'disclosure-reader')
    assert activate(account['token']).status_code == 200
    reader = client_for('disclosure-reader', INVESTOR_PASSWORD)
    route = '/api/v1/equity/portfolio-disclosures/'
    checked = []
    role_for = managed_accounts.role_for

    def tracked(user):
        checked.append(user.pk)
        return role_for(user)

    monkeypatch.setattr(managed_accounts, 'role_for', tracked)
    for count in (1, 2):
        response = reader.get(route, secure=True, HTTP_IF_NONE_MATCH='*')
        assert response.status_code == 200 and response.json()['data']['run_id'] is None
        assert 'ETag' not in response and len(checked) == count
    assert reader.get(route, secure=True, HTTP_X_PAM_ACCOUNT_ID='other').status_code == 409
    assert managed.get(route, secure=True).status_code == 403


def test_formal_monitor_projects_aggregate_data_without_account_details(managed, settings):
    account = provision(managed, 'formal-monitor-fixture')
    assert activate(account['token']).status_code == 200
    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    response = managed.get('/api/v1/system/health/', secure=True)
    assert response.status_code == 200, response.json()
    data = response.json()['data']
    assert data['formal_runtime']['status'] == 'UNKNOWN'
    assert data['formal_backup']['initial']['status'] == 'PENDING'
    assert data['formal_business']['accounts'] == 1
    assert data['formal_business']['assessed'] == 0
    assert data['formal_business']['bond_duration'] is None
    assert data['formal_business']['snapshot_missing'] is None
    assert 'formal-monitor-fixture' not in response.content.decode()
    assert not {'account_confirmations', 'snapshot', 'backup_restore'} & data.keys()


def test_formal_monitor_cache_expiry_refresh_and_lane_projection(managed, settings, monkeypatch):
    from pam.api import system

    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    current = 100.0
    calls = []
    read_health = system.read_health

    def count_read(owner_id, *, include_account, include_lanes):
        calls.append((owner_id, include_account, include_lanes))
        return read_health(owner_id, include_account=include_account, include_lanes=include_lanes)

    monkeypatch.setattr(system, 'monotonic', lambda: current)
    monkeypatch.setattr(system, 'read_health', count_read)
    path = '/api/v1/system/health/'

    def fetch(query=''):
        response = managed.get(path + query, secure=True)
        assert response.status_code == 200, response.json()
        assert response['Cache-Control'] == 'no-store'
        return response.json()

    first = fetch()
    current += 11
    cached = fetch()
    assert cached['data'] == first['data'] and cached['request_id'] != first['request_id']
    assert calls == [(None, False, False)]
    current += 1
    fetch()
    forced = fetch('?refresh=1')
    assert fetch()['data'] == forced['data']
    assert calls == [(None, False, False)] * 3
    assert managed.get(path + '?refresh=1&refresh=1', secure=True).status_code == 400
    assert managed.get('/api/v1/system/settings/?refresh=1', secure=True).status_code == 400
    assert calls == [(None, False, False)] * 3


def test_managed_open_activate_and_disable_leaves_other_account_valid(managed):
    from django.contrib.sessions.models import Session

    from pam.managed_accounts.models import ManagedAccount

    assert managed.get('/auth/session/', secure=True).json()['role'] == 'ACCOUNT_ADMIN'
    a = provision(managed, 'Candidate-A')
    b = provision(managed, 'candidate-b')
    assert a['account']['status'] == 'PENDING'
    account = ManagedAccount.objects.select_related('user').get(pk=a['account']['id'])
    assert not account.user.has_usable_password() and not account.user.is_active
    assert account.activation_digest == sha256(a['token'].encode()).hexdigest()
    assert post(managed, ACCOUNTS, {'username': 'candidate-a'}).status_code == 409
    assert activate(a['token'], 'short').status_code == 400
    assert activate(a['token']).status_code == activate(b['token']).status_code == 200
    assert activate(a['token']).status_code == 400
    first = client_for('CANDIDATE-A', INVESTOR_PASSWORD)
    second = client_for('candidate-b', INVESTOR_PASSWORD)
    assert first.get('/auth/session/', secure=True).json()['role'] == 'INVESTOR'
    assert first.get(ACCOUNTS, secure=True).status_code == 403
    assert first.get('/api/v1/system/health/', secure=True).status_code == 403
    assert first.get('/api/v1/system/fund-checks/', secure=True).status_code == 200
    assert managed.get('/api/v1/system/fund-checks/', secure=True).status_code == 403
    route = '/api/v1/strategies/current/'
    assert managed.get(route, secure=True).status_code == 403
    assert first.get(route, secure=True).status_code == 200
    first_key = first.session.session_key
    assert post(managed, f"{ACCOUNTS}{a['account']['id']}/disable/", {}).json()['account']['status'] == 'DISABLED'
    assert not Session.objects.filter(session_key=first_key).exists()
    assert first.get('/auth/session/', secure=True).status_code == 403
    assert second.get('/auth/session/', secure=True).status_code == 200


def test_activation_expiry_csrf_and_reissue(managed):
    from pam.managed_accounts.models import ManagedAccount

    original = provision(managed, 'candidate-expired')
    identity = original['account']['id']
    expired_at = timezone.now() - timedelta(seconds=1)
    ManagedAccount.objects.filter(pk=identity).update(activation_expires_at=expired_at)
    pending = managed.get(ACCOUNTS, {'status': 'PENDING'}, secure=True).json()['accounts']
    assert pending == [{**original['account'], 'invite_expires_at': expired_at.isoformat()}]
    assert activate(original['token']).status_code == 400
    replacement = post(managed, f'{ACCOUNTS}{identity}/reissue/', {}).json()
    assert replacement['account']['invite_expires_at'] == replacement['expires_at']
    assert replacement['account']['created_at'] == original['account']['created_at']
    assert activate(original['token']).status_code == 400
    response = Client(enforce_csrf_checks=True).post('/auth/activate/',
        {'token': replacement['token'], 'password': INVESTOR_PASSWORD}, content_type='application/json', secure=True)
    assert response.status_code == 403
    assert activate(replacement['token']).status_code == 200
    assert post(managed, f'{ACCOUNTS}{identity}/reissue/', {}).status_code == 409


def test_account_lifecycle_is_read_only_and_matches_persisted_timestamps(managed):
    from pam.managed_accounts.models import ManagedAccount

    username = 'candidate-lifecycle'
    opened = provision(managed, username)
    identity = opened['account']['id']
    account = ManagedAccount.objects.get(pk=identity)
    pending = {
        'id': identity, 'username': username, 'status': 'PENDING',
        'created_at': account.created_at.isoformat(), 'activated_at': None, 'last_login_at': None,
        'invite_expires_at': account.activation_expires_at.isoformat(),
        'note': '', 'has_asset_data': False, 'reset_expires_at': None,
    }
    assert opened['account'] == pending
    assert opened['expires_at'] == pending['invite_expires_at']
    assert post(managed, ACCOUNTS, {'username': 'injected', 'created_at': pending['created_at']}).status_code == 400

    def listed(status):
        response = managed.get(ACCOUNTS, {'status': status}, secure=True)
        assert response.status_code == 200
        return response.json()['accounts']

    assert listed('PENDING') == [pending]
    assert activate(opened['token']).status_code == 200
    account.refresh_from_db()
    active = {**pending, 'status': 'ACTIVE', 'activated_at': account.activated_at.isoformat(), 'invite_expires_at': None}
    assert listed('ACTIVE') == [active]
    client_for(username, INVESTOR_PASSWORD)
    account.refresh_from_db()
    active['last_login_at'] = account.user.last_login.isoformat()
    assert listed('ACTIVE') == [active]

    disabled = {**active, 'status': 'DISABLED'}
    assert post(managed, f'{ACCOUNTS}{identity}/disable/', {}).json() == {'account': disabled}
    assert listed('DISABLED') == [disabled]


def test_account_search_combines_status_and_cursor_without_exposing_credentials(managed):
    first = provision(managed, 'team-one')['account']
    second = provision(managed, 'team-two')['account']
    unrelated = provision(managed, 'different-user')['account']
    post(managed, f"{ACCOUNTS}{first['id']}/disable/", {})

    response = managed.get(ACCOUNTS, {'q': 'TEAM', 'status': 'PENDING', 'after': first['id']}, secure=True)
    assert response.status_code == 200
    assert response.json() == {'accounts': [second], 'next_after': None,
                               'counts': {'total': 3, 'ACTIVE': 0, 'PENDING': 2, 'DISABLED': 1}}
    assert managed.get(ACCOUNTS, {'q': 'team', 'after': second['id']}, secure=True).json()['accounts'] == []
    assert managed.get(ACCOUNTS, {'status': 'DISABLED'}, secure=True).json()['accounts'] == [
        {**first, 'status': 'DISABLED', 'invite_expires_at': None},
    ]
    assert managed.get(ACCOUNTS, {'after': second['id']}, secure=True).json()['accounts'] == [unrelated]
    for invalid_query in ('status=UNKNOWN', 'q=team&q=other', 'q=%25', 'q=%00', 'status=PENDING&status=ACTIVE'):
        assert managed.get(f'{ACCOUNTS}?{invalid_query}', secure=True).status_code == 400


def test_formal_credentials_do_not_use_one_global_account_bucket(managed, settings):
    from pam.authentication.models import LoginAttempt

    settings.PAM_LOGIN_ACCOUNT_LIMIT = 1
    a, b = provision(managed, 'candidate-lock-a'), provision(managed, 'candidate-lock-b')
    assert activate(a['token']).status_code == activate(b['token']).status_code == 200
    visitor = Client(enforce_csrf_checks=True)
    bad = {'username': 'candidate-lock-a', 'password': 'wrong'}
    assert post(visitor, '/auth/login/', bad).status_code == 403
    assert post(visitor, '/auth/login/', bad).status_code == 429
    initial_buckets = LoginAttempt.objects.filter(dimension='account').count()
    assert post(visitor, '/auth/login/', {**bad, 'username': 'unregistered-candidate'}).status_code == 403
    assert LoginAttempt.objects.filter(dimension='account').count() == initial_buckets
    assert client_for('candidate-lock-b', INVESTOR_PASSWORD).get('/auth/session/', secure=True).status_code == 200


def test_strategy_updates_histories_and_request_keys_are_account_scoped(managed):
    from tests.strategy_fixtures import changed_candidate

    a, b = provision(managed, 'candidate-strategy-a'), provision(managed, 'candidate-strategy-b')
    assert activate(a['token']).status_code == activate(b['token']).status_code == 200
    a, b = (client_for(item['account']['username'], INVESTOR_PASSWORD) for item in (a, b))
    route = '/api/v1/strategies/'
    baseline = a.get(route + 'current/', secure=True).json()['strategy_version_id']

    def update(client):
        current = client.get(route + 'current/', secure=True).json()
        pre = post(client, route + 'preview/', {'candidate': changed_candidate(),
            'base_version': current['strategy_version_id'], 'base_generation': current['data_generation']})
        assert pre.status_code == 200, pre.json()
        body = {key: pre.json()['data'][key] for key in
                ('candidate', 'base_version', 'base_generation', 'preview_id', 'content_hash', 'challenge')}
        response = post(client, route, body, HTTP_IDEMPOTENCY_KEY='same-client-key')
        assert response.status_code == 201, response.json()
        return response.json()['data']['id']

    a_version = update(a)
    assert b.get(route + 'current/', secure=True).json()['strategy_version_id'] == baseline
    assert b.get(f'{route}{a_version}/', secure=True).status_code == 404
    b_version = update(b)
    assert a.get(f'{route}{b_version}/', secure=True).status_code == 404
    assert {row['id'] for row in a.get(route, secure=True).json()['data']} == {baseline, a_version}


def test_stale_browser_identity_cannot_write_to_new_account(managed):
    opened = provision(managed, 'candidate-fresh-session')
    assert activate(opened['token']).status_code == 200
    browser = client_for('candidate-fresh-session', INVESTOR_PASSWORD)
    route = '/api/v1/strategies/preview/'
    stale = managed.get('/auth/session/', secure=True).json()['account_id']
    assert post(browser, route, {}, HTTP_X_PAM_ACCOUNT_ID=str(stale)).json()['code'] == 'ACCOUNT_SESSION_CHANGED'
    assert browser.get('/api/v1/strategies/current/', secure=True,
                       HTTP_X_PAM_ACCOUNT_ID=str(stale)).status_code == 409
    assert browser.get(ACCOUNTS, secure=True, HTTP_X_PAM_ACCOUNT_ID=str(stale)).status_code == 409
    assert Client().post('/auth/login/', {'username': 'candidate-fresh-session', 'password': INVESTOR_PASSWORD},
                         content_type='application/json').json()['code'] == 'HTTPS_REQUIRED'


def test_only_issuing_account_can_abandon_investment_preview(managed):
    from pam.accounts.investment_settlement import abandonment_proof
    from pam.accounts.models import InvestmentResolution
    from pam.core.transactions import read_generation
    from django.contrib.auth import get_user_model
    from uuid import uuid4

    opened = [provision(managed, name) for name in ('candidate-pending-a', 'candidate-pending-b')]
    for item in opened:
        assert activate(item['token']).status_code == 200
    a, b = (client_for(item['account']['username'], INVESTOR_PASSWORD) for item in opened)
    owner = get_user_model().objects.get(pk=opened[0]['account']['id'])
    body = dict(preview_id=str(uuid4()), content_hash='1' * 64, base_generation=read_generation())
    body['proof_token'] = abandonment_proof(owner, **body)
    path = '/api/v1/investments/abandon/'
    assert post(b, path, body).json()['code'] == 'INVALID_PREVIEW'
    assert not InvestmentResolution.objects.exists()
    assert post(a, path, body).json()['data']['lookup'] == 'ABANDONED'
    assert post(a, path, body).json()['data']['lookup'] == 'ABANDONED'
    assert post(b, path, body).json()['code'] == 'INVALID_PREVIEW'


def test_notes_and_counts_are_available_on_filtered_pages(managed):
    from pam.managed_accounts.models import ManagedAccountEvent

    opened = post(managed, ACCOUNTS, {'username': 'note-person', 'note': '  家庭 Team  '})
    assert opened.status_code == 201
    account = opened.json()['account']
    assert account['note'] == '家庭 Team'
    assert account['has_asset_data'] is False
    provision(managed, 'no-note')
    assert managed.get(ACCOUNTS, {'q': '家庭 team'}, secure=True).json() == {
        'accounts': [account], 'next_after': None,
        'counts': {'total': 2, 'ACTIVE': 0, 'PENDING': 2, 'DISABLED': 0},
    }
    path = f"{ACCOUNTS}{account['id']}/note/"
    assert post(managed, path, {'note': '  Second  '}).json() == {'account': {**account, 'note': 'Second'}}
    assert ManagedAccountEvent.objects.filter(account_id=account['id'], action='NOTE').count() == 1
    assert managed.get(ACCOUNTS, {'q': 'NOTE-PERSON'}, secure=True).json()['accounts'][0]['note'] == 'Second'
    for invalid_note in (None, 'x' * 121, 'internal\x00control'):
        assert post(managed, path, {'note': invalid_note}).json()['code'] == 'INVALID_NOTE'
    assert post(managed, path, {'note': '   '}).json()['account']['note'] == ''


def test_password_reset_is_single_use_and_revokes_existing_sessions(managed):
    from django.contrib.sessions.models import Session
    from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent

    username = 'candidate-reset'
    opened = provision(managed, username)
    identity = opened['account']['id']
    issue_url = f'{ACCOUNTS}{identity}/reset-password/'
    reset_url = '/auth/reset-password/'
    new_password = 'Replacement personal passphrase 59!'
    visitor = Client(enforce_csrf_checks=True)
    assert post(managed, issue_url, {}).json()['code'] == 'ACCOUNT_NOT_ACTIVE'
    assert activate(opened['token']).status_code == 200
    sessions = [client_for(username, INVESTOR_PASSWORD) for _ in range(2)]
    keys = [client.session.session_key for client in sessions]
    administrator_key = managed.session.session_key

    earliest = timezone.now() + timedelta(hours=24)
    expired = post(managed, issue_url, {}).json()
    assert len(expired['token']) == 43
    account = ManagedAccount.objects.get(pk=identity)
    assert account.reset_digest == sha256(expired['token'].encode()).hexdigest()
    assert earliest <= account.reset_expires_at <= timezone.now() + timedelta(hours=24)
    assert expired['expires_at'] == expired['account']['reset_expires_at']
    ManagedAccount.objects.filter(pk=identity).update(reset_expires_at=timezone.now() - timedelta(seconds=1))

    def reset(token, *, client=visitor, password=new_password):
        return post(client, reset_url, {'token': token, 'password': password})

    assert reset(expired['token']).json()['code'] == 'RESET_INVALID'
    assert reset('invalid').json()['code'] == 'RESET_INVALID'
    assert reset('a' * 43).json()['code'] == 'RESET_INVALID'
    superseded = post(managed, issue_url, {}).json()['token']
    current = post(managed, issue_url, {}).json()['token']
    assert reset(superseded).json()['code'] == 'RESET_INVALID'
    assert reset(current, password='short').json()['code'] == 'PASSWORD_POLICY'
    assert visitor.post(reset_url, {'token': current, 'password': new_password}, content_type='application/json',
                        secure=True).status_code == 403
    assert reset(current, client=sessions[0]).json() == {'reset': True}
    assert reset(current).json()['code'] == 'RESET_INVALID'
    assert not Session.objects.filter(session_key__in=keys).exists()
    assert Session.objects.filter(session_key=administrator_key).exists()
    account.refresh_from_db()
    assert account.reset_digest is None and account.reset_expires_at is None
    assert ManagedAccountEvent.objects.filter(account_id=identity, action='RESET_COMPLETE').count() == 1
    assert post(visitor, '/auth/login/', {'username': username, 'password': INVESTOR_PASSWORD}).status_code == 403
    assert client_for(username, new_password).get('/auth/session/', secure=True).status_code == 200


@pytest.mark.parametrize('previously_active', [False, True])
def test_enable_disabled_account_requires_a_new_password(managed, previously_active):
    from django.contrib.sessions.models import Session
    from pam.managed_accounts.models import ManagedAccount, ManagedAccountEvent

    username = 'candidate-reenabled'
    opened = provision(managed, username)
    path = f"{ACCOUNTS}{opened['account']['id']}/"
    assert post(managed, path + 'enable/', {}).status_code == 409
    if previously_active:
        assert activate(opened['token']).status_code == 200
        client = client_for(username, INVESTOR_PASSWORD)
        key = client.session.session_key
        token = post(managed, path + 'reset-password/', {}).json()['token']
    assert post(managed, path + 'disable/', {}).json()['account']['status'] == 'DISABLED'
    assert post(managed, path + 'reset-password/', {}).json()['code'] == 'ACCOUNT_NOT_ACTIVE'
    if previously_active:
        assert not Session.objects.filter(session_key=key).exists()
        assert post(Client(enforce_csrf_checks=True), '/auth/reset-password/',
                    {'token': token, 'password': INVESTOR_PASSWORD}).json()['code'] == 'RESET_INVALID'
    result = post(managed, path + 'enable/', {}).json()
    assert set(result) == {'account'}
    assert result['account']['status'] == 'ACTIVE'
    account = ManagedAccount.objects.get(pk=opened['account']['id'])
    assert account.user.is_active and not account.user.has_usable_password()
    assert account.activation_digest is None and account.reset_digest is None and account.reset_expires_at is None
    assert ManagedAccountEvent.objects.filter(account=account, action='ENABLE').count() == 1
    assert post(managed, path + 'reset-password/', {}).status_code == 200


def _accept_financial_data(client, candidate, idempotency_key):
    from pam.core.transactions import read_generation
    from tests.account_fixtures import commit_body

    root = '/api/v1/manual-confirmations/'
    preview = post(client, root + 'preview/', {'candidate': candidate, 'base_revisions': {},
                                               'base_generation': read_generation()})
    assert preview.status_code == 200, preview.json()
    committed = post(client, root + 'commit/', commit_body(preview.json()['data']),
                     HTTP_IDEMPOTENCY_KEY=idempotency_key)
    assert committed.status_code == 201, committed.json()
    return committed.json()['data']


def test_purge_physically_removes_owner_financial_data_and_preserves_guards(managed, monkeypatch):
    from datetime import datetime, timezone as utc

    from django.apps import apps
    from django.contrib.sessions.backends.db import SessionStore
    from django.contrib.sessions.models import Session
    from django.db import DatabaseError, connection

    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import (AccountConfirmation, CashPosition, CashPositionRevision, DCACashBinding,
                                     DCADeductionRecord, DCAPlan, Holding, HoldingRevision)
    from pam.authentication.account_purge import _PLAN
    from pam.backup.models import BackupLease, BackupRecord, RestoreTestRecord
    from pam.history.models import DailyAssetSnapshot
    from pam.strategy.models import CapitalState, SavingsReservation
    from tests.account_fixtures import candidate, money, quantity
    from tests.cash_fixtures import candidate as cash_candidate

    username = 'candidate-purge'
    opened = provision(managed, username)
    other = provision(managed, 'candidate-retained')
    identity = opened['account']['id']
    assert activate(opened['token']).status_code == activate(other['token']).status_code == 200
    investor = client_for(username, INVESTOR_PASSWORD)
    survivor = client_for(other['account']['username'], INVESTOR_PASSWORD)
    value = candidate(bucket='china_low_vol_dividend', code='021707')
    value['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': 'DAILY'},
                                   purchase_terms={'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT',
                                                   'fee_amount': '0.25'})
    fund = _accept_financial_data(investor, value, 'purge-fund')
    cash = _accept_financial_data(investor, cash_candidate(), 'purge-cash')
    retained = _accept_financial_data(survivor, cash_candidate(), 'retained-cash')
    plan = fund['dca_plans'][0]['plan_id']
    position = cash['cash_positions'][0]['position_id']
    cutoff = datetime(2026, 10, 1, 9, tzinfo=utc.utc)
    for owner_id in (identity, other['account']['id']):
        CapitalState.objects.get_or_create(owner_id=owner_id)
        SavingsReservation.objects.create(owner_id=owner_id, event_key='purge-test', split={})
        DailyAssetSnapshot.objects.create(owner_id=owner_id, business_date=cutoff.date())
    with monkeypatch.context() as patch:
        patch.setattr('django.utils.timezone.now', lambda: cutoff - timedelta(minutes=1))
        assert post(investor, '/api/v1/cash/dca-bindings/',
                    {'plan_id': plan, 'cash_position_id': position}).status_code == 200
        refresh_deductions(identity, at=cutoff)
    assert DCADeductionRecord.objects.filter(plan_id=plan).exists()
    assert Holding.objects.filter(owner_id=identity).exists()
    assert HoldingRevision.objects.filter(holding__owner_id=identity).exists()
    assert CashPosition.objects.filter(owner_id=identity).exists()
    assert CashPositionRevision.objects.filter(position__owner_id=identity).exists()
    assert DCAPlan.objects.filter(owner_id=identity).exists()
    assert DCACashBinding.objects.filter(plan_id=plan).exists()
    assert AccountConfirmation.objects.filter(owner_id=identity).count() == 2
    backup = BackupRecord.objects.create(owner_id=identity)
    BackupLease.objects.create(record=backup)
    RestoreTestRecord.objects.create(backup=backup)
    assets = managed.get(ACCOUNTS, {'status': 'ACTIVE'}, secure=True).json()['accounts']
    assert next(row for row in assets if row['id'] == identity)['has_asset_data'] is True

    def inventory():
        with connection.cursor() as cursor:
            cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
            return cursor.fetchall()

    before = inventory()
    assert before
    keys = {model._meta.db_table: connection.ops.quote_name(model._meta.pk.column)
            for model in apps.get_models(include_auto_created=True)}
    with connection.cursor() as cursor:
        owned_rows = {}
        for table, predicate in _PLAN:
            params = [identity] * predicate.count('@owner@')
            pk = keys[table]
            cursor.execute(f"SELECT {pk} FROM {table} WHERE {predicate.replace('@owner@', '%s')}", params)
            owned_rows[table] = (pk, [row[0] for row in cursor.fetchall()])
    path = f'{ACCOUNTS}{identity}/'
    assert post(managed, path + 'disable/', {}).status_code == 200
    stale = SessionStore()
    stale['_auth_user_id'] = str(identity)
    stale.save()
    assert post(managed, path + 'delete/', {'username': username}).json() == {
        'deleted': True, 'username': username, 'id': identity,
    }
    assert not Session.objects.filter(session_key=stale.session_key).exists()
    assert inventory() == before
    for model in (CapitalState, SavingsReservation, DailyAssetSnapshot):
        assert not model.objects.filter(owner_id=identity).exists()
        assert model.objects.filter(owner_id=other['account']['id']).exists()
    with connection.cursor() as cursor:
        for table, (pk, rows) in owned_rows.items():
            for row in rows:
                cursor.execute(f'SELECT 1 FROM {table} WHERE {pk} = %s', [row])
                assert cursor.fetchone() is None, table
        cursor.execute('PRAGMA foreign_key_check')
        assert cursor.fetchall() == []
        remaining = CashPositionRevision.objects.get(position_id=retained['cash_positions'][0]['position_id'])
        with pytest.raises(DatabaseError):
            cursor.execute('DELETE FROM accounts_cashpositionrevision WHERE revision_id = %s', [remaining.pk.hex])
    assert survivor.get('/auth/session/', secure=True).status_code == 200
    reopened = provision(managed, username)['account']
    assert reopened['id'] != identity and reopened['has_asset_data'] is False


def test_purge_refuses_wrong_state_confirmation_and_administrator(managed):
    opened = provision(managed, 'candidate-confirm-delete')
    identity = opened['account']['id']
    path = f'{ACCOUNTS}{identity}/'
    body = {'username': opened['account']['username']}
    assert post(managed, path + 'delete/', body).json()['code'] == 'ACCOUNT_NOT_DISABLED'
    assert activate(opened['token']).status_code == 200
    assert post(managed, path + 'delete/', body).json()['code'] == 'ACCOUNT_NOT_DISABLED'
    assert post(managed, path + 'disable/', {}).status_code == 200
    assert post(managed, path + 'delete/', {'username': body['username'].upper()}).json()['code'] == 'CONFIRMATION_MISMATCH'
    admin_id = managed.get('/auth/session/', secure=True).json()['account_id']
    response = post(managed, f'{ACCOUNTS}{admin_id}/delete/', {'username': 'candidate-admin'})
    assert response.status_code == 404
    assert managed.get(ACCOUNTS, {'status': 'DISABLED'}, secure=True).json()['accounts'][0]['id'] == identity


def test_purge_plan_covers_every_fk_to_the_owner_in_child_first_order(managed):
    from django.apps import apps
    from pam.authentication.account_purge import _PLAN

    parents = {model._meta.db_table: {field.related_model._meta.db_table
               for field in model._meta.local_concrete_fields if field.related_model}
               for model in apps.get_models(include_auto_created=True)}
    from pam.authentication.managed_accounts import _mutable_owner_models
    tables = [model._meta.db_table for model in _mutable_owner_models()] + [table for table, _ in _PLAN]
    position = {table: index for index, table in enumerate(tables)}
    owner_tables = {'auth_user'}
    for table in reversed(tuple(position)):
        if parents[table] & owner_tables:
            owner_tables.add(table)
    assert not {table for table, refs in parents.items() if refs & owner_tables} - position.keys()
    for child, index in position.items():
        for parent in (parents[child] & position.keys()) - {child}:
            assert index < position[parent], (child, parent)


def test_managed_archive_accepts_the_pre_enhancement_migration_suffix(settings):
    from django.db.migrations.loader import MigrationLoader
    from pam.backup.schema_compat import ACCOUNT_ADMIN_MIGRATION, trusted_migrations

    settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, 'pam.managed_accounts']
    disk = set(MigrationLoader(None).disk_migrations)
    assert ACCOUNT_ADMIN_MIGRATION in disk
    assert trusted_migrations([list(key) for key in sorted(disk)])
    assert trusted_migrations([list(key) for key in sorted(disk - {ACCOUNT_ADMIN_MIGRATION})])
    assert not trusted_migrations([list(key) for key in sorted(disk - {('managed_accounts', '0001_initial')})])
