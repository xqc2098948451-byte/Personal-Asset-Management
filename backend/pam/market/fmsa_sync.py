"""Read-only FMSA ingestion. Never convert US price or total-return indices to CNY."""
import ipaddress
import json
import math
import os
from datetime import date, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
from django.db import transaction
from django.utils import timezone

from pam.core.email_alerts import notify, record_service
from pam.strategy.models import FmsaSnapshot

CORE_SERIES = ('sp500', 'ndx100', 'csi_div_lowvol', 'sge_au9999_close')
TR_SERIES = ('sp500_tr', 'ndx100_tr', 'csi_div_lowvol_tr')
SERIES = CORE_SERIES + TR_SERIES


def signal_dates(series, day, fetched_at, as_of):
    from .freshness import evaluate
    from .trading_calendars import evaluate_calendar, get_calendar, to_freshness_calendar

    market, close = {
        'sp500': ('us_nyse', time(16)), 'ndx100': ('us_nasdaq', time(16)),
        'nasdaq100': ('us_nasdaq', time(16)), 'csi_div_lowvol': ('cn_sse', time(15)),
        'sge_au9999_close': ('cn_sge', time(15, 30)),
    }[series.removesuffix('_tr')]
    calendar = get_calendar(market, at=as_of)
    zone = ZoneInfo('America/New_York' if market.startswith('us_') else 'Asia/Shanghai')
    local = as_of.astimezone(zone)
    fetched = fetched_at.astimezone(zone)
    if day and day > min(local.date(), fetched.date()):
        raise ValueError('Future FMSA business date')
    closes = dict(calendar.early_closes) if calendar else {}
    window = to_freshness_calendar(calendar, disclosure_time=closes.get(local.date(), close)) if calendar else None
    result = evaluate(day, as_of, window, 0)
    status, reason = result.status, result.reason
    if status == 'FRESH':
        for date_label in (day, local.date()):
            decision = evaluate_calendar(calendar, date_label)
            if decision.status == 'UNKNOWN' or (date_label == day and decision.status != 'OPEN'):
                status, reason = 'STALE', decision.reason
                break
    if day == fetched.date() and fetched.time() < closes.get(day, close):
        status, reason = 'STALE', 'BEFORE_MARKET_CLOSE'
    return dict(data_date=day.isoformat() if day else None, fetched_at=fetched_at.isoformat(),
                freshness=status, reason=reason)


def rolling_signal(points, *, allow_short=False, series='sp500', as_of=None):
    as_of = as_of or timezone.now()
    values = {}
    for row in points:
        day = date.fromisoformat(row['date'])
        price = Decimal(str(row.get('value', row.get('close'))))
        if not price.is_finite() or price <= 0 or day in values:
            raise ValueError('Invalid FMSA point')
        values[day] = price
    dates = signal_dates(series, max(values, default=None), as_of, as_of)
    if len(values) < 252:
        if allow_short:
            ordered = sorted(values)
            return dict(
                date=ordered[-1].isoformat() if ordered else None,
                available=False,
                count=len(values),
                **dict(dates, freshness='MISSING', reason='INCOMPLETE_WINDOW'),
            )
        raise ValueError('Incomplete rolling window')
    window = sorted(values)[-252:]
    high = max(values[day] for day in window)
    last = values[window[-1]]
    return dict(date=window[-1].isoformat(), high=str(high), close=str(last), drawdown=str(last / high - 1), available=True, **dates)


def _allowed_http_host(host: str) -> bool:
    if host in ('localhost', '127.0.0.1', '::1'):
        return True
    try:
        return ipaddress.ip_address(host) in ipaddress.ip_network('100.64.0.0/10')
    except ValueError:
        return False


def sync_fmsa(*, transport=None, threshold=Decimal('0.20')):
    now = timezone.now()
    try:
        url = httpx.URL(os.environ['PAM_FMSA_BASE_URL'])
        token = os.environ['PAM_FMSA_TOKEN'].strip()
        if (not token or url.userinfo or url.query or url.fragment or not url.host or
                url.scheme != 'https' and not (url.scheme == 'http' and _allowed_http_host(url.host))):
            raise ValueError('Invalid FMSA configuration')
        timeout = float(os.getenv('PAM_FMSA_TIMEOUT_SECONDS', '60'))
        if not math.isfinite(timeout) or timeout <= 0 or not 0 < threshold <= 1:
            raise ValueError('Invalid FMSA settings')
        with httpx.Client(base_url=url, timeout=timeout,
                transport=transport, trust_env=False, follow_redirects=False,
                headers={'Authorization': 'Bearer ' + token, 'Accept-Encoding': 'gzip'}) as client:
            signals = {}
            for series in SERIES:
                body = client.get('/api/series/points', params={'series': series}).raise_for_status().json()
                if isinstance(body, dict) and (body.get('series', series) != series or
                        series.startswith(('sp500', 'ndx100')) and body.get('currency', 'USD') != 'USD'):
                    raise ValueError('Unexpected FMSA series or currency')
                rows = body['points'] if isinstance(body, dict) else body
                signals[series] = rolling_signal(rows, series=series, as_of=now, allow_short=(series in TR_SERIES))
            summary = client.get('/api/valuation/summary').raise_for_status().json()
            if not isinstance(summary, dict) or not summary or token in json.dumps(summary, allow_nan=False):
                raise ValueError('Invalid valuation summary')
    except Exception as exc:
        outcome = 'NETWORK' if isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError)) else 'VALIDATION'
        stage = outcome
        if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
            stage = 'TIMEOUT'
        elif isinstance(exc, (ConnectionError, httpx.ConnectError)):
            stage = 'CONNECT'
        elif isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (401, 403):
            stage = 'AUTH'
        record_service('fmsa_sync', outcome, now, failure_stage=stage)
        return None
    with transaction.atomic():
        snapshot = FmsaSnapshot.objects.create(fetched_at=now, signals=signals, valuation=summary)
        record_service('fmsa_sync', 'OK', now)
        for series, signal in signals.items():
            if (signal['freshness'] == 'FRESH' and signal['available']
                    and Decimal(signal['drawdown']) <= -threshold):
                notify('drawdown', series, now=now)
    return snapshot
