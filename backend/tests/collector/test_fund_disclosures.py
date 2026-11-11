from datetime import date
import importlib

import pytest


def test_metadata_collects_named_manager_but_not_direct_sales_qualification():
    body=detail().replace(b'</span>', b'</span>', 1)+(
        '<table><tr><td>基金管理人</td><td>示例基金管理有限公司</td></tr></table>'
        '<span id="sp_directSalesEligibility">个人直销资格已确认</span>').encode()
    parsed=api().parse_metadata('000834',body)
    assert parsed.get('manager_name')=='示例基金管理有限公司'
    assert 'sp_directSalesEligibility' not in parsed['explicit_source_fields']


def test_ambiguous_manager_is_unknown_instead_of_inferred_from_fund_name():
    body=detail()+('<table><tr><td>基金管理人</td><td>管理人甲</td></tr>'
        '<tr><td>基金管理人</td><td>管理人乙</td></tr></table>').encode()
    assert api().parse_metadata('000834',body).get('manager_name') is None


def test_eid_paired_detail_fields_extract_manager_without_using_custodian():
    body = detail() + ('<table><tr><td>基金托管人</td><td>示例银行</td>'
        '<td>基金管理人</td><td>示例基金管理有限公司</td></tr></table>').encode()
    assert api().parse_metadata('000834', body)['manager_name'] == '示例基金管理有限公司'
    conflicting = body + ('<table><tr><td>基金管理人名称</td><td>另一家公司</td></tr></table>').encode()
    assert api().parse_metadata('000834', conflicting)['manager_name'] is None


def api():
    return importlib.import_module('pam.market.fund_disclosures')


def detail(*, name='大成纳斯达克100ETF联接(QDII)', document=123):
    return (f"<td id='sp_fundCode'>000834</td><td id='sp_fundName'>{name}</td>"
        f"<a href='../disclose/instance_show_pdf_id.do?instanceid={document}'>新的法律文件</a>"
        "<div id='isShowClassification1'><h3>净值日报大成纳斯达克100ETF联接(QDII)A(000834) "
        "<a href='../disclose/list_net_classification.do?fundCode=000834&amp;classification=2030-1010'>更多</a>"
        "</h3></div>").encode()


def test_new_document_list_is_published_metadata_not_whole_pool_failure():
    mod = api(); before = mod.parse_metadata('000834', detail())
    after = mod.parse_metadata('000834', detail(document=456))
    assert before['parent_code'] == after['parent_code'] == '000834'
    assert before['documents'] != after['documents']
    assert after['documents'][0]['instance_id'] == '456'
    assert after['documents'][0]['publication_date'] is None
    assert after.get('direct_sales_eligibility') is None


def test_real_fund_name_change_is_data_not_a_literal_snapshot_hash_error():
    result = api().parse_metadata('000834', detail(name='大成纳斯达克100指数联接基金新简称'))
    assert result['fund_name'] == '大成纳斯达克100指数联接基金新简称'
    assert result['shares']['000834']['share_name'].endswith('A')
    assert result['shares']['008971']['share_name'] is None


@pytest.mark.parametrize('bad', ['parent', 'duplicate_parent', 'foreign_document', 'ambiguous_document'])
def test_current_metadata_rejects_ambiguous_or_cross_fund_sources(bad):
    raw = detail()
    if bad == 'parent': raw = raw.replace(b'>000834<', b'>000835<')
    if bad == 'duplicate_parent': raw += b"<td id='sp_fundCode'>000834</td>"
    if bad == 'foreign_document': raw = raw.replace(b'../disclose/instance_show_pdf_id.do', b'https://example.com/instance_show_pdf_id.do')
    if bad == 'ambiguous_document': raw += "<a href='../disclose/instance_show_pdf_id.do?instanceid=123'>不同标题</a>".encode()
    with pytest.raises(ValueError): api().parse_metadata('000834', raw)


def event(revision, effective, status, *, source_date='2026-10-19', end=None, supersedes=(), channel='ALL_CHANNELS'):
    return dict(revision=revision, share_code='000834', currency='CNY', channel=channel,
        status=status, effective_date=effective, source_date=source_date, end_date=end,
        supersedes=list(supersedes), limit='100' if status == 'LIMITED' else None)


def test_future_announcement_is_stored_without_preempting_current_restriction():
    selected = api().select_constraint_events([event('old', '2026-10-18', 'SUSPENDED'),
        event('future', '2026-11-10', 'OPEN', source_date='2026-11-01')],
        code='000834', currency='CNY', on_date=date(2026, 11, 2))
    assert selected['revision'] == 'old'


def test_temporary_event_expiry_restores_previous_known_fact_without_invented_open():
    selected = api().select_constraint_events([event('base', '2026-10-18', 'LIMITED'),
        event('temporary', '2026-10-20', 'SUSPENDED', end='2026-10-22')],
        code='000834', currency='CNY', on_date=date(2026, 10, 23))
    assert selected['revision'] == 'base' and selected['status'] == 'LIMITED'


def test_distributor_resumption_does_not_override_manager_direct_suspension():
    selected = api().select_constraint_events([event('old', '2026-10-18', 'SUSPENDED'),
        event('other_channel', '2026-10-20', 'OPEN', channel='DISTRIBUTOR_ONLY')],
        code='000834', currency='CNY', on_date=date(2026, 10, 21))
    assert selected['revision'] == 'old'


def test_same_effective_date_conflict_is_unknown_until_explicit_correction():
    a = event('a', '2026-10-20', 'LIMITED'); b = event('b', '2026-10-20', 'SUSPENDED')
    mod = api(); kwargs = dict(code='000834', currency='CNY', on_date=date(2026, 10, 21))
    assert mod.select_constraint_events([a, b], **kwargs)['status'] == 'UNKNOWN'
    correction = event('c', '2026-10-20', 'OPEN', supersedes=('a', 'b'))
    assert mod.select_constraint_events([a, b, correction], **kwargs)['revision'] == 'c'


def test_newer_unparsed_notice_does_not_disappear_when_an_older_announced_future_rule_arrives():
    future=event('old-future','2026-11-10','OPEN',source_date='2026-10-20')
    unknown=event('new-unknown','2026-11-01','UNKNOWN',source_date='2026-11-01')
    result=api().select_constraint_events([future,unknown],code='000834',currency='CNY',on_date=date(2026,11,11))
    assert result['status']=='UNKNOWN'


def test_legacy_confirmed_qualification_check_is_disabled_before_claim_or_network():
    from types import SimpleNamespace
    from pam.market.confirmed_funds import ConfirmedFundCollectors
    collector = ConfirmedFundCollectors.__new__(ConfirmedFundCollectors)
    collector.scope_checker = lambda context, operation: None
    collector.reporter = None
    def forbidden(*args, **kwargs):
        raise AssertionError('Qualification refresh must not claim a collection batch')
    collector._begin = forbidden
    assert collector.universe(SimpleNamespace()).complete
