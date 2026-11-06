"""Real EID PDF: original -> normalized snapshot -> closed native restore."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace
import sqlite3

from tests.integration.test_fund_product_summary_collection import active, parts, AT, CODE
from tests.collector.test_retention_foundation import env, market_template


def test_official_pdf_projection_restores_with_originals_and_guards(active,market_template,tmp_path):
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.split_contract import projection as personal_projection
    from pam.market.models import MarketState
    from pam.market.fund_product_summary_runtime import run_product_summaries
    fixture=Path(__file__).resolve().parents[3]/'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106'
    context,clock=active
    class Wire:
        def get(self,request,*,guard):
            guard()
            name=CODE+'-catalog.json' if request.kind=='summary' else str(request.offset)+'.pdf'
            return SimpleNamespace(body=(fixture/name).read_bytes(),url=request.url.replace('https://','http://',1),
                fetched_at=clock[0],headers={'content-type':'application/json' if request.kind=='summary' else 'application/pdf'})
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
    assert len(contract.records(tables,'market_fundproductsummaryevidence'))==5
    contract.validate_semantics(tables,cutoff,personal)
    contract.validate_body_provenance(tables,context['store'].read,cutoff)
    restored=tmp_path/'official-native-restore.sqlite3';copyfile(market_template,restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db,tables)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert contract.read_tables(db)==tables
        import pytest
        with pytest.raises(sqlite3.IntegrityError,match='IMMUTABLE_RECORD'):
            db.execute('UPDATE market_fundproductsummarysnapshot SET payload_hash=payload_hash')
