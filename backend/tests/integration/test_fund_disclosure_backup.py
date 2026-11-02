import sqlite3

import pytest
from tests.integration.test_all_source_market_backup import all_sources, env, market_template, history_env, roots, load
from tests.collector.test_fund_disclosure_store import metadata, announcement
from tests.collector.test_fund_disclosures import detail


def test_current_disclosures_and_originals_restore_through_existing_split_package(all_sources,tmp_path,monkeypatch):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=all_sources; meta=metadata(e,detail()); ann=announcement(e)
    from copy import deepcopy
    from django.conf import settings
    from pam.core.transactions import read_generation
    from pam.strategy.schema import GROUP_SWITCHES
    from pam.strategy.service import configuration,current_activation,preview,create_version
    monkeypatch.setattr(settings,'PAM_AUTH_KEY_CONFIGURED',True)
    e['owner'].username='owner';e['owner'].save(update_fields=['username'])
    base=current_activation().strategy_version
    candidate=deepcopy(configuration(base));candidate['schema_version']=2
    candidate['parameters'].update({name:dict(type='boolean',unit='boolean',value=True)for name in GROUP_SWITCHES})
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
        if 'strategy_version_schema_v1_v2'in{c.name for c in model._meta.constraints}:checked.append(True)
        return result
    monkeypatch.setattr(_ForeignKeysOnSchemaEditor,'_remake_table',guarded)
    packages,restores=roots(tmp_path)
    result=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,result.market_record)
    assert len(payload['tables']['market_funddisclosure']['rows'])==2
    receipt=restore_split_backup(result,packages,restores,'with-fund-disclosures',owner=e['owner'])
    assert receipt.status=='PASS'
    assert checked==[True]
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute('SELECT count(*) FROM market_funddisclosure').fetchone()==(2,)
        assert db.execute('SELECT schema_version FROM strategy_strategyversion WHERE id=?',(version.pk.hex,)).fetchone()==(2,)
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
