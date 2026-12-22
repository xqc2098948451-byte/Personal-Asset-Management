"""Domestic benchmarks reject price substitutes and preserve exact period endpoints.

Saved official JSON fixtures were captured without credentials on 2026-11-07:
https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=H00922&startDate=20251231&endDate=20260930
SHA256 f49cc7f14bd972bc99a296174c9c5d5e38101e2a3d8947fc8388c05f5b7608a5
https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=H00922&startDate=20241231&endDate=20251231
SHA256 9805f21561d9be8ddae27a126d5d34595a84d695a6cb9e1bbb5645ff27a47b5c
"""
from datetime import date
import json
from pathlib import Path

import pytest


FIXTURE = Path(__file__).parents[1] / 'fixtures' / 'dividend-h00922-official-2026.json'


def official_quarter_body():
    """Project the saved official rows onto the production quarter request window."""
    value = json.loads(FIXTURE.read_bytes())
    value['data'] = [r for r in value['data'] if '20260616' <= r['tradeDate'] <= '20260930']
    return json.dumps(value, ensure_ascii=False).encode()


def test_real_official_h00922_quarter_uses_previous_period_close():
    from pam.market.dividend_benchmarks import parse_history

    result = parse_history(official_quarter_body(), code='H00922', period='2026Q3',
                           observed_on=date(2026, 11, 7))
    assert result == dict(code='H00922', name='中证红利全收益指数', currency='CNY',
        return_type='GROSS_TOTAL_RETURN', period='2026Q3', base_date='2026-06-30',
        end_date='2026-09-30', base_value='10737.09', end_value='11935.19',
        return_pct='11.1585168793406779676802560097754605764')


def test_real_official_h00922_year_includes_both_calendar_boundaries():
    from pam.market.dividend_benchmarks import parse_history

    fixture = FIXTURE.with_name('dividend-h00922-official-2025.json')
    result = parse_history(fixture.read_bytes(), code='H00922', period='2025Y',
                           observed_on=date(2026, 11, 7))
    assert (result['base_date'], result['end_date']) == ('2024-12-31', '2025-12-31')
    assert result['return_pct'] == '3.7625887878744218882821617416110766926'


def history(rows):
    return json.dumps(dict(code='200', success=True, data=rows)).encode()


def row(day, value, code='H00922', name='CSI Dividend Total Return Index'):
    return dict(tradeDate=day, close=value, indexCode=code, indexNameEnAll=name)


def test_official_nontrading_day_boundaries_never_look_ahead():
    from pam.market.dividend_benchmarks import parse_history

    body = history([row('20221230', '100.25'), row('20230331', '100.35')])
    value = parse_history(body, code='H00922', period='2023Q1', observed_on=date(2023, 4, 1))
    assert (value['base_date'], value['end_date'], value['return_pct']) == (
        '2022-12-30', '2023-03-31', '0.0997506234413965087281795511221945137')


@pytest.mark.parametrize('rows', [
    [row('20260630', '100'), row('20260930', '110', code='000922')],
    [row('20260630', '100'), row('20260930', '110', name='CSI Dividend Index')],
    [row('20260630', '100'), row('20260930', '110', name='CSI Dividend Net Total Return Index')],
    [row('20260630', '100'), row('20260930', '110'), row('20260930', '111')],
    [row('20260630', '100'), row('20261001', '110')],
    [row('20260615', '100'), row('20260930', '110')],
    [row('20260630', '100'), row('20260915', '110')],
    [row('20260629', '100'), row('20260930', '110')],
    [row('20260630', '100'), row('20260929', '110')],
    [row('20260630', 0), row('20260930', '110')],
    [row('20260630', '-100'), row('20260930', '110')],
    [row('20260630', 'NaN'), row('20260930', '110')],
    [row('20260630', True), row('20260930', '110')],
])
def test_bad_identity_values_or_boundaries_are_not_publishable(rows):
    from pam.market.dividend_benchmarks import parse_history

    with pytest.raises(ValueError):
        parse_history(history(rows), code='H00922', period='2026Q3',
                      observed_on=date(2026, 11, 7))


@pytest.mark.parametrize('body', [
    b'<html>enable JavaScript</html>', b'{"code":"200","success":true,"data":[]}',
    b'{"code":"200","success":false,"data":[]}',
    b'{"code":"403","success":true,"data":[]}',
    b'{"code":"200","success":true,"data":{},"data":[]}',
])
def test_invalid_envelope_or_duplicate_json_keys_are_rejected(body):
    from pam.market.dividend_benchmarks import parse_history

    with pytest.raises(ValueError):
        parse_history(body, code='H00922', period='2026Q3', observed_on=date(2026, 11, 7))


def test_current_period_cannot_be_published_as_complete():
    from pam.market.dividend_benchmarks import parse_history

    with pytest.raises(ValueError):
        parse_history(FIXTURE.read_bytes(), code='H00922', period='2026Q3',
                      observed_on=date(2026, 9, 30))


def test_wider_response_than_fixed_request_is_rejected():
    from pam.market.dividend_benchmarks import parse_history

    with pytest.raises(ValueError):
        parse_history(FIXTURE.read_bytes(), code='H00922', period='2026Q3',
                      observed_on=date(2026, 11, 7))


@pytest.mark.parametrize(('file', 'period', 'start', 'end', 'base'), [
    (FIXTURE, '2026Q3', '20251231', '20260930', '2026-06-30'),
    (FIXTURE.with_name('dividend-h00922-official-2025.json'), '2025Y', '20241231', '20251231', '2024-12-31'),
])
def test_keeps_actual_archive_request_and_replays_the_exact_period(file, period, start, end, base):
    from pam.market.dividend_benchmarks import ENDPOINT, parse_history, reparse

    url = f'{ENDPOINT}?indexCode=H00922&startDate={start}&endDate={end}'
    captured_on = date(2026, 11, 7)
    payload = parse_history(file.read_bytes(), code='H00922', period=period,
                            observed_on=captured_on, request_url=url)
    assert payload['base_date'] == base
    assert payload['end_date'] == date.fromisoformat(end).isoformat()
    assert reparse(payload, file.read_bytes(), captured_on, request_url=url) == payload


@pytest.mark.parametrize(('code', 'start', 'end'), [
    ('000922', '20251231', '20260930'),
    ('H00922', '20260701', '20260930'),
    ('H00922', '20251231', '20261001'),
    ('H00922', '20260102', '20260930'),  # The saved response starts before this request.
])
def test_archive_replay_rejects_wrong_source_identity_or_response_bounds(code, start, end):
    from pam.market.dividend_benchmarks import ENDPOINT, parse_history

    url = f'{ENDPOINT}?indexCode={code}&startDate={start}&endDate={end}'
    with pytest.raises(ValueError):
        parse_history(FIXTURE.read_bytes(), code='H00922', period='2026Q3',
                      observed_on=date(2026, 11, 7), request_url=url)


def test_decimal_json_levels_and_identical_duplicates_are_exact():
    from pam.market.dividend_benchmarks import parse_history, reparse

    body = b'''{"code":"200","success":true,"data":[
      {"tradeDate":"20260630","indexCode":"H00922","indexNameEnAll":"CSI Dividend Total Return Index","close":0.1},
      {"tradeDate":"20260930","indexCode":"H00922","indexNameEnAll":"CSI Dividend Total Return Index","close":0.3},
      {"tradeDate":"20260930","indexCode":"H00922","indexNameEnAll":"CSI Dividend Total Return Index","close":0.3}]}'''
    result = parse_history(body, code='H00922', period='2026Q3', observed_on=date(2026, 11, 7))
    assert result['return_pct'] == '200'
    assert reparse(result, body, date(2026, 11, 7)) == result
    with pytest.raises(ValueError):
        reparse({**result, 'return_pct': '201'}, body, date(2026, 11, 7))


def test_mapping_keeps_unknown_identity_currency_and_history_pending():
    from pam.market.dividend_benchmarks import benchmark_for, mappings, history_url

    assert len(mappings()) == 24
    assert benchmark_for('931231', 'TRACKED_TOTAL_RETURN')['code'] == '931231CNY01'
    assert benchmark_for('SP100', 'COMMON_TOTAL_RETURN')['code'] == 'H00922'
    for index in ('SP100', 'SPOP', 'SPLV50', 'CCX'):
        value = benchmark_for(index, 'TRACKED_TOTAL_RETURN')
        assert value['status'] == 'PENDING' and value['reason']
        assert not value['collector_ready']
        if value['code']:
            with pytest.raises(ValueError):
                history_url(value['code'], '2026Q3')
    assert benchmark_for('unconfigured', 'COMMON_TOTAL_RETURN') is None
    with pytest.raises(ValueError):
        benchmark_for('000922', 'PRICE_RETURN')


def test_admitted_two_official_tracking_series():
    from pam.market.dividend_benchmarks import benchmark_for, history_url

    for index, code in [('000015', 'H00015'), ('HUAZHENG', 'T95082')]:
        item = benchmark_for(index, 'TRACKED_TOTAL_RETURN')
        assert (item['code'], item['currency'], item['collector_ready']) == (code, 'CNY', True)
    assert 'indexCode=H00015' in history_url('H00015', '2026Q3')
    assert history_url('T95082', '2025Y') == (
        'https://idmt.chindices.com/idmt-backend/api/index/detail/indexMovement'
        '?indexCode=995082&startTime=20101231&endTime=20251231&displayReturnIndex=true')


def huazheng_history(labels=None, points=None, *, anchored=True):
    prior = ['20101231'] if anchored else []
    initial = [None] if anchored else []
    return json.dumps({'code': 200, 'msg': 'SUCCESS', 'data': {
        'legend': labels or ['995082 龙头红利50', '999006 华证全指', 'T95082 龙头红利50全收益'],
        'xaxis': prior + ['20260630', '20260930'],
        'seriesLine': [initial + [500, 999], initial + [89, 90], initial + (points or [7139.41, 7595.05])],
        'hasReturnIndex': True,
    }}, ensure_ascii=False).encode()


def test_huazheng_uses_exact_chart_series_for_roundtrip_and_archived_full_range():
    from pam.market.dividend_benchmarks import HUAZHENG_ENDPOINT, history_url, parse_history, reparse

    body = huazheng_history()
    for url in (history_url('T95082', '2026Q3'),
                HUAZHENG_ENDPOINT+'?indexCode=995082&startTime=&endTime=&displayReturnIndex=true'):
        payload = parse_history(body, code='T95082', period='2026Q3',
                                observed_on=date(2026, 11, 22), request_url=url)
        assert (payload['base_value'], payload['end_value']) == ('7139.41', '7595.05')
        assert reparse(payload, body, date(2026, 11, 22), request_url=url) == payload


@pytest.mark.parametrize('labels, points', [
    (['995082 龙头红利50', '999006 华证全指', 'T95082 龙头红利50'], None),
    (['995082 龙头红利50', 'T95082 龙头红利50全收益', 'T95082 龙头红利50全收益'], None),
    (['995082 龙头红利50', '999006 华证全指', 'T95082 龙头红利50全收益'], [7139.41]),
    (['995082 龙头红利50', '999006 华证全指', 'T95082 龙头红利50全收益'], [7139.41, None]),
])
def test_huazheng_rejects_wrong_or_incomplete_series(labels, points):
    from pam.market.dividend_benchmarks import history_url, parse_history

    with pytest.raises(ValueError):
        parse_history(huazheng_history(labels, points), code='T95082', period='2026Q3',
                      observed_on=date(2026, 11, 22), request_url=history_url('T95082', '2026Q3'))


def test_huazheng_rejects_a_truncated_chart_in_an_original_base_request():
    from pam.market.dividend_benchmarks import history_url, parse_history

    with pytest.raises(ValueError, match='DIVIDEND_BENCHMARK_ORIGINAL_BASE'):
        parse_history(huazheng_history(anchored=False), code='T95082', period='2026Q3',
                      observed_on=date(2026, 11, 22), request_url=history_url('T95082', '2026Q3'))


def test_metadata_integrity_survives_checkout_line_endings(monkeypatch):
    from pam.market import dividend_benchmarks as benchmarks

    body = Path(benchmarks.__file__).parent.joinpath('data/dividend-benchmarks-v1.json').read_bytes()
    class Resource:
        def joinpath(self, name):
            return self
        def read_bytes(self):
            return body.replace(b'\r\n', b'\n')
    monkeypatch.setattr(benchmarks, 'files', lambda package: Resource())
    assert benchmarks.benchmark_for('000922', 'COMMON_TOTAL_RETURN')['code'] == 'H00922'


def test_fixed_url_uses_exact_identifier_and_fourteen_day_base_lookback():
    from pam.market.dividend_benchmarks import history_url

    assert history_url('H00922', '2026Q3') == (
        'https://www.csindex.com.cn/csindex-home/perf/index-perf'
        '?indexCode=H00922&startDate=20260616&endDate=20260930')
    assert history_url('931231CNY01', '2025Y').endswith(
        'indexCode=931231CNY01&startDate=20241217&endDate=20251231')
    for code in ('000922', 'VOO', 'H00922&x=1'):
        with pytest.raises(ValueError):
            history_url(code, '2026Q3')
