"""Fixed JSON/JSONP decoders; never evaluate source script or select a live bar."""
from datetime import date, time
from decimal import Decimal, localcontext
import json
from zoneinfo import ZoneInfo
from pam.core.values import require_utc
from .daily_reference_contracts import MAX_BYTES, VERSION, feed, source_spec
from .daily_reference_legacy_parsers import _number


def _pairs(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError('REFERENCE_DUPLICATE_JSON_KEY')
        result[key]=value
    return result


def _json(value):
    try:
        return json.loads(value,object_pairs_hook=_pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('REFERENCE_NONFINITE')))
    except (UnicodeError,TypeError,RecursionError) as exc: raise ValueError('REFERENCE_JSON_INVALID') from exc


def parse_close(feed_key,body,*,captured_at,requested_date=None):
    require_utc(captured_at); source_spec(feed_key)
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES: raise ValueError('REFERENCE_BODY_BOUND')
    if feed_key=='SGE_AU9999':
        from .daily_reference_legacy_parsers import parse_close as legacy
        return dict(legacy(feed_key,body,captured_at=captured_at,requested_date=requested_date),version=VERSION)
    local=captured_at.astimezone(ZoneInfo('America/New_York'))
    text=body.decode('utf-8')
    cfd=feed_key=='XAU_CFD'
    if cfd:
        prefix="/*<script>location.href='//sina.com';</script>*/\nvar _pam_xau=("
        text=text.strip()
        if not text.startswith(prefix) or not text.endswith(');'): raise ValueError('REFERENCE_JSONP_WRAPPER')
        rows=_json(text[len(prefix):-2])
        if type(rows) is not list or not 2 <= len(rows) <= 20000: raise ValueError('REFERENCE_BARS_MISSING')
        # The endpoint also returns decades of history. This capability admits
        # only the recent eight session labels for a daily reference, not that
        # historical series; old malformed bars cannot become an implicit feed.
        if any(type(r) is not dict for r in rows[-8:]): raise ValueError('REFERENCE_BAR_SHAPE')
        raw=[(r['date'],r['open'],r['close'],r['high'],r['low']) for r in rows[-8:]]
    else:
        value=_json(text)
        if type(value) is not dict: raise ValueError('REFERENCE_JSON_SHAPE')
        data=value.get('data')
        code,name=('SPX','标普500') if feed_key=='SP500' else ('NDX100','纳斯达克100')
        if value.get('rc') != 0 or type(data) is not dict or (data.get('code'),data.get('market'),data.get('name')) != (code,100,name):
            raise ValueError('REFERENCE_INDEX_IDENTITY')
        bars=data.get('klines')
        if type(bars) is not list or not 2 <= len(bars) <= 5 or any(type(r) is not str or len(r.split(','))!=11 for r in bars):
            raise ValueError('REFERENCE_BARS_MISSING')
        raw=[tuple(r.split(',')[:5]) for r in bars]
    # Sina can already label its live bar with today's Beijing date while
    # New York is still on yesterday. Validate that source label, then exclude
    # it from completed closes using the existing New York session cutoff.
    maximum_label=captured_at.astimezone(ZoneInfo('Asia/Shanghai')).date() if cfd else local.date()
    values=[]; seen=set(); previous_day=None
    for day_text,op,cl,hi,lo in raw:
        day=date.fromisoformat(day_text)
        if day_text!=day.isoformat() or day in seen or previous_day is not None and day<=previous_day or day>maximum_label:
            raise ValueError('REFERENCE_BAR_DATE')
        seen.add(day);previous_day=day
        opening,close,high,low=(_number(n,positive=True) for n in (op,cl,hi,lo))
        if not low<=min(opening,close)<=max(opening,close)<=high: raise ValueError('REFERENCE_OHLC_RANGE')
        if cfd and day>local.date(): continue
        if day==local.date() and local.time()<time(18 if cfd else 16): continue
        if requested_date is not None and day>requested_date: continue
        values.append((day,close))
    if len(values)<2: raise ValueError('REFERENCE_PREVIOUS_CLOSE_MISSING')
    (previous_day,previous),(day,close)=values[-2:]
    with localcontext() as ctx:
        ctx.prec=40;change=close-previous;percent=(change/previous*100).quantize(Decimal('.000000000001'))
    item=feed(feed_key)
    return dict(version=VERSION,feed_key=feed_key,business_date=day.isoformat(),close=str(close),previous_date=previous_day.isoformat(),
        previous_close=str(previous),change=str(change),change_percent=str(percent),change_basis='PREVIOUS_PUBLISHED_CLOSE',
        currency=item['currency'],unit=item['unit'],variant='CFD_REFERENCE_CLOSE' if cfd else 'PRICE')
