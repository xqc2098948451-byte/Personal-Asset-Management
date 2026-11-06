"""Owner-approved display-only closes; no fund valuation or LBMA wire admission."""
from datetime import date, timedelta
from dataclasses import dataclass, asdict
from .registry import SourceSpec

VERSION = "DAILY_MARKET_REFERENCE_V2"
MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class DailyWireSpec(SourceSpec):
    def __post_init__(self):
        # These exact reviewed wire targets contain literal commas or JSONP's
        # encoded space. Do not relax the general business-source registry.
        values=asdict(self);values['paths']=('/reviewed-daily-reference',)
        SourceSpec(**values)
        expected=_wire_target(self.identifier.removeprefix('DAILY_'))
        if (self.host,self.paths)!=(expected[0],(expected[1],)) or self.version!='2':
            raise ValueError('REFERENCE_WIRE_NOT_LITERAL')


def _wire_target(key):
    if key=='XAU_CFD':
        return 'stock2.finance.sina.com.cn','/futures/api/jsonp.php/var%20_pam_xau=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=XAU'
    if key not in ('SP500','NASDAQ100'): raise ValueError('REFERENCE_WIRE_NOT_ADMITTED')
    code='SPX' if key=='SP500' else 'NDX100'
    return 'push2his.eastmoney.com',f'/api/qt/stock/kline/get?secid=100.{code}&klt=101&fqt=0&lmt=5&end=20500101&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'
_FEEDS = (
    ("SP500", "标普500", "equity", "POINTS", "USD", "东方财富 / 标普500", "https://quote.eastmoney.com/gb/zsSPX.html", "us_nyse"),
    ("NASDAQ100", "纳斯达克100", "equity", "POINTS", "USD", "东方财富 / 纳斯达克100", "https://quote.eastmoney.com/gb/zsNDX100.html", "us_nasdaq"),
    ("SGE_AU9999", "国内黄金 Au99.99", "gold", "CNY_PER_GRAM", "CNY", "上海黄金交易所", "https://www.sge.com.cn/sjzx/quotation_daily_new", "cn_sge"),
    ("XAU_CFD", "国际黄金 · 伦敦金CFD参考", "gold", "USD_PER_TROY_OUNCE", "USD", "新浪财经 / 伦敦金CFD参考", "https://finance.sina.com.cn/futures/quotes/XAU.shtml", "CFD_WEEKDAY_REFERENCE"),
)


def feed_catalog():
    return tuple(dict(zip(("key", "name", "group", "unit", "currency", "source", "source_url", "calendar"), row),
        enabled=True) for row in _FEEDS)


def feed(key):
    try: return next(item for item in feed_catalog() if item["key"] == key)
    except StopIteration: raise ValueError('REFERENCE_FEED_NOT_ADMITTED') from None


def sge_path(day):
    return f"/sjzx/quotation_daily_new?start_date={day.isoformat()}&end_date={day.isoformat()}"


def source_spec(feed_key):
    item = feed(feed_key)
    if not item["enabled"]:
        raise ValueError("REFERENCE_AWAITING_ACCESS")
    is_sge = feed_key == "SGE_AU9999"
    if is_sge:
        host='www.sge.com.cn'; paths=tuple(sge_path(date(2026,10,20)+timedelta(days=n)) for n in range(41)); mimes=('text/html',)
    elif feed_key=='XAU_CFD':
        host='stock2.finance.sina.com.cn'; paths=('/futures/api/jsonp.php/var%20_pam_xau=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=XAU',); mimes=('application/javascript','text/javascript')
    else:
        host='push2his.eastmoney.com'; code='SPX' if feed_key=='SP500' else 'NDX100'
        paths=(f'/api/qt/stock/kline/get?secid=100.{code}&klt=101&fqt=0&lmt=5&end=20500101&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61',); mimes=('application/json','text/plain')
    return (SourceSpec if is_sge else DailyWireSpec)(identifier=f"DAILY_{feed_key}", version="2",
        host=host, paths=paths, mime_types=mimes, max_bytes=MAX_BYTES,
        terms_review="OWNER_MAINLAND_REFERENCE_20261105_PERSONAL_NONCOMMERCIAL_CFD_ACCEPTED",
        min_interval_seconds=5, calendar_id=item["calendar"],
        timezone="Asia/Shanghai" if is_sge else "America/New_York")
