"""Operational GETs do not reserve the writer or misclassify cursor audit rows."""
from contextlib import closing
from datetime import timedelta
import sqlite3

import pytest
from django.db import connection
from django.test import RequestFactory
from django.utils import timezone

from pam.api.system import system_get
from pam.jobs.models import MaintenanceRecord, SchedulerLease
from .test_system_contracts import system_env, system_browser, market_template, env, data


def request(owner):
    result = RequestFactory().get('/api/v1/system/health/')
    result.user = owner
    result.request_id = 'isolated-system-read'
    return result


def test_cursor_pause_audit_does_not_break_health(system_env, system_browser):
    row = MaintenanceRecord.objects.create(event='TRIAL_CURSOR_PAUSED',
        release_ref='WU042:private-audit-only', occurred_at=timezone.now())
    result = data(system_browser)
    assert result['maintenance']['reason'] == 'NO_MAINTENANCE_RECORD'
    assert 'private-audit-only' not in str(result)
    assert MaintenanceRecord.objects.filter(pk=row.pk).exists()
    assert data(system_browser, 'settings')['software_release']['reason'] == 'NO_RELEASE_RECORD'


def test_cursor_audit_does_not_hide_last_explicit_maintenance(system_env, system_browser):
    now = timezone.now()
    MaintenanceRecord.objects.create(event='RECOVERY', release_ref='real-recovery',
        occurred_at=now - timedelta(minutes=1))
    MaintenanceRecord.objects.create(event='TRIAL_CURSOR_PAUSED', release_ref='WU042:private-audit',
        occurred_at=now)
    result = data(system_browser)['maintenance']
    assert result['event'] == 'RECOVERY' and result['release_ref'] == 'real-recovery'


@pytest.mark.parametrize('component', ('HEALTH', 'SETTINGS'))
def test_operational_read_allows_independent_heartbeat_commit(system_env, component):
    now = timezone.now()
    SchedulerLease.objects.create(pk=1, owner='synthetic-scheduler', generation=7,
        heartbeat_at=now, expires_at=now + timedelta(seconds=30))

    def reader(owner_id):
        assert SchedulerLease.objects.get(pk=1).generation == 7
        # This connection stands in for the independent heartbeat writer while
        # the request is materializing/validating the rest of its metadata.
        with closing(sqlite3.connect(system_env['db'], timeout=0.05, isolation_level=None)) as writer:
            writer.execute('BEGIN IMMEDIATE')
            writer.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
            writer.execute('COMMIT')
        return dict(status='HEALTHY')

    response = system_get(reader, component)(request(system_env['owner']))
    assert response.status_code == 200, response.content
    assert SchedulerLease.objects.get(pk=1).generation == 8


@pytest.mark.parametrize('component', ('HEALTH', 'SETTINGS'))
def test_operational_reader_cannot_write_and_restores_connection(system_env, component):
    now = timezone.now()
    SchedulerLease.objects.create(pk=1, owner='synthetic-scheduler', generation=7,
        heartbeat_at=now, expires_at=now + timedelta(seconds=30))

    def reader(owner_id):
        with connection.cursor() as cursor:
            cursor.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
        return dict(status='HEALTHY')

    response = system_get(reader, component)(request(system_env['owner']))
    assert response.status_code == 503
    assert SchedulerLease.objects.get(pk=1).generation == 7
    with connection.cursor() as cursor:
        assert cursor.execute('PRAGMA query_only').fetchone() == (0,)
        cursor.execute('UPDATE jobs_schedulerlease SET generation=8 WHERE id=1')
    assert SchedulerLease.objects.get(pk=1).generation == 8


def test_reader_failure_restores_existing_query_only_mode(system_env):
    def reader(owner_id):
        raise ValueError('synthetic invalid evidence')

    with connection.cursor() as cursor:
        cursor.execute('PRAGMA query_only=ON')
    try:
        assert system_get(reader, 'HEALTH')(request(system_env['owner'])).status_code == 503
        with connection.cursor() as cursor:
            assert cursor.execute('PRAGMA query_only').fetchone() == (1,)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA query_only=OFF')
