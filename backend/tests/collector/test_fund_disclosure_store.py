from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import importlib

import pytest
from django.db import connection, IntegrityError
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_fund_disclosures import detail

NOW = datetime(2026, 11, 2, 1, tzinfo=timezone.utc)
DACHENG_CAPTURE = datetime(2026, 11, 27, 10, tzinfo=timezone.utc)


def store(): return importlib.import_module('pam.market.fund_disclosure_store')


def metadata(env, raw, at=NOW):
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    mod=store(); spec=mod.live_spec('METADATA','000834')
    evidence=archive(register_source(spec),env['store'],raw,fetched_at=at,mime_type='text/html',
        request_path=spec.paths[0],parser_version=mod.VERSION)
    return mod.publish_metadata('000834',raw,evidence=evidence,owners=env['owners'])


def announcement(env, *, amount='100', at=NOW):
    import json
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    from tests.collector.test_fund_announcements import WJ
    mod=store(); parent='019441'
    row=dict(fundCode=parent,fundId=13137,reportName='调整大额申购业务金额限制的公告',
        reportSendDate='2026-10-21',uploadInfoId=1595894,tableName='PDF')
    catalog_body=json.dumps(dict(aaData=[row],iTotalRecords=1,iTotalDisplayRecords=1)).encode()
    catalog_spec=mod.live_spec('CATALOG',parent)
    cat=archive(register_source(catalog_spec),env['store'],catalog_body,fetched_at=at,mime_type='application/json',
        request_path=catalog_spec.paths[0],parser_version=mod.VERSION)
    raw=('<html>'+WJ.replace('100元',amount+'元')+'</html>').encode()
    spec=mod.live_spec('ANNOUNCEMENT',parent)
    ev=archive(register_source(spec),env['store'],raw,fetched_at=at,mime_type='text/html',
        request_path=spec.paths[0],parser_version=mod.VERSION)
    return mod.publish_announcement(parent,raw,row,evidence=ev,catalog_evidence=cat,owners=env['owners'])


def dacheng_originals():
    from pam.market.confirmed_funds import catalog
    from tests.collector.test_fund_announcements import DACHENG
    from tests.integration.test_dividend_data_backup import pdf_original

    parent = '000834'
    row = dict(fundCode=parent, fundId=int(catalog()['parents'][parent]['fund_id']), uploadInfoId=1626195,
               reportSendDate='2026-11-27', tableName='PDF', reportName='大成纳斯达克100指数基金调整大额申购业务的公告')
    return row, pdf_original(DACHENG)


def dacheng_announcement(env, row, body, *, at=DACHENG_CAPTURE, **kwargs):
    import json
    from pam.market.evidence import archive
    from pam.market.registry import register_source

    mod = store()
    parent = row['fundCode']
    catalogue = json.dumps(dict(aaData=[row], iTotalRecords=1, iTotalDisplayRecords=1)).encode()
    cat = mod.live_spec('CATALOG', parent)
    doc = mod.live_spec('ANNOUNCEMENT', parent)
    cat_evidence = archive(register_source(cat), env['store'], catalogue, fetched_at=at,
        mime_type='application/json', request_path=cat.paths[0], parser_version=mod.VERSION)
    evidence = archive(register_source(doc), env['store'], body, fetched_at=at,
        mime_type='application/pdf', request_path=doc.paths[0], parser_version=mod.VERSION)
    return mod.publish_announcement(parent, body, row, evidence=evidence, catalog_evidence=cat_evidence,
                                    owners=env['owners'], **kwargs)


def test_two_channels_per_share_are_valid_but_repeating_a_channel_is_not(env):
    from pam.market.contracts import canonical
    from pam.market.fund_announcements import DUAL_CHANNEL_PARSER_VERSION

    row, body = dacheng_originals()
    saved = dacheng_announcement(env, row, body, parser_version=DUAL_CHANNEL_PARSER_VERSION)
    assert saved.payload['parse_status'] == 'PARSED'
    assert len(saved.payload['events']) == 4
    saved.clean()

    duplicate = dict(saved.payload['events'][0], limit='49')
    duplicate.pop('revision')
    duplicate['revision'] = sha256(canonical(duplicate).encode()).hexdigest()
    saved.payload['events'].append(duplicate)
    saved.payload_hash = sha256(canonical(saved.payload).encode()).hexdigest()
    with pytest.raises(ValueError, match='Incomplete exact CNY announcement event set'):
        store().validate_record(saved)


def test_dual_channel_correction_applies_from_effective_date_with_old_pending_preserved(env):
    from pam.market.fund_announcements import DUAL_CHANNEL_PARSER_VERSION
    from pam.market.fund_disclosures import select_constraint_events

    row, body = dacheng_originals()
    pending = dacheng_announcement(env, row, body)
    published = dacheng_announcement(env, row, body, at=DACHENG_CAPTURE + timedelta(minutes=1),
                                     parser_version=DUAL_CHANNEL_PARSER_VERSION)
    assert pending.payload['parse_status'] == 'PENDING'
    assert [r.pk for r in store().current_events(at=pending.observed_at)] == [pending.pk]
    assert [r.pk for r in store().current_events(at=published.observed_at)] == [pending.pk, published.pk]
    events = pending.payload['events'] + published.payload['events']
    for code in ('000834', '008971'):
        for channel, cap in (('MANAGER_OWN_DIRECT', '50'), ('OTHER', '5')):
            select = lambda day: select_constraint_events(events, code=code, currency='CNY', on_date=day, channel=channel)
            assert select(date(2026, 11, 29))['status'] == 'UNKNOWN'
            rule = select(date(2026, 11, 30))
            assert (rule['status'], rule['limit'], rule['aggregation_codes']) == ('LIMITED', cap, [code])


def test_metadata_is_immutable_idempotent_and_pins_the_actual_body(env):
    mod=store(); first=metadata(env,detail()); again=metadata(env,detail(),NOW+timedelta(minutes=1))
    assert first.pk==again.pk
    assert mod.current_metadata()['000834'].pk==first.pk
    assert first.payload['body_sha256']==sha256(detail()).hexdigest()
    assert env['m'].RetentionPin.objects.filter(owner_id=mod.OWNER,target_identity=first.evidence.body_id).exists()
    with pytest.raises(IntegrityError):
        with connection.cursor()as cursor:cursor.execute('UPDATE market_funddisclosure SET payload_hash=%s WHERE id=%s',['b'*64,first.pk.hex])


def test_metadata_can_return_to_prior_body_without_rewinding_its_observed_order(env):
    first=metadata(env,detail(document=123)); second=metadata(env,detail(document=456),NOW+timedelta(minutes=1))
    third=metadata(env,detail(document=123),NOW+timedelta(minutes=2))
    assert first.pk!=third.pk and store().current_metadata()['000834'].pk==third.pk
    assert second.payload!=third.payload


def test_mixed_parent_detail_only_publishes_its_cny_shares(env):
    result=metadata(env,detail())
    assert all(row['currency']=='CNY'for row in result.payload['shares'].values())


def test_newer_unparsed_notice_blocks_old_current_permission_by_publication_day():
    from pam.market.fund_disclosures import select_constraint_events
    old=dict(share_code='000834',currency='CNY',channel='ALL_CHANNELS',effective_date='2026-10-20',
        source_date='2026-10-19',status='OPEN',limit=None,revision='a'*64,supersedes=[])
    pending=dict(old,effective_date='2026-10-21',source_date='2026-10-21',status='UNKNOWN',revision='b'*64)
    assert select_constraint_events([old,pending],code='000834',currency='CNY',on_date=NOW.date())['status']=='UNKNOWN'


def test_publisher_checks_raw_bytes_against_retained_evidence(env):
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    mod=store();spec=mod.live_spec('METADATA','000834')
    ev=archive(register_source(spec),env['store'],detail(),fetched_at=NOW,mime_type='text/html',
        request_path=spec.paths[0],parser_version=mod.VERSION)
    with pytest.raises(ValueError):
        mod.publish_metadata('000834',detail(document=456),evidence=ev,owners=env['owners'])


def test_same_raw_body_can_publish_corrected_metadata_after_parser_fix(env,monkeypatch):
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    from pam.jobs import collection_context
    mod=store();parent='160213'
    body="<td id='sp_fundCode'>160213</td><td id='sp_fundName'>国泰纳斯达克100指数(QDII)</td>".encode()
    spec=mod.live_spec('METADATA',parent);source=register_source(spec)
    def capture(at):return archive(source,env['store'],body,fetched_at=at,mime_type='text/html',request_path=spec.paths[0],parser_version=mod.VERSION)
    parse=mod.parse_metadata
    with monkeypatch.context() as old:
        old.setattr(mod,'parse_metadata',lambda p,b:parse(p,b,legacy_replay=True))
        before=mod.publish_metadata(parent,body,evidence=capture(NOW),owners=env['owners'])
    monkeypatch.setattr(collection_context,'current',lambda:('fund-metadata',NOW,None))
    after=mod.publish_metadata(parent,body,evidence=capture(NOW+timedelta(minutes=1)),owners=env['owners'])
    assert before.pk!=after.pk
    assert before.payload['shares'][parent]['share_name'] is None
    assert after.payload['shares'][parent]['share_name']=='国泰纳斯达克100指数(QDII)'


def test_later_version_five_success_resolves_only_effective_share_and_older_pending():
    from datetime import date, timedelta
    from types import SimpleNamespace
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION

    base = dict(parent_code='000834', instance_id='1626195', source_date='2026-11-27',
                parser_version=CURRENT_PARSER_VERSION)
    pending = SimpleNamespace(pk='pending', observed_at=NOW,
        payload={**base, 'parse_status': 'PENDING', 'events': [{'share_code': '000834'}]})
    parsed = SimpleNamespace(pk='later', observed_at=NOW + timedelta(seconds=1),
        payload={**base, 'parse_status': 'PARSED', 'events': [
            {'share_code': '000834', 'effective_date': '2026-11-30'}]})
    assert store().has_pending_announcements([pending, parsed], on_date=date(2026, 11, 29))
    assert not store().has_pending_announcements([pending, parsed], on_date=date(2026, 11, 30))
    pending.observed_at = NOW + timedelta(seconds=2)
    assert store().has_pending_announcements([pending, parsed], on_date=date(2026, 11, 30))
