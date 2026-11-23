"""Real EID PDF: original -> normalized snapshot -> closed native restore."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace
import json
import sqlite3

import pytest

from tests.integration.test_fund_product_summary_collection import active, parts, AT, CODE
from tests.collector.test_retention_foundation import env, market_template


@pytest.mark.parametrize('supplemented,shared', [(False,False), (True,False), (False,True)])
def test_official_pdf_projection_restores_with_originals_and_guards(
        active, market_template, tmp_path, monkeypatch, supplemented, shared):
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.split_contract import projection as personal_projection
    from pam.market import eid_product_summaries, fund_fee_supplement, fund_prospectus_pdf
    from pam.market.models import MarketState
    from pam.market.fund_product_summary_models import FundProductSummaryEvidence
    from pam.market.fund_product_summary_runtime import run_product_summaries
    fixture=Path(__file__).resolve().parents[3]/'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106'
    context,clock=active
    prospectus_id = 1600002
    if shared:
        from pam.market.fund_return_store import archive_evidence
        from pam.market.eid_product_summaries import document_url
        archive_evidence(body=(fixture/'1502144.pdf').read_bytes(), url=document_url('1502144'),
                         captured_at=AT-timedelta(days=1), store=context['store'], write_guard=lambda:None)
    if supplemented:
        def missing_subscription(*args):
            raise ValueError('EID_SUMMARY_PURCHASE_NOT_EXPLICIT')
        monkeypatch.setattr(eid_product_summaries, 'subscription_tiers', missing_subscription)
        monkeypatch.setattr(fund_prospectus_pdf, 'extract_prospectus', lambda body: 'synthetic prospectus')
        monkeypatch.setattr(fund_fee_supplement, 'parse_subscription',
                            lambda *args, **kwargs: dict(lower='0', upper=None, kind='RATE', value='0'))

    class Wire:
        def get(self,request,*,guard):
            guard()
            assert not (shared and request.kind == 'document' and request.offset == 1502144)
            if request.kind == 'prospectus':
                row = dict(fundCode=request.code, uploadInfoId=prospectus_id, reportCode='FA010030',
                           tableName='PDF', reportName='示例招募说明书更新', reportSendDate='2026-11-01')
                body = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
            elif supplemented and request.offset == prospectus_id:
                body = b'%PDF-1.7 synthetic prospectus fixture'
            else:
                name = CODE + '-catalog.json' if request.kind == 'summary' else str(request.offset) + '.pdf'
                body = (fixture / name).read_bytes()
            return SimpleNamespace(body=body, url=request.url.replace('https://','http://',1),
                fetched_at=clock[0], headers={'content-type':
                    'application/pdf' if request.kind == 'document' else 'application/json'})
    outcome=run_product_summaries(at=clock[0],store=context['store'],owners=context['owners'],guard=lambda:None,
        write_guard=lambda:None,client=Wire(),codes=(CODE,))
    assert outcome['succeeded']==1, outcome
    MarketState.objects.filter(pk=1).update(integrity_ok=True,migration_complete=True,protection_complete=True)
    cutoff=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
    with sqlite3.connect(context['db']) as db:
        personal=personal_projection(db)
        projection=contract.select_projection(db,cutoff,personal)
        tables=projection[0]
    assert len(contract.records(tables,'market_fundproductsummarysnapshot'))==1
    assert len(contract.records(tables,'market_fundproductsummaryevidence')) == (7 if supplemented else 5)
    with monkeypatch.context() as restore:
        def no_source_query(*args, **kwargs):
            pytest.fail('Independent restore must not query the source evidence table.')
        restore.setattr(FundProductSummaryEvidence.objects, 'filter', no_source_query)
        contract.validate_semantics(tables,cutoff,personal)
    contract.validate_body_provenance(tables,context['store'].read,cutoff)
    restored=tmp_path/'official-native-restore.sqlite3';copyfile(market_template,restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db,tables)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert contract.read_tables(db)==tables
        with pytest.raises(sqlite3.IntegrityError,match='IMMUTABLE_RECORD'):
            db.execute('UPDATE market_fundproductsummarysnapshot SET payload_hash=payload_hash')
