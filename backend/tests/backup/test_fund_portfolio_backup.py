import sqlite3
from shutil import copyfile
from datetime import timedelta

import pytest
from pam.backup import split_all_sources_contract as contract, fund_portfolios
from pam.backup.restore import RestoreInvalid
from pam.backup.split_contract import projection
from pam.core.values import utc_now
from tests.collector.test_retention_foundation import env, market_template
from tests.market.test_fund_portfolio_store import seed, sample


def test_projection_and_corruption(env, monkeypatch):
    seed(env)
    seed(env, 2)
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    cutoff = utc_now()+timedelta(minutes=1)
    with sqlite3.connect(env['db']) as database:
        personal = projection(database)
        tables, *_ = contract.select_projection(database, cutoff.isoformat(), personal)
    contract.validate_tables(tables)
    objects = contract._objects(tables)
    monkeypatch.setattr('pam.market.fund_portfolio_store.parse_report', lambda *a, **kw: sample())
    fund_portfolios.validate_originals(objects, env['store'].read)
    with pytest.raises(RestoreInvalid):
        fund_portfolios.validate_originals(objects, lambda key: b'corrupt')
    objects[fund_portfolios.SHARE].popitem()
    with pytest.raises(ValueError, match='CLOSURE'):
        fund_portfolios.validate_objects(objects, cutoff)
    tables.pop(fund_portfolios.RESULT)
    with pytest.raises(RestoreInvalid):
        contract.validate_tables(tables)
    contract.validate_tables({t: rows for t, rows in tables.items() if t not in fund_portfolios.TABLES})


def test_real_pdf_archive_without_live_queries(env, monkeypatch, market_template, tmp_path):
    from django.db import connection
    from pam.market import fund_portfolio_scope as scope
    from pam.market.fund_portfolio_transport import DocumentRequest
    from tests.market.test_fund_portfolio_collection_job import run
    from tests.market.test_fund_portfolio_parsers import chinese_pdf, cover, stocks, stock
    from tests.market.test_fund_portfolio_transport import Offline

    monkeypatch.setattr(scope, 'held_equity_share_codes', lambda **kw: ['016453'])

    class Client(Offline):
        def get(self, request):
            assert not connection.in_atomic_block
            if isinstance(request, DocumentRequest):
                return chinese_pdf([cover('016452', '016453') + stocks() + [stock(1, '600000')]])
            return super().get(request)

    assert run(env, Client('016452')) == {'failed': 0}
    env['m'].MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True, migration_complete=True)
    cutoff = (utc_now()+timedelta(minutes=1)).isoformat()
    with sqlite3.connect(env['db']) as database:
        personal = projection(database)
        tables, *_ = contract.select_projection(database, cutoff, personal)
    with connection.execute_wrapper(lambda *args: pytest.fail('archive queried live database')):
        contract.validate_semantics(tables, cutoff, personal)
        contract.validate_body_provenance(tables, env['store']._read_bytes, cutoff)

    target = tmp_path / 'portfolio-restore.scratch.sqlite3'
    copyfile(market_template, target)
    with sqlite3.connect(target) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        before = projection(database)
        contract.import_projection(database, tables)
        assert contract.read_tables(database) == tables
        assert projection(database) == before
        assert not database.execute('PRAGMA foreign_key_check').fetchall()
