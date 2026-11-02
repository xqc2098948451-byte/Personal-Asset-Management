import sqlite3

import pytest
from tests.integration.test_all_source_market_backup import all_sources, env, market_template, history_env, roots, load
from tests.collector.test_fund_disclosure_store import metadata, announcement
from tests.collector.test_fund_disclosures import detail


def test_current_disclosures_and_originals_restore_through_existing_split_package(all_sources,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    e=all_sources; meta=metadata(e,detail()); ann=announcement(e)
    packages,restores=roots(tmp_path)
    result=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,result.market_record)
    assert len(payload['tables']['market_funddisclosure']['rows'])==2
    receipt=restore_split_backup(result,packages,restores,'with-fund-disclosures',owner=e['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute('SELECT count(*) FROM market_funddisclosure').fetchone()==(2,)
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
