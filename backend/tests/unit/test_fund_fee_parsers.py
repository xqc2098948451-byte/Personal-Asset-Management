from datetime import datetime, timezone
import pytest
from pam.market.fund_fee_parsers import parse_fee_schedule
from pam.market.fund_fee_contracts import fee_codes, fee_spec

AT = datetime(2026, 11, 6, 1, tzinfo=timezone.utc)


def page(code='017641', *, subscription='1.20% | 0.12%', annual='0.00%（每年）'):
    from pam.market.fund_fee_contracts import fee_identity
    share=fee_identity(code)['share_class']
    suffix=share if len(share)==1 else ''
    return f'''<title>合成基金人民币{suffix}({code})基金费率 _ 基金档案 _ 天天基金网</title>
    <h4 class="title">合成基金人民币{suffix} ({code})</h4>
    <div class="boxitem"><h4><label>运作费用</label></h4><table><tr>
    <td>管理费率</td><td>0.50%（每年）</td><td>托管费率</td><td>0.15%（每年）</td>
    <td>销售服务费率</td><td>{annual}</td></tr></table></div>
    <div class="boxitem"><h4><label>申购费率</label></h4><table><thead><tr><th>适用金额</th><th>原费率 | 天天基金优惠费率</th></tr></thead>
    <tbody><tr><td>小于50万元</td><td>{subscription}</td></tr><tr><td>大于等于500万元</td><td>每笔1000元</td></tr></tbody></table></div>
    <div class="boxitem"><h4><label>赎回费率</label></h4><table><thead><tr><th>适用期限</th><th>赎回费率</th></tr></thead>
    <tbody><tr><td>小于7天</td><td>1.50%</td></tr><tr><td>大于等于730天</td><td>0.00%</td></tr></tbody></table></div>'''.encode()


def test_fee_scope_only_contains_the_exact_58_cny_codes():
    assert len(fee_codes()) == 58
    assert fee_spec('017641').paths == ('/jjfl_017641.html',)
    assert fee_spec('017641').host == 'fundf10.eastmoney.com'
    with pytest.raises(ValueError):
        fee_spec('000055')


def test_fee_scope_is_pure_before_django_setup_and_matches_live_cny_targets():
    import os,subprocess,sys
    from pathlib import Path
    from pam.market.fund_live_nav import nav_targets
    assert fee_codes()==tuple(c.code for c in nav_targets())
    env=dict(os.environ);env.pop('DJANGO_SETTINGS_MODULE',None)
    backend=Path(__file__).resolve().parents[2]
    script="import sys;sys.path.insert(0,"+repr(str(backend))+ ");from pam.market.fund_fee_scope import expected_manifest;assert len(expected_manifest()['codes'])==58"
    result=subprocess.run([sys.executable,'-B','-c',script],env=env,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_standard_discount_fixed_and_holding_period_rows_are_separate():
    value = parse_fee_schedule('017641', page(), captured_at=AT)
    assert value['code'] == '017641' and value['currency'] == 'CNY'
    assert value['subscription'][0]['standard']['value'] == '0.012'
    assert value['subscription'][0]['platform_discount']['value'] == '0.0012'
    assert value['subscription'][1]['standard']['kind'] == 'FIXED_CNY'
    assert value['subscription'][1]['standard']['value'] == '1000'
    assert value['redemption'][0]['condition'] == '小于7天'
    assert value['redemption'][1]['standard']['value'] == '0'
    assert value['operating']['sales_service']['value'] == '0'
    assert value['source_date'] is None
    assert value['operating_included_in_nav'] is True


def test_c_share_can_have_no_platform_discount_and_positive_service_fee():
    value = parse_fee_schedule('008971', page('008971', subscription='0.00%', annual='0.30%（每年）'), captured_at=AT)
    assert value['subscription'][0]['standard']['value'] == '0'
    assert value['subscription'][0]['platform_discount'] is None
    assert value['operating']['sales_service']['value'] == '0.003'


def test_not_disclosed_is_unknown_rather_than_zero():
    value = parse_fee_schedule('017641', page(subscription='---', annual='--'), captured_at=AT)
    assert value['subscription'][0]['standard'] == dict(kind='UNKNOWN', value=None, text='---')
    assert value['operating']['sales_service']['value'] is None
    assert value['status'] == 'PARTIAL'


@pytest.mark.parametrize('mutate', [
    lambda p:p.replace(b'017641', b'000055'),
    lambda p:p.replace('运作费用'.encode(), '未知表'.encode()),
    lambda p:p.replace('原费率'.encode(), '未知列'.encode()),
    lambda p:p.replace('1.50%'.encode(), '1e3%'.encode()),
    lambda p:p.replace('管理费率'.encode(), '托管费率'.encode()),
    lambda p:p.replace('0.50%（每年）'.encode(), '每笔100元'.encode()),
    lambda p:p.replace('人民币A'.encode(), '美元A'.encode()),
    lambda p:p.replace(b'</tbody>', b'<tr><td>x</td></tr></tbody>', 1),
])
def test_wrong_identity_or_incomplete_table_is_not_published(mutate):
    with pytest.raises(ValueError):
        parse_fee_schedule('017641', mutate(page()), captured_at=AT)


@pytest.mark.parametrize('mutate',[
    lambda p:p.replace('人民币A'.encode(),'人民币C'.encode()),
    lambda p:p.replace('人民币A'.encode(),b'USD A'),
    lambda p:p.replace('<h4 class="title">合成基金人民币A'.encode(),'<h4 class="title">合成基金人民币C'.encode()),
    lambda p:p.replace('原费率 | 天天基金优惠费率'.encode(),'天天基金优惠费率 | 原费率'.encode()).replace(b'1.20% | 0.12%',b'0.12% | 1.20%'),
    lambda p:p.replace(b'1.20% | 0.12%',b'<span style="display:none">0.12%</span> | 1.20%'),
    lambda p:p.replace(b'1.20% | 0.12%',b'0.12% | 1.20%'),
])
def test_review_regression_rejects_conflicting_class_currency_visible_name_and_hidden_discount(mutate):
    with pytest.raises(ValueError):parse_fee_schedule('017641',mutate(page()),captured_at=AT)


@pytest.mark.parametrize('code,name',[
    ('012752','建信纳斯达克100指数(QDII)C人民币'),
    ('016055','博时纳斯达克100ETF发起式联接(QDII)A人民币'),
    ('006479','广发纳斯达克100ETF联接人民币(QDII)C'),
    ('012870','易方达纳斯达克100ETF联接(QDII-LOF)C(人民币)'),
])
def test_public_page_full_anchor_identity_can_prove_a_truncated_visible_name(code,name):
    from pam.market.fund_fee_contracts import fee_identity
    old='合成基金人民币'+fee_identity(code)['share_class']
    body=page(code).decode().replace(old,name)
    body=body.replace(f'<h4 class="title">{name} ({code})</h4>',
        f'<h4 class="title"><a href="http://fund.eastmoney.com/{code}.html" title="{name}">{name[:18]}... ({code})</a></h4>')
    value=parse_fee_schedule(code,body.encode(),captured_at=AT)
    assert value['name']==name and value['code']==code


@pytest.mark.parametrize('mutate',[
    lambda s:s.replace('017641.html','019172.html'),
    lambda s:s.replace('title="合成基金人民币A纳斯达克指数参考A"','title="合成基金人民币A纳斯达克指数参考C"'),
    lambda s:s.replace('合成基金人民币A纳斯达克...','另一只不同的基金名称...'),
    lambda s:s.replace('... (017641)','... (019172)'),
    lambda s:s.replace('<a href=','<a style="display:none" href='),
])
def test_truncated_name_requires_matching_full_title_code_prefix_and_visible_anchor(mutate):
    name='合成基金人民币A纳斯达克指数参考A'
    body=page().decode().replace('合成基金人民币A',name)
    body=body.replace(f'<h4 class="title">{name} (017641)</h4>',
        f'<h4 class="title"><a href="http://fund.eastmoney.com/017641.html" title="{name}">合成基金人民币A纳斯达克... (017641)</a></h4>')
    with pytest.raises(ValueError):parse_fee_schedule('017641',mutate(body).encode(),captured_at=AT)
