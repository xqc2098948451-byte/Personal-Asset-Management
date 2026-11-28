"""CFETS USD/CNY central parity, backed by immutable evidence and observations."""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, localcontext
import json
import re
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now

from .contracts import FX, SemanticKey
from .registry import SourceSpec, raw_evidence_json_mime, register_source

PAIR = 'USD/CNY'
HOST = 'www.chinamoney.com.cn'
SOURCE_PATH = '/r/cms/www/chinamoney/data/fx/ccpr.json'
SOURCE_URL = f'https://{HOST}{SOURCE_PATH}'
REFERER = f'https://{HOST}/chinese/bkccpr/'
SHANGHAI = ZoneInfo('Asia/Shanghai')
SOURCE = SourceSpec('cfets-usd-cny-midpoint', '1', HOST, (SOURCE_PATH,),
    ('application/json',), 128 * 1024, 'CFETS_PUBLIC_CENTRAL_PARITY', 5.1, 'cfets-weekdays', 'Asia/Shanghai')
KEY = SemanticKey('fx', ('USD', 'CNY', '1', 'CENTRAL_PARITY')).serialize()


def publication_date(value):
    if not isinstance(value, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2} (?:[0-9]|[01][0-9]|2[0-3]):[0-5][0-9]', value):
        raise ValueError('CFETS_PUBLICATION_DATE')
    return date.fromisoformat(value[:10])


def parse_cfets_midpoint(value):
    if isinstance(value, bytes):
        if not 0 < len(value) <= SOURCE.max_bytes:
            raise ValueError('CFETS_RESPONSE_SIZE')
        value = json.loads(value, parse_float=Decimal)
    try:
        published_at = value['data']['lastDate']
        records = value['records']
        if not isinstance(records, list):
            raise ValueError('CFETS_RECORDS')
        matches = [record for record in records if isinstance(record, dict) and record.get('vrtEName') == PAIR]
        if len(matches) != 1:
            raise ValueError('CFETS_USD_CNY_REQUIRED')
        price = matches[0]['price']
        if not isinstance(price, str) or not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,8})?', price):
            raise ValueError('CFETS_RATE')
        quote = FX('USD', 'CNY', publication_date(published_at), Decimal(price), Decimal(1),
            'CENTRAL_PARITY', published_at, SOURCE_URL)
        quote.validate(quote.as_of_date)
        return quote
    except (KeyError, TypeError):
        raise ValueError('CFETS_RESPONSE_SCHEMA') from None


def convert_minor_to_cny(original_minor, currency, fx_rate_decimal):
    if type(original_minor) is not int or original_minor < 0:
        raise ValueError('Nonnegative original minor units required.')
    if currency == 'CNY':
        return original_minor
    if currency != 'USD' or not isinstance(fx_rate_decimal, (str, Decimal)):
        raise ValueError('USD requires an exact CNY exchange rate.')
    rate = Decimal(fx_rate_decimal)
    if not rate.is_finite() or rate <= 0:
        raise ValueError('Positive exchange rate required.')
    with localcontext() as context:
        context.prec = len(str(original_minor)) + len(rate.as_tuple().digits) + 1
        return int((Decimal(original_minor) * rate).to_integral_value(rounding=ROUND_HALF_UP))


def _observations():
    from .models import Observation

    return Observation.objects.filter(source__identifier=SOURCE.identifier, source__version=SOURCE.version,
        kind='fx', semantic_key=KEY)


def captured_fx_rate(as_of, *, captured_by=None):
    """The recorded publication and its immutable identity at a valuation cutoff."""
    if type(as_of) is not date:
        raise ValueError('Explicit FX business date required.')
    rows = _observations().filter(as_of_date__lte=as_of)
    if captured_by is not None:
        require_utc(captured_by)
        rows = rows.filter(created_at__lte=captured_by, evidence__fetched_at__lte=captured_by)
    row = rows.order_by('-as_of_date', '-created_at', '-pk').first()
    if row is None:
        return None
    return dict(pair=PAIR, rate=row.payload['rate'], as_of_date=row.as_of_date.isoformat(),
        published_at=row.payload['published_at'], stale=row.as_of_date < as_of, observation_id=str(row.pk))


def latest_fx_rate(pair=PAIR, as_of=None):
    if pair != PAIR:
        return None
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    rate = captured_fx_rate(as_of or utc_now().astimezone(SHANGHAI).date())
    if rate is not None:
        del rate['observation_id']
    return rate


def retry_is_due(slot):
    return not _observations().filter(as_of_date=slot.astimezone(SHANGHAI).date()).exists()


def _transport(guard):
    from .daily_reference_runtime import BoundedReferenceTransport
    from types import SimpleNamespace

    spec = SimpleNamespace(host=HOST, paths=(SOURCE_PATH,), max_bytes=SOURCE.max_bytes)
    return BoundedReferenceTransport(guard=guard, spec_for=lambda _: spec, referer_for=lambda _: REFERER)


def collect_fx_rate(store, *, day, guard, write_guard, transport=None, clock=utc_now):
    """Collect one opportunity, reusing earlier immutable observations when needed."""
    from .evidence import archive
    from .observations import accept

    guard()
    wire = transport if transport is not None else _transport(guard)
    response = wire(PAIR, SOURCE_URL)
    if response['status'] != 200 or not raw_evidence_json_mime(response['mime']):
        raise ValueError('CFETS_RESPONSE_REJECTED')
    body = response['body']
    quote = parse_cfets_midpoint(body)
    fetched_at = require_utc(clock())
    published_at = datetime.strptime(quote.published_at, '%Y-%m-%d %H:%M').replace(tzinfo=SHANGHAI)
    if quote.as_of_date > day or published_at > fetched_at:
        raise ValueError('CFETS_FUTURE_PUBLICATION')

    def register():
        write_guard()
        return register_source(SOURCE)

    source = run_short_write(register, idempotent=True, max_attempts=3)
    def publish(save_evidence):
        def save():
            previous = _observations().filter(as_of_date=quote.as_of_date).first()
            if previous is not None:
                if previous.payload != quote.payload():
                    raise ValueError('CFETS_DAY_ALREADY_RECORDED')
                return False
            evidence = save_evidence()
            accept(source, evidence, quote, observed_on=day, _commit=lambda insert: insert())
            return True

        return run_short_write(save, idempotent=True, max_attempts=3)

    previous = _observations().filter(as_of_date=quote.as_of_date).first()
    if previous is not None:
        if previous.payload != quote.payload():
            raise ValueError('CFETS_DAY_ALREADY_RECORDED')
        return quote.as_of_date, False
    created = archive(source, store, body, fetched_at=fetched_at, mime_type='application/json',
        request_path=SOURCE_PATH, parser_version='CFETS_MIDPOINT_V1', as_of_date=quote.as_of_date,
        write_guard=write_guard, _commit=publish)
    return quote.as_of_date, created
