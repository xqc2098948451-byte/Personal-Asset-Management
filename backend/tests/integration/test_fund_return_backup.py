import sqlite3
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from shutil import copyfile
from types import SimpleNamespace

import pytest

from django.db.migrations.loader import MigrationLoader
from pam.backup import split_all_sources_contract as contract
from pam.backup.schema_compat import trusted_migrations
from pam.market.fund_return_store import archive_evidence,publish_comparison
from pam.market.dividend_live_nav import catalog
from pam.market.dividend_return_store import publish as publish_dividend, read as read_dividend
from pam.market.fund_return_parsers import parse_domestic_report
from tests.collector.test_retention_foundation import env,market_template


def test_report_schema_projection_and_native_restore(env,market_template,tmp_path):
    from pam.backup.split_contract import projection as personal_projection
    from pam.market.models import MarketState
    from pam.market.fund_return_models import FundReturnComparison
    at=datetime.now(timezone.utc)
    archive_evidence(body=b'catalog',url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=13137',
        captured_at=at,store=env['store'],write_guard=lambda:None)
    publish_comparison('SP500','2026Q3',at=at)
    MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
    cutoff=(at+timedelta(minutes=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal=personal_projection(db);tables=contract.select_projection(db,cutoff,personal)[0]
    assert len(contract.records(tables,'market_fundreturncomparison'))==1
    assert len(contract.records(tables,'market_fundreturnevidence'))==1
    contract.validate_semantics(tables,cutoff,personal)
    contract.validate_body_provenance(tables,env['store'].read,cutoff)
    restored=tmp_path/'reports-restored.sqlite3';copyfile(market_template,restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db,tables)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert contract.read_tables(db)==tables
    current=set(MigrationLoader(None).disk_migrations)
    assert not trusted_migrations([list(v) for v in sorted(current-{('market','0034_dividend_data_revisions'),
        ('market','0033_dividend_return_observations')})])
    assert trusted_migrations([list(v) for v in sorted(current-{('market','0035_trading_calendars'),
        ('market','0034_dividend_data_revisions'),('market','0033_dividend_return_observations')})])
    assert trusted_migrations([list(v) for v in sorted(current-{('market','0032_fund_return_comparisons'),
                                                        ('market','0035_trading_calendars'),
                                                        ('market','0034_dividend_data_revisions'),
                                                        ('market','0033_dividend_return_observations')})])


def test_dividend_deviation_publication_and_backup_closure(env, market_template, tmp_path):
    from pam.backup.split_contract import projection as personal_projection
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.models import MarketState

    at = datetime.now(timezone.utc)
    evidence = archive_evidence(body=b'%PDF-1.4 integration fixture',
        url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1608323',
        captured_at=at, store=env['store'], write_guard=lambda: None)
    shares = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                         target_index=row['index_code']) for code, row in catalog()['shares'].items()}
    text = ('009051 009052 022925 易方达中证红利ETF联接2026年第3季度报告 '
            '3.2.1基金份额净值增长率'
            '易方达中证红利ETF联接A 阶段 过去三个月10.36%0.95%8.91%0.96%1.45%-0.01%'
            '易方达中证红利ETF联接C 阶段 过去三个月10.33%0.95%8.91%0.96%1.42%-0.01%'
            '易方达中证红利ETF联接Y 阶段 过去三个月10.37%0.95%8.91%0.96%1.46%-0.01%'
            '3.2.2自基金合同生效以来')
    for row in parse_domestic_report('009051', '2026Q3', text,
                                     shares=shares, include_benchmark=True):
        published = publish_dividend(row, '2026-10-27', evidence,
                                     observed_at=at, write_guard=lambda: None)
        published.clean()
    assert DividendReturnObservation.objects.count() == 3
    values = {row['share_code']: row for row in read_dividend('2026Q3', at=at)}
    assert len(values) == 149
    assert [values[code]['deviation_pp'] for code in ('009051', '009052', '022925')] == [
        '1.45', '1.42', '1.46']
    assert values['009051']['benchmark_return_pct'] == '8.91'
    MarketState.objects.filter(pk=1).update(protection_complete=True, integrity_ok=True,
                                            migration_complete=True)
    cutoff = (at + timedelta(minutes=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal = personal_projection(db)
        tables = contract.select_projection(db, cutoff, personal)[0]
    assert len(contract.records(tables, 'market_dividendreturnobservation')) == 3
    contract.validate_semantics(tables, cutoff, personal)
    restored = tmp_path / 'dividend-restored.sqlite3'
    copyfile(market_template, restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db, tables)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert contract.read_tables(db) == tables


@pytest.mark.parametrize('stage', ['自基金合同生效起至今', '过去三周'])
def test_dividend_legacy_missing_report_value_replays_exact_original(stage, monkeypatch):
    from pam.backup.dividend_returns import validate_originals
    from pam.backup.restore import RestoreInvalid
    from pam.market.dividend_return_store import make_payload
    from tests.integration.test_dividend_return_collection import REPORT

    body = b'%PDF-1.4 original archived dividend report fixture'
    text = REPORT.replace('过去三个月10.36%', stage + '10.36%', 1)
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf', lambda original: text)
    archived_payload = make_payload(dict(
        share_code='009051', share_class='A', parent_code='009051', index='000922', currency='CNY',
        period='2026Q3', status='PENDING', nav_return_pct=None, benchmark_return_pct=None,
        reason='FULL_PERIOD_RETURN_MISSING'), '2026-10-27')
    row = SimpleNamespace(share_code='009051', period='2026Q3', payload=archived_payload,
                          evidence=SimpleNamespace(body_id=sha256(body).hexdigest()))
    objects = {'market_dividendreturnobservation': {'archived-share': row}}
    validate_originals(objects, lambda digest: body)
    assert archived_payload['reason'] == 'FULL_PERIOD_RETURN_MISSING'

    with pytest.raises(RestoreInvalid, match='raw hash differs'):
        validate_originals(objects, lambda digest: body + b' changed')

    row.payload = dict(archived_payload, benchmark_return_pct='8.91')
    with pytest.raises(RestoreInvalid, match='performance original differs'):
        validate_originals(objects, lambda digest: body)
