"""Synthetic rows only, with no live parser or database dependencies."""
from dataclasses import FrozenInstanceError, asdict, dataclass
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import product

import pytest

from pam.accounts.statements import (
    DetectionResult, Dividend, RawStatementDocument, RegistryError, StatementDraft,
    StatementParserRegistry, Transaction, compute_period_share_bridge,
    deduplicate_dividends_and_txs, pair_custody_transfers, validate_statement_draft,
    verify_wealth_bridge_identity,
)
from pam.accounts.statements.contracts import validate_decimal_string
from pam.accounts.statements.parsers import efund_contract as ef

D = Decimal
SOURCE = b'TEST_DOCUMENT'
DIGEST = sha256(SOURCE).hexdigest()
KEY = 'FUND_TEST_A'
DAY = '2026-11-10'
OUT, IN = 'CUSTODY_TRANSFER_OUT', 'CUSTODY_TRANSFER_IN'


def tx(kind='PURCHASE', shares='10', agency='AGENCY_A', day=DAY, **changes):
    row = dict(normalized_fund_key=KEY, sales_agency=agency, confirmation_date=day,
               tx_type=kind, confirm_status='CONFIRMED', confirmed_shares=shares,
               amount='0', fee='0', amount_basis='ZERO_AMOUNT')
    return Transaction(**(row | changes))


def dividend(**changes):
    row = dict(normalized_fund_key=KEY, sales_agency='AGENCY_A', confirmation_date=DAY,
               mode='REINVEST', confirm_status='CONFIRMED', confirmed_shares='10.00', amount='12')
    return Dividend(**(row | changes))


def draft():
    return dict(schema_version='statement-draft-v1', channel='PDF_UPLOAD', source_digest=DIGEST,
                company_id='efund', parser_id='efund_pdf_v1', parser_version='1',
                account_alias='ACCT_TEST_01', period_start='2026-11-01', period_end='2026-11-30',
                holdings_snapshot=[dict(normalized_fund_key=KEY, sales_agency='AGENCY_A',
                                        shares='2', market_value='3.01'),
                                   dict(normalized_fund_key=KEY, sales_agency='AGENCY_B',
                                        shares='4', market_value='6.02')],
                reported_totals=dict(shares='6', market_value='9.03'),
                transactions=[asdict(tx())], dividends=[asdict(dividend())])


@pytest.mark.parametrize('bad', [None, True, 1, 1.5, D('1'), 'NaN', 'Infinity', '-Infinity',
                                 '+1', '01', '1.', '.1', ' 1', '1\n', '1e3', '１'])
def test_canonical_decimal_text_only(bad):
    with pytest.raises(ValueError):
        validate_decimal_string(bad)


@pytest.mark.parametrize(('key', 'bad'), [
    ('schema_version', 'v2'), ('source_digest', 'q' * 64), ('source_digest', 'a' * 63),
    ('period_start', '2026-11-31'), ('period_end', '20261130'), ('period_end', '2026-10-01'),
    ('account_alias', 'TEST_ACCT_01'), ('account_alias', 'ACCT_lower'), ('account_alias', 'ACCT_'),
    ('account_alias', 'ACCT_' + 'X' * 33), ('account_alias', 'ACCT_TEST\n'),
    ('account_alias', '1234'), ('channel', 'MAILBOX'), ('parser_id', '模拟姓名'),
])
def test_bad_envelope(key, bad):
    with pytest.raises(ValueError):
        validate_statement_draft(draft() | {key: bad})


@pytest.mark.parametrize('target', ['root', 'reported_totals', 'transactions', 'holdings_snapshot', 'dividends'])
@pytest.mark.parametrize('key', ['customer_name', 'owner_name', 'raw_account', 'extra'])
def test_reject_unknown_fields_without_echo(target, key):
    data = draft()
    node = data if target == 'root' else data[target]
    (node[0] if isinstance(node, list) else node)[key] = 'SYNTH_PRIVATE'
    with pytest.raises(ValueError) as error:
        validate_statement_draft(data)
    assert 'SYNTH_PRIVATE' not in str(error.value)


@pytest.mark.parametrize(('key', 'value'), [
    ('amount', '-1'), ('fee', '-0.01'), ('confirmed_shares', '-1'), ('fee', 1.5),
    ('confirmed_shares', 'NaN'), ('amount_basis', 'OTHER'), ('confirm_status', 'OK'),
    ('tx_type', 'TRANSFER'), ('confirmation_date', '2026-2-3'), ('sales_agency', '模拟姓名'),
    ('normalized_fund_key', 'RAW_TEST'), ('external_cashflow_effect', 1),
])
def test_strict_transaction(key, value):
    data = draft()
    data['transactions'][0][key] = value
    with pytest.raises(ValueError):
        validate_statement_draft(data)


def test_frozen_draft_roundtrip_and_non_destructive_total_warnings():
    data = draft()
    valid = validate_statement_draft(data)
    assert isinstance(valid, StatementDraft) and not valid.warnings
    assert isinstance(valid.holdings_snapshot, tuple)
    with pytest.raises(FrozenInstanceError):
        valid.holdings_snapshot[0].shares = '0'
    assert validate_statement_draft(asdict(valid)) == valid
    data['reported_totals'].update(market_value='9.04', shares='5')
    changed = validate_statement_draft(data)
    assert [(w.code, w.field, w.computed, w.reported) for w in changed.warnings] == [
        ('TOTAL_MISMATCH', 'shares', '6', '5'), ('TOTAL_MISMATCH', 'market_value', '9.03', '9.04')]
    assert valid.reported_totals.market_value == '9.03'
    assert changed.reported_totals.market_value == '9.04'
    assert validate_statement_draft(changed) == changed
    assert validate_statement_draft(asdict(changed)) == changed
    data['warnings'] = [asdict(changed.warnings[0])]
    with pytest.raises(ValueError, match='^INVALID_WARNINGS$'):
        validate_statement_draft(data)
    data['warnings'] = [{'code': 'TEST', 'raw_account': 'SYNTH_PRIVATE'}]
    with pytest.raises(ValueError):
        validate_statement_draft(data)


def test_efund_cross_table_link_without_inventing_codes():
    assert (ef.COMPANY_ID, ef.PARSER_ID, ef.PARSER_VERSION) == ('efund', 'efund_pdf_v1', '1')
    assert list(ef.TABLE_HEADERS.items()) == [
        ('当前账户余额合计表', ('基金名称', '基金代码', '当前余额(份)', '销售机构', '净值日期', '单位净值', '参考市值')),
        ('对账期内交易流水表', ('基金名称', '确认日期', '业务类型', '成交净值', '确认份额', '确认金额',
                          '手续费', '单位', '销售机构', '确认结果')),
        ('对账期内分红流水表', ('基金名称', '分红日期', '分红方式', '红利再投净值', '分红份额', '分红金额', '单位', '销售机构')),
    ]
    assert ef.normalize_fund_name(' 模拟基-\n金　Ａ ') == ef.normalize_fund_name('模拟基金A')
    assert ef.normalize_fund_name('模拟基金C') != ef.normalize_fund_name('模拟基金A')
    assert ef.money_market_name('模拟货\n币市场基金A') and not ef.money_market_name('模拟指数基金')
    assert ef.TX_TYPE_MAP == {
        '申购': 'PURCHASE', '定期定额申购': 'DCA_PURCHASE', '赎回': 'REDEMPTION',
        '转托管转入': IN, '转托管转出': OUT, '红利再投': 'DIVIDEND_REINVEST', '现金分红': 'CASH_DIVIDEND',
    }
    assert ef.CONFIRM_STATUS_MAP == {
        '确认成功': 'CONFIRMED', '确认失败': 'FAILED', '待确认': 'PENDING', '确认中': 'PENDING',
    }
    assert ef.DIVIDEND_MODE_MAP == {'红利再投': 'REINVEST', '现金分红': 'CASH'}


@dataclass(frozen=True)
class SyntheticParser:
    parser_id: str
    score: int
    company_id: str = 'efund'
    parser_version = '1'

    def detect(self, document):
        return DetectionResult(self.score > 0, self.score, 'TEST_LAYOUT')

    def parse(self, document):
        return validate_statement_draft(draft() | dict(parser_id=self.parser_id, company_id=self.company_id,
                                                        channel=document.channel, source_digest=document.source_digest))


def test_explicit_registration_and_no_score_tiebreaker():
    doc = RawStatementDocument(channel='PDF_UPLOAD', source_bytes=SOURCE, source_digest=DIGEST)
    assert 'TEST_DOCUMENT' not in repr(doc)
    registry = StatementParserRegistry()
    registry.register(SyntheticParser('miss', 0))
    with pytest.raises(RegistryError) as error:
        registry.select(doc)
    assert error.value.code == 'UNSUPPORTED_FORMAT'
    parser = SyntheticParser('first', 90)
    registry.register(parser)
    assert registry.select(doc) is parser
    assert parser.parse(doc).source_digest == DIGEST
    with pytest.raises(RegistryError, match='^DUPLICATE_PARSER$'):
        registry.register(parser)
    registry.register(SyntheticParser('second', 10, company_id='other_fund'))
    assert registry.list_parsers() == ('first', 'miss', 'second')
    with pytest.raises(RegistryError) as error:
        registry.select(doc)
    assert error.value.code == 'AMBIGUOUS_PARSER'


@pytest.mark.parametrize('channel', ['PDF_UPLOAD', 'EML_ATTACHMENT', 'WECHAT_DOWNLOAD'])
def test_same_document_identity_across_manual_channels(channel):
    doc = RawStatementDocument(channel=channel, source_bytes=SOURCE, source_digest=DIGEST)
    registry = StatementParserRegistry()
    parser = SyntheticParser('synthetic', 1)
    registry.register(parser)
    assert registry.detect(doc) == {'synthetic': DetectionResult(True, 1, 'TEST_LAYOUT')}
    parsed = registry.select(doc).parse(doc)
    assert (parsed.channel, parsed.source_digest) == (channel, DIGEST)


def test_registry_rejects_unstructured_detection_without_echoing_content():
    class InvalidParser(SyntheticParser):
        def detect(self, document):
            return document.text_pages

    registry = StatementParserRegistry()
    with pytest.raises(ValueError, match='^INVALID_PARSER_ID$'):
        registry.register(SyntheticParser('not.a.plugin', 1))
    registry.register(InvalidParser('bad', 1))
    doc = RawStatementDocument(channel='PDF_UPLOAD', source_digest=DIGEST, text_pages=['SYNTH_PRIVATE'])
    with pytest.raises(RegistryError, match='^INVALID_DETECTION$'):
        registry.select(doc)


def test_in_memory_source_is_required_and_bytes_must_match_digest():
    with pytest.raises(ValueError):
        RawStatementDocument(channel='PDF_UPLOAD', source_digest=DIGEST)
    with pytest.raises(ValueError):
        RawStatementDocument(channel='PDF_UPLOAD', source_digest=DIGEST, source_bytes=b'OTHER')
    pages = RawStatementDocument(channel='EML_ATTACHMENT', source_digest=DIGEST, text_pages=('模拟基金',))
    assert '模拟基金' not in repr(pages)


def test_pairing_preserves_rows_and_matches_one_to_one_at_inclusive_boundaries():
    rows = [tx(OUT), tx(OUT), tx(IN, agency='AGENCY_B', day='2026-11-13'),
            tx(IN, agency='AGENCY_C'), tx(IN, agency='AGENCY_D', day='2026-11-14')]
    result = pair_custody_transfers(rows)
    assert [r.pairing_status for r in result] == ['PAIRED'] * 4 + ['PENDING_PAIRING']
    assert result[0].pair_id == result[3].pair_id != result[1].pair_id == result[2].pair_id
    assert all(r.external_cashflow_effect is False for r in result)
    assert pair_custody_transfers(rows) == result
    assert compute_period_share_bridge('1', result[:4], [], '1').status == 'BALANCED'
    assert pair_custody_transfers(rows, max_day_gap=0)[2].pairing_status == 'PENDING_PAIRING'


@pytest.mark.parametrize('incoming', [
    tx(IN), tx(IN, '9', 'AGENCY_B'), tx(IN, agency='AGENCY_B', day='2026-11-09'),
    tx(IN, agency='AGENCY_B', normalized_fund_key='FUND_OTHER'),
    tx(IN, agency='AGENCY_B', confirm_status='PENDING'),
])
def test_unmatched_outflow_stays_visible(incoming):
    assert pair_custody_transfers([tx(OUT), incoming])[0].pairing_status == 'PENDING_PAIRING'


def test_only_cross_table_duplicates_cancel_one_for_one():
    reinvest = tx('DIVIDEND_REINVEST', external_cashflow_effect=True)
    assert reinvest.external_cashflow_effect is False
    other = dividend(sales_agency='AGENCY_B')
    divs = [dividend(), dividend(), other, dividend(mode='CASH', confirmed_shares='0')]
    trades, unique = deduplicate_dividends_and_txs([reinvest], divs)
    assert trades == (reinvest,) and unique == tuple(divs[1:])
    assert compute_period_share_bridge('0', trades, divs, '30').status == 'BALANCED'


def test_share_bridge_counts_only_confirmed_legs_and_exact_residual():
    rows = [tx(), tx(), tx('DCA_PURCHASE', '0.01'), tx('REDEMPTION', '2'), tx(IN, '5'),
            tx(OUT, '1'), tx(confirm_status='FAILED'), tx(confirm_status='PENDING')]
    with localcontext() as ctx:
        ctx.prec = 4
        result = compute_period_share_bridge('10000000000000000000000000000', rows,
            [dividend(), dividend(confirm_status='FAILED')], '10000000000000000000000000032.011')
    assert result.expected_closing == D('10000000000000000000000000032.01')
    assert (result.delta, result.status) == (D('0.001'), 'MISMATCH')


def test_money_fund_round_trip_preserves_both_equal_subscriptions():
    rows = [tx('PURCHASE', '100', amount='100', amount_basis='GROSS')] * 2
    rows.append(tx('REDEMPTION', '200', amount='200', amount_basis='NET'))
    assert compute_period_share_bridge(D(0), rows, [], D(0)).status == 'BALANCED'


def test_wealth_residual_is_signed_and_never_treated_as_verified_profit():
    result = verify_wealth_bridge_identity('5000', '5350', '100', '1000', '75', '25', '-1000')
    assert (result.expected_closing, result.delta, result.status) == (D('5050'), D('300'), 'MISMATCH')
    with pytest.raises(ValueError):
        verify_wealth_bridge_identity(1.5, '0', '0', '0', '0', '0', '0')


@pytest.mark.parametrize('field', ['confirmation_date', 'normalized_fund_key', 'confirmed_shares', 'sales_agency'])
def test_dedup_requires_every_identity_component(field):
    changes = dict(confirmation_date='2026-11-11', normalized_fund_key='FUND_TEST_B',
                   confirmed_shares='10.01', sales_agency='AGENCY_B')
    different = dividend(**{field: changes[field]})
    trades = [tx('DIVIDEND_REINVEST'), tx('DIVIDEND_REINVEST', confirm_status='FAILED')]
    _, kept = deduplicate_dividends_and_txs(trades, [different, dividend(), dividend()])
    assert kept == (different, dividend())


def test_malformed_pairing_and_mixed_funds_do_not_pass_silently():
    with pytest.raises(ValueError):
        pair_custody_transfers([], max_day_gap=-1)
    with pytest.raises(ValueError):
        tx(pair_id=1, pairing_status='PAIRED')
    with pytest.raises(ValueError):
        compute_period_share_bridge('0', [tx(), tx(normalized_fund_key='FUND_TEST_B')], [], '20')
    with pytest.raises(ValueError):
        compute_period_share_bridge('0', [], [], D('Infinity'))


def test_zero_transfers_ignore_upstream_cash_flags_even_without_a_pair():
    assert not tx(IN, external_cashflow_effect=True).external_cashflow_effect
    assert not tx(OUT, external_cashflow_effect=True).external_cashflow_effect
    assert not dividend(external_cashflow_effect=True).external_cashflow_effect
    result = pair_custody_transfers([tx(IN, '10.0', 'AGENCY_B'), tx(OUT, '10.00')])
    assert result[0].pair_id == result[1].pair_id == 2
    assert result[0].tx_type == IN and result[1].tx_type == OUT


@pytest.mark.parametrize(('key', 'bad'), [
    ('mode', 'REINVESTED'), ('amount', '-1.01'), ('confirmed_shares', '-1'), ('amount', '1E4'),
])
def test_invalid_dividend_facts(key, bad):
    with pytest.raises(ValueError):
        dividend(**{key: bad})


def test_no_assumed_aggregate_shares_and_no_rounding_under_low_precision():
    data = draft()
    data['reported_totals'] = {'market_value': '100000000000000000000.0001'}
    data['holdings_snapshot'][0]['market_value'] = '100000000000000000000'
    data['holdings_snapshot'][1]['market_value'] = '0.0001'
    with localcontext() as ctx:
        ctx.prec = 3
        assert not validate_statement_draft(data).warnings
    data['holdings_snapshot'][1]['market_value'] = '-1'
    with pytest.raises(ValueError):
        validate_statement_draft(data)


def test_normalization_removes_layout_hyphens_on_either_side_of_a_break():
    assert ef.normalize_fund_name('模拟基\n- 金 A') == '模拟基金A'
    assert ef.normalize_fund_name('模拟基- \r\n金 A') == '模拟基金A'
    assert ef.normalize_fund_name('模拟A-B') == '模拟A-B'


def test_detection_accepts_only_structured_machine_codes():
    with pytest.raises(ValueError):
        DetectionResult(True, True, 'TEST')
    with pytest.raises(ValueError):
        DetectionResult(True, 1, '模拟文本')
    with pytest.raises(ValueError):
        RawStatementDocument(channel='WECHAT_DOWNLOAD', source_digest=DIGEST, text_pages=[' '])


def test_pairing_avoids_false_pending_when_only_one_leg_has_an_alternative():
    # A can receive at C or B. B can only receive at C. Taking C for A strands B.
    rows = [tx(OUT, agency='AGENCY_A'), tx(OUT, agency='AGENCY_B'),
            tx(IN, agency='AGENCY_C'), tx(IN, agency='AGENCY_B')]
    paired = pair_custody_transfers(rows)
    assert [r.pair_id for r in paired] == [1, 2, 2, 1]
    assert pair_custody_transfers(paired) == paired


def test_two_by_two_pairing_matches_best_of_both_permutations():
    # Exhaust only 3^4 same-day agency assignments. Either permutation may omit invalid edges.
    for agencies in product(('AGENCY_A', 'AGENCY_B', 'AGENCY_C'), repeat=4):
        rows = [tx(kind, agency=agency) for kind, agency in zip((OUT, OUT, IN, IN), agencies)]
        paired = pair_custody_transfers(rows)
        expected = max(sum(agencies[i] != agencies[j] for i, j in enumerate(order))
                       for order in ((2, 3), (3, 2)))
        assert sum(row.pairing_status == 'PAIRED' for row in paired) == 2 * expected, agencies
        for i, row in enumerate(paired):
            if row.pair_id is None:
                assert row.pairing_status == 'PENDING_PAIRING'
                continue
            assert row.pairing_status == 'PAIRED'
            if i < 2:
                assert row.pair_id == i + 1
                assert sum(r.pair_id == i + 1 for r in paired[2:]) == 1
            else:
                assert row.pair_id in (1, 2)
                assert paired[row.pair_id - 1].pair_id == row.pair_id
                assert agencies[row.pair_id - 1] != agencies[i]


def test_pairing_prefers_free_leg_over_reassignment_and_preserves_source_ids():
    rows = [tx(IN, agency='AGENCY_B', day='2026-11-12'), tx(OUT, day='2026-11-11'),
            tx(IN, agency='AGENCY_C', day='2026-11-11'), tx(OUT)]
    assert [r.pair_id for r in pair_custody_transfers(rows)] == [2, 2, 4, 4]
    assert all(r.pair_id is None and r.pairing_status is None for r in rows)


@pytest.mark.parametrize(('shares', 'status'), [('0', 'CONFIRMED'), ('5', 'FAILED'), ('5', 'UNKNOWN')])
def test_pairing_requires_two_positive_confirmed_legs(shares, status):
    rows = [tx(OUT, shares, confirm_status=status), tx(IN, shares, 'AGENCY_B')]
    assert all(r.pairing_status == 'PENDING_PAIRING' and r.pair_id is None
               for r in pair_custody_transfers(rows))


CSV_HEADER = ('record_type,fund_code,fund_name,sales_agency,confirm_date,tx_type,confirm_status,'
              'amount,fee,shares,unit_nav,market_value\n')
CSV_ROW = 'transaction,000001,测试基金,AGENCY_A,2026-01-02,PURCHASE,CONFIRMED,10.00,0,10,1,\n'


def test_csv_detection_metadata_and_classification():
    from pam.accounts.statements.extract import extract_statement
    from pam.accounts.statements.registry import DEFAULT_REGISTRY

    rows = (CSV_ROW.replace('PURCHASE', 'DIVIDEND_REINVEST') +
            CSV_ROW.replace('transaction', 'dividend').replace('PURCHASE', 'REINVEST') +
            CSV_ROW.replace('PURCHASE', 'CUSTODY_TRANSFER_OUT').replace('10.00', '0') +
            CSV_ROW.replace('PURCHASE', 'CUSTODY_TRANSFER_IN').replace('10.00', '0').replace('AGENCY_A', 'AGENCY_B'))
    raw = ('# account_alias: ACCT_TEST\n# period: 2026-01-01..2026-01-31\n' + CSV_HEADER + rows).encode('utf-8-sig')
    doc = extract_statement(raw, channel='WECHAT_DOWNLOAD')
    parser = DEFAULT_REGISTRY.select(doc)
    assert parser.parser_id == 'generic_csv_v1'
    assert not DEFAULT_REGISTRY.detect(doc)['efund_pdf_v1'].matched
    assert not parser.detect(RawStatementDocument(channel=doc.channel, source_digest=doc.source_digest,
        positioned_pages=[[(0, 0, 'PDF')]], text_pages=doc.text_pages)).matched
    assert not parser.detect(extract_statement(b'other,header')).matched
    draft = parser.parse(doc).draft
    assert draft.source_digest == sha256(raw).hexdigest() and draft.account_alias == 'ACCT_TEST'
    assert draft.period_end == '2026-01-31' and draft.channel == 'WECHAT_DOWNLOAD'
    assert not draft.dividends and len(draft.transactions) == 3
    assert all(t.pairing_status == 'PAIRED' for t in draft.transactions[1:])


@pytest.mark.parametrize('raw', [b'', b'a\x00b', b'\xff', b'a\x01', b'x\n' * 5001, b'x' * 257, b'"unterminated'])
def test_invalid_csv_transport(raw):
    from pam.accounts.statements.extract import ExtractionError, extract_statement

    with pytest.raises(ExtractionError, match='INVALID_STATEMENT'):
        extract_statement(raw)


@pytest.mark.parametrize('field,bad', [('测试基金', '姓名张三'), ('测试基金', '=SUM(A1)'), ('AGENCY_A', '电话123'),
                                       ('10.00', '1e2'), ('10.00', '-1'), ('10.00', 'NaN'), ('10.00', '01')])
def test_csv_fails_closed(field, bad):
    from pam.accounts.statements.extract import extract_statement
    from pam.accounts.statements.registry import DEFAULT_REGISTRY

    doc = extract_statement((CSV_HEADER + CSV_ROW.replace(field, bad)).encode())
    with pytest.raises(ValueError) as exc:
        DEFAULT_REGISTRY.select(doc).parse(doc)
    assert bad not in str(exc.value)


def test_csv_limits_and_period_scope():
    from pam.accounts.statements.extract import ExtractionError, MAX_BYTES, extract_statement
    from pam.accounts.statements.registry import DEFAULT_REGISTRY

    with pytest.raises(ExtractionError, match='STATEMENT_TOO_LARGE'):
        extract_statement(b'x' * (MAX_BYTES + 1))
    assert extract_statement(b'x' * 256 + b'\r\n' * 5000).text_pages
    with pytest.raises(ExtractionError, match='INVALID_STATEMENT'):
        extract_statement(b',' * 100000)
    for prefix in ('# period: 2026-01-03/2026-01-04\n', '# account_alias: ACCT_PHONE\n'):
        doc = extract_statement((prefix + CSV_HEADER + CSV_ROW).encode())
        with pytest.raises(ValueError):
            DEFAULT_REGISTRY.select(doc).parse(doc)
