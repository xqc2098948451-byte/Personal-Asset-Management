from pathlib import Path

import pytest

from pam.market.fund_announcements import extract_pdf
from pam.market.purchase_monitor_parser import NOTICE_V6, NOTICE_V7, parse_notice


SHARES = {'019524': 'A', '019525': 'C', '022664': 'I'}
TITLE = ('华泰柏瑞纳斯达克100交易型开放式指数证券投资基金发起式联接基金（QDII）'
         '调整大额申购（含定期定额投资）业务的公告')
ARCHIVE = (Path(__file__).resolve().parents[3] / 'docs/work-units/evidence'
           / 'FUND-HUATAI-PB-FINAL3-CLOSURE-20261018/HT-current-limit-20260922.pdf')


@pytest.fixture(scope='module')
def notice_text():
    return extract_pdf(ARCHIVE.read_bytes())


def read_notice(text, **changes):
    return parse_notice(text, **(dict(title=TITLE, parent='019524', shares=SHARES,
                                   published_on='2026-09-22', parser_version=NOTICE_V7) | changes))


def test_reads_archived_huatai_joint_daily_cap_without_changing_v6_replay(notice_text):
    assert read_notice(notice_text, parser_version=NOTICE_V6) == dict(
        disposition='PENDING', reason='UNSUPPORTED_OR_AMBIGUOUS_NOTICE', events=[])
    result = read_notice(notice_text)
    assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'
    assert result['disposition'] == 'PARSED'
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in SHARES for operation in ('PURCHASE', 'DCA')}
    for event in result['events']:
        assert event['aggregation_codes'] == sorted(SHARES)
        assert (event['effect'], event['limit'], event['inclusive'], event['effective_date']) == (
            'LIMITED', '5', True, '2026-09-22')
        assert (event['customer'], event['channel'], event['aggregation']) == ('ALL', 'ALL', 'DAILY_ACCOUNT_COMBINED')


@pytest.mark.parametrize(('old', 'new'), [
    ('A、C、I   份额合并计算', 'A、C   份额合并计算'),
    ('A、C、I   份额合并计算', 'A、C、C   份额合并计算'),
    ('A、C、I   份额合并计算', 'A、C、I   份额分别计算'),
    ('A、C、I   份额合并计算', 'A、C、I美元份额合并计算'),
    ('019524      019525      022664', '019525      019524      022664'),
    ('即自 2026年9月 22日起', '即自 2026年9月 23日起'),
    ('超过5        元(不含 5元)', '超过5        元(不含 6元)'),
    ('超过5        元(不含 5元)', '超过5        元(含 5元)'),
    ('5.00               5.00        5.00', '5.00               5.00        5.01'),
    ('保护基金份额持有人利益', '仅适用于直销客户'),
    ('风险提示：', 'A类份额随后恢复申购。风险提示：'),
])
def test_joint_daily_cap_requires_agreement_in_scope_date_and_amount(notice_text, old, new):
    assert old in notice_text
    assert read_notice(notice_text.replace(old, new, 1))['disposition'] == 'PENDING'


def test_joint_daily_cap_requires_matching_reviewed_share_identity(notice_text):
    assert read_notice(notice_text, shares={**SHARES, '019525': 'I', '022664': 'C'})['disposition'] == 'PENDING'
    assert read_notice(notice_text, parent='019525')['disposition'] == 'PENDING'
    assert read_notice(notice_text, published_on='2026-09-23')['disposition'] == 'PENDING'


def test_joint_daily_cap_covers_only_named_members_despite_later_catalogue_growth(notice_text):
    same_members = notice_text.replace('A、C、I   份额合并计算', 'I、A、C   份额合并计算')
    assert read_notice(same_members, shares={**SHARES, '019530': 'Z'}) == read_notice(notice_text)
