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
def managed(strategy_disk, settings, monkeypatch):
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


def test_formal_monitor_includes_market_jobs_and_independent_reference_feed_lanes(managed, settings, tmp_path, monkeypatch):
    from pam.jobs import formal_collection_scope
    from pam.market import formal_reference_schedule

    settings.ENVIRONMENT = 'formal'
    settings.ORIGIN = 'https://testserver'
    settings.PAM_FORMAL_OPERATIONS_ROOT = None
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _root: None)
    monkeypatch.setattr(formal_collection_scope, 'require_collection', lambda at:
                        formal_collection_scope.FormalMarketProfile(at, tmp_path))
    monkeypatch.setattr(formal_reference_schedule, 'require_schedule', lambda at: at)

    response = managed.get('/api/v1/system/health/', secure=True)
    assert response.status_code == 200, response.json()
    collectors = response.json()['data']['collectors']
    rows = {row['lane']: row for row in collectors['lanes']}
    assert len(collectors['lanes']) == len(rows) == 27
    assert rows['gold-announcements']['status'] == 'PENDING'
    assert rows['SP500']['reason'] == 'FORMAL_REFERENCE_FIRST_RECEIPT_PENDING'
    assert collectors['formal_reference_history'] == []


def test_managed_open_activate_and_disable_leaves_other_account_valid(managed):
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
    assert post(managed, f"{ACCOUNTS}{a['account']['id']}/disable/", {}).json()['account']['status'] == 'DISABLED'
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
    assert response.json() == {'accounts': [second], 'next_after': None}
    assert managed.get(ACCOUNTS, {'q': 'team', 'after': second['id']}, secure=True).json()['accounts'] == []
    assert managed.get(ACCOUNTS, {'status': 'DISABLED'}, secure=True).json()['accounts'] == [
        {**first, 'status': 'DISABLED', 'invite_expires_at': None},
    ]
    assert managed.get(ACCOUNTS, {'after': second['id']}, secure=True).json()['accounts'] == [unrelated]
    for invalid_query in ('status=UNKNOWN', 'q=team&q=other', 'q=%25', 'status=PENDING&status=ACTIVE'):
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
