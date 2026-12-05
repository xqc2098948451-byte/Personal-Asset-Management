from datetime import timedelta
import json
from time import time

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from pam.core.errors import ImmutableRecord
from pam.jobs.models import SystemSetting
from pam.market import purchase_monitor_collection as collection
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_purchase_monitor_backup import NOW, PARENT, originals


PATH = '/api/v1/system/purchase-overrides/'


def browser_for(user):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(user)
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    browser.get('/auth/csrf/')
    return browser, {'HTTP_X_CSRFTOKEN': browser.cookies['csrftoken'].value,
                     'HTTP_X_PAM_ACCOUNT_ID': str(user.pk)}


def queue(catalogue, row):
    return SystemSetting.objects.create(key=collection.CHECK_PREFIX + PARENT, value=dict(
        checked_on=NOW.date().isoformat(), reviewed_on=NOW.date().isoformat(), checked_at=NOW.isoformat(),
        attempt_at=NOW.isoformat(), status='CHECKED_WITH_PENDING_DOCUMENTS', pages={'0': str(catalogue.pk)},
        pending_from=row['reportSendDate'], pending_documents={str(row['uploadInfoId']):
            collection._pending_entry(catalogue, row, NOW.date(), 'NOTICE_DOWNLOAD_FAILED')}))


def test_owner_reviews_download_failure_and_latest_override_wins(env, settings, monkeypatch, caplog):
    from pam.api import purchase_monitor
    from pam.market.models import PurchaseNoticeOverride, RawMarketEvidence

    settings.ALLOWED_HOSTS = ['testserver']
    settings.PAM_MANAGED_ACCOUNTS = False
    settings.SECURE_SSL_REDIRECT = False
    monkeypatch.setattr(purchase_monitor.timezone, 'now', lambda: NOW + timedelta(minutes=1))
    owner = get_user_model().objects.create_user(username='owner')
    browser, headers = browser_for(owner)
    _, row, _, _, cat = originals(env)
    receipt = queue(cat, row)
    raw_count = RawMarketEvidence.objects.count()
    payload = dict(parent_code=PARENT, document_id='123456', disposition='APPLICABLE', operation='LIMITED',
                   limit_amount='12345678901.6789', effective_date=NOW.date().isoformat(), note='Reviewed official notice')
    assert Client().get(PATH).status_code == 403
    assert browser.post(PATH, payload, content_type='application/json').status_code == 403
    assert browser.get(PATH).json()['data']['notices'][0]['document_id'] == '123456'
    assert browser.post(PATH, dict(payload, limit_amount=100.125), content_type='application/json', **headers).status_code == 400
    assert browser.post(PATH, dict(payload, document_id='234567'), content_type='application/json', **headers).status_code == 404
    with caplog.at_level('INFO', logger='pam.audit'):
        response = browser.post(PATH, payload, content_type='application/json', **headers)
    assert response.status_code == 201, response.content
    assert response.json()['data']['limit_amount'] == '12345678901.6789'
    assert [json.loads(line.message)['event'] for line in caplog.records if line.name == 'pam.audit'] == [
        'purchase_notice_override_committed']
    assert browser.get(PATH).json()['data']['notices'] == []
    assert collection.checks_state()[PARENT]['status'] == 'CHECKED'
    assert SystemSetting.objects.get(pk=receipt.pk).value == receipt.value
    assert RawMarketEvidence.objects.count() == raw_count

    def share():
        rows = purchase_monitor.purchase_monitor.__wrapped__(owner.pk, {'pool': 'gold'})['data']['shares']
        return next(item for item in rows if item['code'] == PARENT)

    assert share()['events'][0]['limit'] == '12345678901.6789'
    monkeypatch.setattr(purchase_monitor.timezone, 'now', lambda: NOW + timedelta(minutes=2))
    response = browser.post(PATH, dict(payload, disposition='SKIP', operation='NONE', limit_amount=None,
        effective_date=None), content_type='application/json', **headers)
    assert response.status_code == 201, response.content
    assert share()['events'] == []
    assert PurchaseNoticeOverride.objects.count() == 2
    with pytest.raises(ImmutableRecord):
        PurchaseNoticeOverride.objects.all().update(note='changed')
    with pytest.raises(ImmutableRecord):
        PurchaseNoticeOverride.objects.first().delete()
    with connection.cursor() as cursor:
        with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'):
            cursor.execute('UPDATE market_purchasenoticeoverride SET note = %s', ['changed'])
        with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'):
            cursor.execute('DELETE FROM market_purchasenoticeoverride')


def test_managed_administrator_reviews_parsed_pending_with_exact_scope(env, settings, monkeypatch):
    from pam.api.fund_collection_monitor import additional_notice_rows
    from pam.market import purchase_monitor_scope
    from pam.market.models import FundDisclosure, PurchaseNoticeOverride
    from pam.market.purchase_monitor_store import publish_notice

    settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, 'pam.managed_accounts']
    settings.ALLOWED_HOSTS = ['testserver']
    settings.PAM_MANAGED_ACCOUNTS = True
    settings.ROOT_URLCONF = 'pam.config.formal_urls'
    settings.SECURE_SSL_REDIRECT = False
    from pam.managed_accounts.models import ManagedAccount

    call_command('migrate', 'managed_accounts', verbosity=0, interactive=False)
    at = NOW + timedelta(minutes=1)
    monkeypatch.setattr(timezone, 'now', lambda: at)
    admin, investor = [get_user_model().objects.create_user(username=name) for name in ('admin', 'investor')]
    for user, role in [(admin, 'ACCOUNT_ADMIN'), (investor, 'INVESTOR')]:
        ManagedAccount.objects.create(user=user, role=role, state='ACTIVE', activated_at=at)
    browser, headers = browser_for(admin)
    investor_browser, investor_headers = browser_for(investor)
    raw, row, _, evidence, cat = originals(env, content='正文需要核对。')
    pending = publish_notice(PARENT, raw, row, evidence=evidence, catalog_evidence=cat, owners=env['owners'])
    assert pending.payload['disposition'] == 'PENDING'
    queue(cat, row)
    SystemSetting.objects.create(key=collection.ACTIVATION_KEY, value=True)
    payload = dict(parent_code=PARENT, document_id='123456', disposition='APPLICABLE', operation='OPEN',
                   effective_date=NOW.date().isoformat(), note='Reviewed official notice')
    assert reverse('asset_read:system-settings') == '/api/v1/system/settings/'
    assert investor_browser.get(PATH).status_code == 403
    assert investor_browser.post(PATH, payload, content_type='application/json', **investor_headers).status_code == 403
    assert browser.get(PATH + '?pool=DIVIDEND').json()['data']['notices'] == []
    assert browser.get(PATH + '?pool=GOLD').json()['data']['notices'][0]['title'] == row['reportName']

    parent = purchase_monitor_scope.universe()[PARENT]
    monkeypatch.setattr(purchase_monitor_scope, 'universe', lambda: {PARENT: parent})

    def health_row():
        base = {'name': '申购公告', 'scheduled_slot': None}
        return additional_notice_rows(base, None, None, None, at, groups=('GOLD',), dedicated=True)[0]

    assert health_row()['status'] == 'FAILED'
    response = browser.post(PATH, payload, content_type='application/json', **headers)
    assert response.status_code == 201, response.content
    assert health_row()['status'] == 'UNCHANGED'
    assert PurchaseNoticeOverride.objects.get().operator_id == admin.pk
    assert FundDisclosure.objects.get(pk=pending.pk).payload == pending.payload

    def forbidden(*args):
        raise AssertionError('Resolved notice must not be retried')

    receipt = SystemSetting.objects.get(pk=collection.CHECK_PREFIX + PARENT).value
    assert collection._retry_documents(None, None, PARENT, receipt, NOW.date(), forbidden, forbidden,
                                       overrides={'123456'}) == {}


def test_review_queue_excludes_an_already_resolved_catalogue_row(env):
    from pam.api.purchase_overrides import pending_notices
    from pam.market.purchase_monitor_store import publish_notice

    raw, row, _, evidence, cat = originals(env)
    receipt = queue(cat, row)
    saved = publish_notice(PARENT, raw, row, evidence=evidence, catalog_evidence=cat, owners=env['owners'])
    assert saved.payload['disposition'] == 'PARSED'
    assert pending_notices((PARENT,), at=NOW, overrides={}) == {}
    changed = dict(row, reportName=row['reportName'] + '（更正）')
    value = dict(receipt.value, pending_documents={'123456': collection._pending_entry(
        cat, changed, NOW.date(), 'NOTICE_DOWNLOAD_FAILED')})
    SystemSetting.objects.filter(pk=receipt.pk).update(value=value, version=receipt.version + 1)
    assert pending_notices((PARENT,), at=NOW, overrides={})[PARENT, '123456']['title'] == changed['reportName']
