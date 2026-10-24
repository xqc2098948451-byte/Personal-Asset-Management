"""Synthetic owner session and immutable history fixtures shared by WU026 tests."""
from time import time
import pytest
from django.test import Client
from tests.history.helpers import env, market_template, history_env


@pytest.fixture
def history_api(history_env, settings):
    e = history_env
    e['owner'].username = 'owner'
    e['owner'].save(update_fields=['username'])
    settings.ALLOWED_HOSTS = ['testserver', 'localhost']
    return e


def browser_for(e):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(e['owner'])
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    browser.get('/auth/csrf/')
    return browser


@pytest.fixture
def history_browser(history_api):
    return browser_for(history_api)


def post(browser, route, body, **headers):
    return browser.post(route, body, content_type='application/json',
        HTTP_X_CSRFTOKEN=browser.cookies['csrftoken'].value, **headers)


def route(kind, identity, action=None):
    base = f'/api/v1/history/{"snapshots" if kind == "SNAPSHOT" else "reports"}/{identity}/'
    return base + (f'amendments/{action}/' if action else '')
