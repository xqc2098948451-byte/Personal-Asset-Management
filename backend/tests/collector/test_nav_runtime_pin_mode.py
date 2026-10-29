"""NAV runtime pin modes on the existing migrated scratch DB; no source HTTP."""
from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from django.db import connection

from tests.collector.test_fund_nav import (
    Client, NOW, api, contract, env, html, market_template,
)


def normal_adapter(env, client=None):
    return api().FundNAVAdapter(env['store'], env['owners'],
        client=client or Client(), validation_mode='NORMAL_V2')


@pytest.mark.parametrize('mode', ['UNKNOWN', 'NORMAL_V2 ', '', None, False, 1, [], {}])
def test_invalid_mode_is_rejected_before_owner_or_storage_mutation(env, mode):
    client = Client()
    resolvers = dict(env['owners'].resolvers)
    owners = list(env['m'].ProtectionOwner.objects.values())
    state = env['m'].MarketState.objects.values().get(pk=1)
    files = set(env['store'].root.rglob('*'))
    mutations = connection.connection.total_changes

    with pytest.raises(ValueError):
        api().FundNAVAdapter(env['store'], env['owners'],
            client=client, validation_mode=mode)

    assert connection.connection.total_changes == mutations
    assert env['owners'].resolvers == resolvers
    assert list(env['m'].ProtectionOwner.objects.values()) == owners
    assert env['m'].MarketState.objects.values().get(pk=1) == state
    assert set(env['store'].root.rglob('*')) == files
    assert client.calls == []


def test_normal_first_refresh_publishes_without_new_validation_pins(env):
    nav = normal_adapter(env)
    result = nav.refresh('000307', now=NOW)

    assert (result.status, result.reason, result.changed) == ('STALE', 'CALENDAR_UNKNOWN', True)
    assert result.nav.as_of_date == date(2026, 10, 12)
    assert result.nav.unit_nav == Decimal('1.2')
    assert result.nav.cumulative_nav == Decimal('2.3')
    row = result.rows[0]
    row.clean()
    row.source.clean()
    result.metadata.clean()
    admission = env['m'].SourceAdmission.objects.get(source=row.source)
    admission.clean()
    assert admission.contract_hash == contract().digest
    assert env['m'].RawMarketEvidence.objects.count() == 1
    assert env['m'].EvidenceParse.objects.get().observation_identity == row.pk
    assert row.evidence.body.availability == 'PRESENT'
    assert env['m'].ActiveScope.objects.filter(source=row.source, semantic_key=row.semantic_key).exists()
    record = env['m'].SourceValidationRecord.objects.get()
    assert (record.evidence_id, record.access_success, record.parse_success,
            record.new_data_date, record.validation_status) == (
        row.evidence_id, True, True, date(2026, 10, 12), 'NOT_VALIDATED')
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()
    current = env['m'].RetentionPin.objects.get(reference=f'NAV_CURRENT:{row.pk}')
    assert current.pin_class == 'LATEST_ACCEPTED_FALLBACK'
    assert env['owners'].resolve('wu013-fund-nav', current.reference) is True


def test_normal_repeated_and_newer_refresh_keep_attempts_and_retire_old_current(env):
    nav = normal_adapter(env, Client(body=html(day='2026-10-11')))
    first = nav.refresh('000307', now=NOW)
    current_groups = set(env['m'].RetentionPin.objects.values_list('group', flat=True))
    repeated = nav.refresh('000307', now=NOW)
    assert repeated.rows == first.rows and repeated.changed is False
    assert set(env['m'].RetentionPin.objects.values_list('group', flat=True)) == current_groups

    nav.client = Client()
    latest = nav.refresh('000307', now=NOW)
    assert latest.nav.as_of_date == date(2026, 10, 12)
    assert latest.rows[0].pk != first.rows[0].pk
    assert nav.current('000307', now=NOW).rows == latest.rows
    assert env['m'].Observation.objects.count() == 2
    assert env['m'].RawMarketEvidence.objects.count() == 3
    assert env['m'].EvidenceParse.objects.count() == 3
    records = env['m'].SourceValidationRecord.objects.order_by('recorded_at', 'id')
    assert list(records.values_list('new_data_date', flat=True)) == [date(2026, 10, 11), None, date(2026, 10, 12)]
    assert all(record.access_success and record.parse_success for record in records)
    assert set(env['m'].PinRelease.objects.values_list('group', flat=True)) == current_groups
    assert nav._resolve(f'NAV_CURRENT:{first.rows[0].pk}') is False
    assert nav._resolve(f'NAV_CURRENT:{latest.rows[0].pk}') is True
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()


def test_normal_restart_cannot_retire_existing_formal_validation_pins(env):
    legacy = api().FundNAVAdapter(env['store'], env['owners'],
        client=Client(body=html(day='2020-01-02'), fetched_at=NOW-timedelta(days=500)))
    old = legacy.refresh('000307', now=NOW).rows[0]
    formal = list(env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION'))
    assert {pin.target_kind for pin in formal} == {'observation', 'body'}
    groups = {pin.group for pin in formal}

    nav = normal_adapter(env)
    nav.validation_active = False  # The legacy switch must not close a formal window in V2.
    nav.refresh('000307', now=NOW)
    assert env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').count() == len(formal)
    for pin in formal:
        assert nav._resolve(pin.reference) is True
        assert env['owners'].resolve('wu013-fund-nav', pin.reference) is True
    for group in groups:
        with pytest.raises(ValueError, match='Unknown or active owner'):
            env['r'].release_pin_group(group, 'wu013-fund-nav',
                'Mode switch is not validation retirement', env['owners'])
    assert not env['m'].PinRelease.objects.filter(group__in=groups).exists()
    assert env['service'].candidate(old.pk, NOW).reason == 'SOURCE_VALIDATION'
    assert env['service'].body_candidate(old.evidence.body_id, NOW).reason == 'SOURCE_VALIDATION'


@pytest.mark.parametrize('explicit', [False, True], ids=['default', 'explicit-legacy'])
def test_legacy_mode_keeps_new_pins_and_its_existing_explicit_close_protocol(env, explicit):
    options = {'validation_mode': 'LEGACY_VALIDATION_V1'} if explicit else {}
    nav = api().FundNAVAdapter(env['store'], env['owners'], client=Client(), **options)
    nav.refresh('000307', now=NOW)
    formal = list(env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION'))
    assert {pin.target_kind for pin in formal} == {'observation', 'body'}
    assert all(env['owners'].resolve('wu013-fund-nav', pin.reference) is True for pin in formal)

    nav.validation_active = False
    for group in {pin.group for pin in formal}:
        env['r'].release_pin_group(group, 'wu013-fund-nav',
            'Existing isolated legacy validation close protocol', env['owners'])
    nav.refresh('000307', now=NOW)
    assert env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').count() == len(formal)
    assert all(env['owners'].resolve('wu013-fund-nav', pin.reference) is False for pin in formal)
    assert set(env['m'].PinRelease.objects.values_list('group', flat=True)) == {pin.group for pin in formal}


@pytest.mark.parametrize('failure,body,access', [
    (ValueError('DNS unsafe'), None, False),
    (httpx.TimeoutException('timeout'), None, False),
    (None, html(unit='NaN'), True),
], ids=['rejected-transport', 'timeout', 'bad-nav'])
def test_normal_failed_refresh_preserves_last_good_and_records_failed_attempt(env, failure, body, access):
    nav = normal_adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(body=body, failure=failure)
    result = nav.refresh('000307', now=NOW+timedelta(days=1))

    assert (result.status, result.reason) == ('STALE', 'REFRESH_FAILED')
    assert result.nav == old.nav and result.rows == old.rows
    assert result.nav.as_of_date == date(2026, 10, 12)
    assert env['m'].Observation.objects.count() == 1
    assert env['m'].RawMarketEvidence.objects.count() == 1
    assert env['m'].EvidenceParse.objects.count() == 1
    assert env['m'].SourceValidationRecord.objects.count() == 2
    failed = env['m'].SourceValidationRecord.objects.get(parse_success=False)
    assert (failed.access_success, failed.evidence_id, failed.new_data_date,
            failed.validation_status) == (access, None, None, 'NOT_VALIDATED')
    assert nav._resolve(f'NAV_CURRENT:{old.rows[0].pk}') is True
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()


def test_normal_old_date_response_does_not_replace_latest_or_claim_new_date(env):
    nav = normal_adapter(env)
    old = nav.refresh('000307', now=NOW)
    nav.client = Client(body=html(day='2026-10-11', unit='1.1'))
    result = nav.refresh('000307', now=NOW)

    assert result.nav == old.nav and result.rows == old.rows
    assert env['m'].Observation.objects.count() == 2
    assert env['m'].RawMarketEvidence.objects.count() == 2
    assert env['m'].EvidenceParse.objects.count() == 2
    record = env['m'].SourceValidationRecord.objects.get(new_data_date=None)
    assert record.access_success and record.parse_success
    assert record.evidence.as_of_date == date(2026, 10, 11)
    assert not env['m'].PinRelease.objects.exists()
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()


def test_normal_conflict_survives_failed_refresh_and_later_business_date(env):
    nav = normal_adapter(env, Client(body=html(day='2026-10-11')))
    first = nav.refresh('000307', now=NOW)
    nav.client = Client(body=html(day='2026-10-11', unit='1.3'))
    conflict = nav.refresh('000307', now=NOW)
    assert conflict.status == 'CONFLICT' and conflict.nav is None and len(conflict.rows) == 2
    assert first.rows[0].pk in {row.pk for row in conflict.rows}
    assert env['m'].SourceValidationRecord.objects.filter(new_data_date=None, parse_success=True).count() == 1

    nav.client = Client(failure=ValueError('refresh failed'))
    failed = nav.refresh('000307', now=NOW)
    assert (failed.status, failed.reason, failed.nav) == ('CONFLICT', 'UNRESOLVED_CONFLICT', None)
    assert {row.pk for row in failed.rows} == {row.pk for row in conflict.rows}
    nav.client = Client()
    latest = nav.refresh('000307', now=NOW)
    assert latest.nav.as_of_date == date(2026, 10, 12)
    for row in conflict.rows:
        assert nav._resolve(f'NAV_CURRENT:{row.pk}') is True
        groups = env['m'].RetentionPin.objects.filter(
            reference=f'NAV_CURRENT:{row.pk}', pin_class='UNRESOLVED_CONFLICT').values_list('group', flat=True)
        assert groups.exists()
        assert not env['m'].PinRelease.objects.filter(group__in=groups).exists()
    assert env['m'].Observation.objects.count() == 3
    assert env['m'].RawMarketEvidence.objects.count() == 3
    assert env['m'].SourceValidationRecord.objects.count() == 4
    assert not env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').exists()
