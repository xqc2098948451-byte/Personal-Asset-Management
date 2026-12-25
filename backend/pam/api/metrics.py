"""MetricDTO serialization only. No financial calculations or inferred validity."""
from datetime import date, datetime
from decimal import Decimal

ASSET_READ_SCHEMA_VERSION = 'asset-read-v1'


def decimal_string(value):
    if value is None:
        return None
    if isinstance(value, float):
        raise ValueError('Floating point is not an asset decimal.')
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError('Finite asset decimal required.')
    rendered = format(number, 'f')
    if '.' in rendered:
        rendered = rendered.rstrip('0').rstrip('.')
    return '0' if number == 0 else rendered


def scaled_fact(value, scale):
    """Lossless fixed-point account representation, never business arithmetic."""
    if value is None:
        return None
    if type(value) is not int:
        raise ValueError('Exact fixed-point account integer required.')
    digits = str(abs(value)).zfill(scale + 1)
    text = ('-' if value < 0 else '') + digits[:-scale] + '.' + digits[-scale:]
    return decimal_string(text)


def public_value(value):
    """Unwrap WU021's typed decimal/date representation; reject JSON floats."""
    if isinstance(value, dict):
        if set(value) == {'$decimal'}:
            return decimal_string(value['$decimal'])
        if set(value) in ({'$date'}, {'$utc'}, {'$ref'}):
            return public_value(next(iter(value.values())))
        return {k: public_value(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [public_value(v) for v in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return decimal_string(value)
    if isinstance(value, float):
        raise ValueError('Floating point is not an asset value.')
    return value


def compact_input_dates(items):
    """Keep the first full reference per kind/day in display order."""
    seen = set()
    result = []
    for item in items:
        key = (item['kind'], public_value(item['as_of_date']))
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def metric_dto(row, *, metric_key=None, unit=None, reason='METRIC_NOT_PERSISTED_IN_RUN'):
    if row is None:
        row = dict(metric_key=metric_key, value=None, unit=unit, state='NOT_EVALUATED',
            as_of_date=None, input_dates=[], provenance=[], not_evaluated_reason=reason)
    provenance = public_value(row['provenance'])
    return dict(metric_key=row['metric_key'], value=decimal_string(row['value']), unit=row['unit'],
        state=row['state'], as_of_date=public_value(row['as_of_date']),
        input_dates=compact_input_dates(public_value(row['input_dates'])), provenance=provenance,
        source_refs=[r for r in provenance if r.get('entity_type') == 'market_source'],
        data_status=None, data_status_reason='FIELD_LEVEL_STATUS_NOT_AVAILABLE',
        not_evaluated_reason=row['not_evaluated_reason'])


def metric(ctx, key, unit='CNY'):
    return metric_dto(ctx.metrics.get(key), metric_key=key, unit=unit)


def unavailable(reason):
    return dict(value=None, state='NOT_EVALUATED', reason=reason)
