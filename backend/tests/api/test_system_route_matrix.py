"""API cluster route and schema inventory on the WU027 candidate."""
from uuid import UUID

import pytest
from django.urls import resolve

from tests.api.test_asset_contracts import ROUTES as ASSET_ROUTES, url
from .test_system_contracts import system_env, system_browser, market_template, env


@pytest.mark.parametrize('route', ASSET_ROUTES + ('risk', 'goals'))
def test_existing_cluster_read_schema_unchanged(asset_publication, asset_browser, route):
    response = asset_browser.get(url(route))
    assert response.status_code == 200, response.content
    assert response.json()['schema_version'] == ('risk-goal-read-v1' if route in {'risk', 'goals'} else 'asset-read-v1')


@pytest.mark.parametrize('suffix,name', [
    ('history/', 'history-list'), ('history/snapshots/{id}/', 'history-snapshot'),
    ('history/reports/{id}/', 'history-report'),
    ('history/snapshots/{id}/amendments/preview/', 'history-snapshot-preview'),
    ('history/snapshots/{id}/amendments/commit/', 'history-snapshot-commit'),
    ('history/reports/{id}/amendments/preview/', 'history-report-preview'),
    ('history/reports/{id}/amendments/commit/', 'history-report-commit'),
    ('system/health/', 'system-health'), ('system/settings/', 'system-settings')])
def test_history_system_route_matrix(suffix, name):
    target = '/api/v1/' + suffix.format(id=UUID(int=1))
    assert resolve(target).url_name == name


def test_new_routes_keep_history_schema_and_safe_system_inventory(system_env, system_browser):
    history = system_browser.get('/api/v1/history/')
    assert history.status_code == 200 and history.json()['schema_version'] == 'history-read-v1'
    settings = system_browser.get('/api/v1/system/settings/').json()
    assert settings['schema_version'] == 'system-read-v1'
    assert settings['data']['api_schemas'] == ['asset-read-v1', 'risk-goal-read-v1', 'history-read-v1', 'system-read-v1']


@pytest.mark.parametrize('route', ['health', 'settings'])
def test_sensitive_fields_are_not_published(system_env, system_browser, route):
    response = system_browser.get('/api/v1/system/' + route + '/')
    assert response.status_code == 200
    text = response.content.decode().lower()
    for forbidden in ('password', 'secret', 'token', 'csrf', 'session', 'cookie', 'authorization',
        'private_key', 'database_path', 'backup_path', 'restore_path', 'raw_headers', 'raw_body',
        'source.spec', 'private-bodies', 'http://', 'https://', 'www.ecb.europa.eu'):
        # raw_body_days is the frozen typed retention duration, not response content.
        if forbidden == 'raw_body':
            assert '"raw_body"' not in text
        else:
            assert forbidden not in text
