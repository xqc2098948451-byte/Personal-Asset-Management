"""Read-only FMSA ingestion. Never convert US price or total-return indices to CNY."""
import ipaddress
import json
import math
import os
from datetime import date
from decimal import Decimal

import httpx
from django.db import transaction
from django.utils import timezone

from pam.core.email_alerts import notify, record_service
from pam.strategy.models import FmsaSnapshot

CORE_SERIES = ('sp500', 'ndx100', 'csi_div_lowvol', 'sge_au9999_close')
TR_SERIES = ('sp500_tr', 'ndx100_tr', 'csi_div_lowvol_tr')
SERIES = CORE_SERIES + TR_SERIES


def rolling_signal(points, *, allow_short=False):
    values = {}
    for row in points:
        day = date.fromisoformat(row['date'])
        price = Decimal(str(row.get('value', row.get('close'))))
        if not price.is_finite() or price <= 0 or day in values:
            raise ValueError('Invalid FMSA point')
        values[day] = price
    if len(values) < 252:
        if allow_short:
            ordered = sorted(values)
            return dict(
                date=ordered[-1].isoformat() if ordered else None,
                available=False,
                count=len(values),
                reason='INCOMPLETE_WINDOW',
            )
        raise ValueError('Incomplete rolling window')
    window = sorted(values)[-252:]
    high = max(values[day] for day in window)
    last = values[window[-1]]
    return dict(date=window[-1].isoformat(), high=str(high), close=str(last), drawdown=str(last / high - 1), available=True)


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
                signals[series] = rolling_signal(rows, allow_short=(series in TR_SERIES))
            summary = client.get('/api/valuation/summary').raise_for_status().json()
            if not isinstance(summary, dict) or not summary or token in json.dumps(summary, allow_nan=False):
                raise ValueError('Invalid valuation summary')
    except Exception as exc:
        record_service('fmsa_sync', 'NETWORK' if isinstance(exc, httpx.HTTPError) else 'VALIDATION', now)
        notify('fmsa', now=now)
        return None
    with transaction.atomic():
        snapshot = FmsaSnapshot.objects.create(fetched_at=now, signals=signals, valuation=summary)
        record_service('fmsa_sync', 'OK', now)
        for series, signal in signals.items():
            if signal.get('available', True) and 'drawdown' in signal and Decimal(signal['drawdown']) <= -threshold:
                notify('drawdown', series, now=now)
    return snapshot
