from datetime import timedelta
from hashlib import sha256
import json
import sqlite3

import pytest
from tests.integration.test_all_source_market_backup import all_sources, env, market_template, history_env, roots, load
from tests.collector.test_fund_disclosure_store import (
    DACHENG_CAPTURE, announcement, dacheng_announcement, dacheng_originals, metadata,
)
from tests.collector.test_fund_disclosures import detail


def test_current_disclosures_and_originals_restore_through_existing_split_package(all_sources,tmp_path,monkeypatch):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=all_sources; meta=metadata(e,detail()); ann=announcement(e)
    from django.conf import settings
    from pam.core.transactions import read_generation
    from tests.unit.test_strategy_schema import configured_candidate
    from pam.strategy.service import current_activation,preview,create_version
    monkeypatch.setattr(settings,'PAM_AUTH_KEY_CONFIGURED',True)
    e['owner'].username='owner';e['owner'].save(update_fields=['username'])
    base=current_activation().strategy_version
    candidate=configured_candidate()
    candidate['parameters']['bond.duration.target']['value']='2.4'
    candidate['parameters']['bond.duration.lower']['value']='1'
    candidate['parameters']['bond.duration.upper']['value']='3'
    proposed=preview(candidate=candidate,base_version=str(base.pk),base_generation=read_generation(),actor=e['owner'],session_key='split-v2')
    version=create_version(candidate=proposed['candidate'],base_version=proposed['base_version'],
        base_generation=proposed['base_generation'],preview_id=proposed['preview_id'],content_hash=proposed['content_hash'],
        challenge=proposed['challenge'],idempotency_key='split-v2',actor=e['owner'],session_key='split-v2').version
    from pam.backup.split_restore import _ForeignKeysOnSchemaEditor
    original=_ForeignKeysOnSchemaEditor._remake_table; checked=[]
    def guarded(editor,model,*args,**kwargs):
        raw=editor.connection.connection
        assert raw.execute('PRAGMA foreign_keys').fetchone()==(1,)
        result=original(editor,model,*args,**kwargs)
        assert raw.execute('PRAGMA foreign_keys').fetchone()==(1,)
        if {c.name for c in model._meta.constraints} & {'strategy_version_schema_v1_v2','strategy_version_schema_v1_v2_v3'}:checked.append(True)
        return result
    monkeypatch.setattr(_ForeignKeysOnSchemaEditor,'_remake_table',guarded)
    packages,restores=roots(tmp_path)
    result=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,result.market_record)
    assert len(payload['tables']['market_funddisclosure']['rows'])==2
    receipt=restore_split_backup(result,packages,restores,'with-fund-disclosures',owner=e['owner'])
    assert receipt.status=='PASS'
    assert checked==[True,True]
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute('SELECT count(*) FROM market_funddisclosure').fetchone()==(2,)
        assert db.execute('SELECT schema_version FROM strategy_strategyversion WHERE id=?',(version.pk.hex,)).fetchone()==(3,)
        assert db.execute("SELECT canonical_value FROM strategy_strategyparameter WHERE strategy_version_id=? AND key='bond.benchmark.curve.CYCC000'",(version.pk.hex,)).fetchone()==('"0.5"',)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_backup_projection_includes_new_notice_catalog_and_body_closure(all_sources,tmp_path):
    from pam.backup.split_market import create_split_backup
    e=all_sources; ann=announcement(e)
    packages,_=roots(tmp_path)
    result=create_split_backup(e['store'],packages,owner=e['owner'])
    _,payload=load(packages,result.market_record)
    raw=payload['tables']['market_rawbody']
    ids={r[raw['columns'].index('content_hash')]for r in raw['rows']}
    assert {ann.evidence.body_id,ann.catalog_evidence.body_id} <= ids


def test_split_backup_replays_both_versions_of_the_same_notice(all_sources, tmp_path):
    from pam.backup import split_all_sources_contract
    from pam.backup.restore import RestoreInvalid
    from pam.backup.split_market import create_split_backup, restore_split_backup
    from pam.market.contracts import canonical
    from pam.market.fund_announcements import DUAL_CHANNEL_PARSER_VERSION, PARSER_VERSION

    env = all_sources
    row, body = dacheng_originals()
    legacy = dacheng_announcement(env, row, body)
    corrected = dacheng_announcement(env, row, body, at=DACHENG_CAPTURE + timedelta(minutes=1),
                                     parser_version=DUAL_CHANNEL_PARSER_VERSION)
    assert legacy.payload['parse_status'] == 'PENDING' and corrected.payload['parse_status'] == 'PARSED'
    packages, restores = roots(tmp_path)
    result = create_split_backup(env['store'], packages, owner=env['owner'])
    receipt = restore_split_backup(result, packages, restores, 'versioned-notice', owner=env['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(receipt.target / 'database.sqlite3') as db:
        rows = db.execute('SELECT payload FROM market_funddisclosure WHERE document_id=? ORDER BY observed_at',
                          ('1626195',)).fetchall()
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    payloads = [json.loads(payload) for payload, in rows]
    assert [payload['parser_version'] for payload in payloads] == [PARSER_VERSION, DUAL_CHANNEL_PARSER_VERSION]
    assert payloads == [legacy.payload, corrected.payload]

    manifest, package = load(packages, result.market_record)
    tables = package['tables']
    disclosures = tables['market_funddisclosure']
    columns = disclosures['columns']
    archived = next(row for row in disclosures['rows'] if row[columns.index('id')] == corrected.pk.hex)
    forged = json.loads(archived[columns.index('payload')])
    event = forged['events'][0]
    event['limit'] = '49'
    event.pop('revision')
    event['revision'] = sha256(canonical(event).encode()).hexdigest()
    archived[columns.index('payload')] = canonical(forged)
    archived[columns.index('payload_hash')] = sha256(canonical(forged).encode()).hexdigest()
    with pytest.raises(RestoreInvalid, match='Fund disclosure parsed original differs'):
        split_all_sources_contract.validate_body_provenance(tables, env['store'].read, manifest['snapshot_at'])
