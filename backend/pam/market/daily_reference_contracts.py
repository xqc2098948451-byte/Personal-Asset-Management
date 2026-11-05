"""Owner-approved display-only closes; no fund valuation or LBMA wire admission."""
from datetime import date, timedelta
from .registry import SourceSpec

VERSION = "DAILY_MARKET_REFERENCE_V1"
MAX_BYTES = 2 * 1024 * 1024
_FEEDS = (
    ("SP500", "标普500", "equity", "POINTS", "USD", "FRED / S&P Dow Jones Indices", "https://fred.stlouisfed.org/series/SP500", "us_nyse"),
    ("NASDAQ100", "纳斯达克100", "equity", "POINTS", "USD", "FRED / Nasdaq", "https://fred.stlouisfed.org/series/NASDAQ100", "us_nasdaq"),
    ("SGE_AU9999", "国内黄金 Au99.99", "gold", "CNY_PER_GRAM", "CNY", "上海黄金交易所", "https://www.sge.com.cn/sjzx/quotation_daily_new", "cn_sge"),
    ("LBMA_GOLD_PM", "国际黄金 LBMA PM", "gold", "USD_PER_TROY_OUNCE", "USD", "LBMA Gold Price PM", "https://www.lbma.org.uk/prices-and-data/lbma-precious-metal-prices", None),
)


def feed_catalog():
    return tuple(dict(zip(("key", "name", "group", "unit", "currency", "source", "source_url", "calendar"), row),
        enabled=row[0] != "LBMA_GOLD_PM") for row in _FEEDS)


def feed(key):
    return next(item for item in feed_catalog() if item["key"] == key)


def sge_path(day):
    return f"/sjzx/quotation_daily_new?start_date={day.isoformat()}&end_date={day.isoformat()}"


def source_spec(feed_key):
    item = feed(feed_key)
    if not item["enabled"]:
        raise ValueError("REFERENCE_AWAITING_ACCESS")
    is_sge = feed_key == "SGE_AU9999"
    paths = tuple(sge_path(date(2026, 10, 20) + timedelta(days=n)) for n in range(41)) if is_sge else (f"/series/{feed_key}",)
    return SourceSpec(identifier=f"DAILY_{feed_key}", version="1",
        host="www.sge.com.cn" if is_sge else "fred.stlouisfed.org", paths=paths,
        mime_types=("text/html", "text/html; charset=utf-8"), max_bytes=MAX_BYTES,
        terms_review="OWNER_DAILY_REFERENCE_20261104_PERSONAL_NONCOMMERCIAL",
        min_interval_seconds=5, calendar_id=item["calendar"],
        timezone="Asia/Shanghai" if is_sge else "America/New_York")
