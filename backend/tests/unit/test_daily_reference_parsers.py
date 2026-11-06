from datetime import date, datetime, timezone
import pytest
from pam.market.daily_reference_legacy_contracts import feed_catalog, source_spec
from pam.market.daily_reference_legacy_parsers import parse_close

AT = datetime(2026, 11, 4, 3, tzinfo=timezone.utc)


def fred(series="SP500", freq="Daily, Close", values=None):
    values = values or [("2026-11-02", "7,541.40"), ("2026-10-30", "7,580.07")]
    rows = "".join(f"<tr><th>{d}:</th><td>{v}</td><td></td></tr>" for d, v in values)
    return (f'<link rel="canonical" href="https://fred.stlouisfed.org/series/{series}">'
            f'<span class="series-meta-value-frequency">{freq}</span>'
            '<span class="series-meta-value-units">Index</span>'
            f'<table id="recent-obs">{rows}</table>').encode()


def sge(symbol="Au99.99", close="840.01", day="2026-11-03"):
    heads = "日期 合约 开盘价 最高价 最低价 收盘价 涨跌（元） 涨跌幅 加权平均价 成交量 成交金额 持仓量 交收方向 交收量".split()
    cells = [day, symbol, "836.00", "849.99", "834.00", close, "3.93", "0.47%", "844.56", "7442.78", "6285880528.2", "-", "", ""]
    row = lambda tag, values: "<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in values) + "</tr>"
    return ("<table>" + row("th", heads) + row("td", cells) + "</table>").encode()


def test_catalog_and_network_scope():
    assert len(feed_catalog()) == 4
    assert source_spec("SP500").paths == ("/series/SP500",)
    with pytest.raises(ValueError, match="AWAITING_ACCESS"):
        source_spec("LBMA_GOLD_PM")


def test_fred_exact_close_and_decimal_change():
    result = parse_close("SP500", fred(), captured_at=AT)
    assert result["business_date"] == "2026-11-02"
    assert result["close"] == "7541.40"
    assert result["previous_close"] == "7580.07"
    assert result["change"] == "-38.67"
    assert result["change_percent"] == "-0.510153600165"
    assert result["unit"] == "POINTS"


def test_responsive_frequency_duplicates_must_agree():
    extra = b'<span class="series-meta-value-frequency">Daily,Close</span>'
    assert parse_close("SP500", fred() + extra, captured_at=AT)["close"] == "7541.40"
    with pytest.raises(ValueError):
        parse_close("SP500", fred() + extra.replace(b"Daily", b"Monthly"), captured_at=AT)


@pytest.mark.parametrize('body', [fred().replace(b'>Index<', b'>Percent Change<'),
    fred().replace(b'<span class="series-meta-value-units">Index</span>', b''),
    fred()+b'<span class="series-meta-value-units">Percent Change</span>'])
def test_fred_units_must_be_present_and_agree(body):
    with pytest.raises(ValueError, match='UNIT'):
        parse_close('SP500', body, captured_at=AT)


def test_broken_cell_order_is_a_safe_parse_error():
    with pytest.raises(ValueError):
        parse_close('SP500', b'<table><tr><td>x</tr></td></table>', captured_at=AT)


def test_sge_exact_symbol_and_reported_change():
    result = parse_close("SGE_AU9999", sge(), captured_at=AT, requested_date=date(2026, 11, 3))
    assert result["close"] == "840.01"
    assert result["change"] == "3.93"
    assert result["change_percent"] == "0.47"
    assert result["previous_date"] is None
    assert result["change_basis"] == "SOURCE_REPORTED"
    assert result["unit"] == "CNY_PER_GRAM"


@pytest.mark.parametrize("body", [fred("NASDAQ100"), fred(freq="Monthly"), b"<html>error</html>",
    fred(values=[("2026-11-05", "10"), ("2026-11-02", "9")]),
    fred(values=[("2026-11-03", "10"), ("2026-11-03", "9")]),
    fred(values=[("2026-11-02", "NaN"), ("2026-10-30", "9")])])
def test_reject_invalid_fred(body):
    with pytest.raises(ValueError):
        parse_close("SP500", body, captured_at=AT)


def test_reject_us_session_not_finished():
    with pytest.raises(ValueError, match="UNFINISHED"):
        parse_close("SP500", fred(values=[("2026-11-03", "10"), ("2026-11-02", "9")]),
                    captured_at=datetime(2026, 11, 3, 19, tzinfo=timezone.utc))


@pytest.mark.parametrize("body, day", [(sge("iAu99.99"), date(2026, 11, 3)),
    (sge("Ag99.99"), date(2026, 11, 3)), (sge(close="-"), date(2026, 11, 3)),
    (sge(), date(2026, 11, 2)), (sge(day="2026-11-04"), date(2026, 11, 4))])
def test_reject_wrong_sge_or_unfinished(body, day):
    with pytest.raises(ValueError):
        parse_close("SGE_AU9999", body, captured_at=AT, requested_date=day)
