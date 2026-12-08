"""Wire contracts for successful core asset reads, expressed in JSON Schema 2020-12.

The registry is independent of Django. It describes serialized JSON, including
fields that the frontend drops or normalizes when decoding older responses.
"""
from datetime import date
import json
from math import isfinite
import re

from pam.market.official_profiles import BANK_PROFILES

from .metrics import ASSET_READ_SCHEMA_VERSION


def ref(name):
    return {'$ref': f'#/$defs/{name}'}


def obj(*, optional=(), extra=False, **fields):
    return {'type': 'object', 'properties': fields,
        'required': [key for key in fields if key not in optional], 'additionalProperties': extra}


def array(items):
    return {'type': 'array', 'items': items}


def mapping(values):
    return {'type': 'object', 'additionalProperties': values}


def choice(*values):
    return {'enum': list(values)}


def union(*schemas):
    return {'anyOf': list(schemas)}


def nullable(schema):
    return union(schema, NULL)


STRING = {'type': 'string'}
NONEMPTY = {**STRING, 'minLength': 1}
DATE = {**STRING, 'pattern': r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$', 'format': 'date'}
MONTH = {**STRING, 'pattern': r'^[0-9]{4}-(?:0[1-9]|1[0-2])$'}
DECIMAL = {**STRING, 'pattern': r'^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$', 'maxLength': 256}
MINOR = union({'type': 'integer', 'minimum': -(2**53 - 1), 'maximum': 2**53 - 1},
    {**STRING, 'pattern': r'^-?(?:0|[1-9][0-9]{0,30})$'})
NATURAL = {'type': 'integer', 'minimum': 0}
BOOLEAN = {'type': 'boolean'}
NULL = {'type': 'null'}

JSON = ref('JsonValue')
NS = nullable(STRING)
ND = nullable(DECIMAL)
DAY = nullable(DATE)
METRIC = ref('Metric')
INPUT_DATES = array(ref('InputDate'))
REFERENCES = array(ref('Reference'))
DATA_STATUS = ref('DataStatus')
NOT_EVALUATED = choice('NOT_EVALUATED')
EVALUATION = choice('EVALUATED', 'NOT_EVALUATED')
BINDING = choice('IN_CURRENT_RUN', 'NOT_IN_CURRENT_RUN')
SIDE = choice('CLIENT_BUY', 'CLIENT_SELL')
BOND_BANK = choice(*BANK_PROFILES)

_envelope = dict(schema_version=choice(ASSET_READ_SCHEMA_VERSION), request_id=NONEMPTY,
    run_id=NONEMPTY, strategy_version_id=NONEMPTY, data_generation=NATURAL, calculated_at=STRING,
    valuation_date=DATE, input_dates=INPUT_DATES, display_snapshot=ref('DisplaySnapshot'))
_summary = dict(investment_risk_status=ref('RiskStatus'), data_status=DATA_STATUS,
    evaluation_coverage=ref('Coverage'), unknown_rules=array(ref('Finding')), known_findings=array(ref('Finding')),
    worst_known_risk=nullable(choice('GREEN', 'YELLOW', 'RED')), rebalance_assessment=ref('Rebalance'))
_rule_key = dict(rule_id=STRING, rule_version=STRING, module=STRING, scope=STRING)
_rule_keys = array(ref('RuleKey'))
_target = dict(lower=ND, upper=ND, lower_tolerance=ND, upper_tolerance=ND)
_daily = dict(business_date=DATE, total_assets=ND, net_worth=ND, debt_principal=ND,
    equity=ND, bond=ND, gold=ND, cash=ND)
_nav = dict(value=ND, unit=STRING, as_of_date=DAY, reason=NS, valuation_binding=BINDING,
    source_refs=array(ref('SourceIdentity')), observation_id=NS, currency=STRING)
_pending = dict(kind=NS, amount=ND, units=ND, attribution=NS, included_in_cash=NS,
    included_in_total_cost=NS, automatic_amount=ND)
_holding = dict(asset_id=STRING, asset_code=NS, holding_id=STRING, position_id=NS, revision_id=STRING,
    revision_reference=ref('Reference'), confirmation_id=STRING, confirmation=ref('Confirmation'),
    as_of_date=DATE, units=ND, face_amount=ND, amount=ND, total_cost=ND, unit=STRING, classification=STRING,
    intended_asset=NS, archived=BOOLEAN, valuation_binding=choice('IN_CURRENT_RUN'),
    pending_fields=ref('PendingFields'), data_status=nullable(DATA_STATUS), data_status_reason=NS)
_valued = dict(market_value=METRIC, unrealized_pl=METRIC, unrealized_return=METRIC)
_dca = dict(holding_id=NS, fund_code=NS, plan_id=STRING, revision_id=STRING, amount=DECIMAL, unit=STRING,
    frequency_kind=choice('DAILY', 'WORKDAY', 'WEEKLY', 'MONTHLY'), active=BOOLEAN, effective_date=DATE,
    as_of_date=DATE, confirmation=ref('Confirmation'), purchase_terms=ref('PurchaseTerms'),
    valuation_binding=choice('IN_CURRENT_RUN'))
_price = dict(value=ND, unit=choice('CNY_PER_100_FACE'), price_basis=choice('DIRTY'), currency=choice('CNY'),
    quote_id=NS, snapshot_id=NS, quote_date=DAY, quote_timestamp=NS, availability=choice('CURRENT', 'FALLBACK', 'MISSING'),
    fallback_reason=NS, used_in_current_run=BOOLEAN, valuation_input_binding=BINDING,
    source_refs=array(ref('SourceIdentity')), fetched_at=NS, not_evaluated_reason=NS)
_expense_amount = nullable(MINOR)
_budget_totals = dict(monthly_total_minor=_expense_amount, annual_due_total_minor=_expense_amount,
    annual_total_minor=_expense_amount, annual_monthly_equivalent_minor=_expense_amount,
    coverage_monthly_minor=_expense_amount, remaining_monthly_minor=_expense_amount,
    remaining_annual_due_minor=_expense_amount)

DEFINITIONS = {
    'JsonValue': union(STRING, {'type': 'number'}, BOOLEAN, NULL, array(JSON), mapping(JSON)),
    'DataStatus': choice('FRESH', 'STALE', 'MISSING', 'CONFLICT'),
    'RiskStatus': choice('GREEN', 'YELLOW', 'RED', 'NOT_EVALUATED'),
    'Reference': obj(entity_type=STRING, id=STRING, version=nullable(NATURAL)),
    'SourceIdentity': obj(id=STRING, identifier=STRING, version=STRING),
    'InputDate': obj(kind=STRING, as_of_date=DATE, reference=ref('Reference')),
    'Metric': obj(metric_key=STRING, value=ND, unit=STRING, state=EVALUATION, as_of_date=DAY,
        input_dates=INPUT_DATES, provenance=REFERENCES, source_refs=REFERENCES, data_status=nullable(DATA_STATUS),
        data_status_reason=NS, not_evaluated_reason=NS),
    'Target': obj(**_target),
    'DeviationTarget': obj(**_target, unit=STRING),
    'RuleKey': obj(**_rule_key),
    'RuleDefinition': obj(**_rule_key, critical=BOOLEAN, unit=STRING, dependency_ids=array(STRING),
        applicability=STRING, applicability_reason=NS),
    'Coverage': obj(complete=BOOLEAN, total_current_rules=NATURAL, applicable_rules=NATURAL,
        evaluable_applicable_rules=NATURAL, critical_unknown_rules=NATURAL, current_rule_keys=_rule_keys,
        applicable_rule_keys=_rule_keys, evaluable_rule_keys=_rule_keys, unknown_rule_keys=_rule_keys,
        critical_unknown_rule_keys=_rule_keys, not_applicable_rule_keys=_rule_keys),
    'Finding': obj(definition=ref('RuleDefinition'), strategy_version_ref=ref('Reference'), lifecycle=STRING,
        applicable=BOOLEAN, status=STRING, current=JSON, target=JSON, reason=NS,
        missing_dependency_ids=array(STRING), input_dates=INPUT_DATES, provenance=REFERENCES, input_hash=STRING),
    'Deviation': obj(scope=STRING, status=STRING, reason=NS, current=ND, deviation=ND, target=ref('DeviationTarget')),
    'Constraint': obj(code=STRING, channel=NS, constraint_scope=NS, identity=NS, limit_text=NS, limit_unit=NS,
        reason=NS, state=NS, threshold_inclusive=nullable(BOOLEAN), aggregation_codes=nullable(array(STRING)),
        optional=('threshold_inclusive', 'aggregation_codes')),
    'Rebalance': obj(assessment_only=BOOLEAN, cashflows_received=BOOLEAN, strategy_version_id=STRING,
        deviations=array(ref('Deviation')), execution_constraints=array(ref('Constraint')), funding_order=array(STRING),
        major_risks=_rule_keys, context_hash=STRING, enabled=BOOLEAN, cash_settings_enabled=BOOLEAN,
        intended_attributions=JSON, optional=('cash_settings_enabled',)),
    'DisplaySnapshot': obj(schema_version=choice(1), scope=choice('PUBLIC', 'ACCOUNT', 'SYSTEM'),
        state=choice('CURRENT', 'STALE', 'ERROR'), generated_at=STRING, valid_until=STRING, version=STRING, reason=NS),
    'Envelope': obj(**_envelope, data=JSON, optional=('display_snapshot',)),
    'Pagination': obj(limit={'type': 'integer', 'minimum': 1, 'maximum': 100}, offset=NATURAL, count=NATURAL),
    'Unavailable': obj(value=NULL, state=NOT_EVALUATED, reason=STRING),
    'DailySeriesPoint': obj(**_daily),
    'OverviewDelta': ref('DailySeriesPoint'),
    'EquityDelta': obj(business_date=DATE, equity=ND),
    'BondDelta': obj(business_date=DATE, bond=ND),
    'GoldDelta': obj(business_date=DATE, gold=ND),
    'CashDelta': obj(business_date=DATE, cash=ND),
    'Confirmation': obj(id=STRING, module=STRING, as_of_date=DATE, confirmed_at=STRING),
    'Nav': obj(**_nav, optional=('currency',)),
    'HoldingNav': obj(holding_id=STRING, **_nav, optional=('currency',)),
    'PendingFields': obj(**_pending, optional=('automatic_amount',)),
    'HoldingPendingFields': obj(holding_id=STRING, **_pending, optional=('automatic_amount',)),
    'HoldingBase': obj(**_holding),
    'FundHolding': obj(**_holding, module=choice('equity', 'gold'), **_valued, nav=ref('Nav')),
    'BondHolding': obj(**_holding, module=choice('bond'), bank_code=BOND_BANK, bank_name=NONEMPTY,
        **_valued, ytm=METRIC, cost_xirr=METRIC,
        modified_duration=METRIC, dv01=METRIC, bond_type=NS, maturity_date=DAY, maturity_reason=NS,
        maturity_sources=array(obj(source=STRING, id=STRING)), purchase_lots=array(obj(
            settlement_date=DAY, face_amount=DECIMAL, total_cost=DECIMAL)), optional=('bank_code', 'bank_name', 'purchase_lots')),
    'CashHolding': obj(**_holding, module=choice('cash'), storage_label=NS, planned_use=NS),
    'Holding': union(ref('FundHolding'), ref('BondHolding'), ref('CashHolding')),
    'OfficialSummary': obj(version=choice('EID_PRODUCT_SUMMARY_V1'), code=STRING, currency=choice('CNY'),
        customer=choice('ORDINARY'), source_name=STRING, source_url=STRING, publication_date=DATE,
        title=STRING, body_sha256=STRING, subscription=array(obj(lower=DECIMAL, upper=ND,
            kind=choice('RATE', 'FIXED'), value=DECIMAL)), operating_included_in_nav=choice(True),
        comprehensive_rate=ND, optional=('comprehensive_rate',), extra=True),
    'PurchaseTerms': union(obj(schema_version=choice(1), channel=choice('MANAGER_OWN_DIRECT'), fee_amount=DECIMAL),
        obj(schema_version=choice(1), channel=choice('OTHER'), channel_name=STRING, discount=DECIMAL,
            official_summary=ref('OfficialSummary'))),
    'Dca': obj(**_dca, optional=('purchase_terms',)),
    'CashAvailablePlan': obj(**_dca, module=choice('equity', 'gold'), optional=('purchase_terms',)),
    'FxRate': obj(pair=STRING, rate=STRING, as_of_date=DAY, published_at=NS, stale=BOOLEAN, observation_id=STRING,
        optional=('as_of_date', 'published_at', 'stale', 'observation_id')),
    'CashExpenseItem': obj(name=STRING, amount_minor=MINOR, id=NS, remaining_minor=_expense_amount,
        paid_minor=_expense_amount, status=nullable(choice('UNPAID', 'PARTIAL', 'PAID', 'DUE_THIS_MONTH', 'OVERDUE', 'UPCOMING')),
        fx_missing=BOOLEAN, cadence=choice('MONTHLY', 'ANNUAL'), currency=choice('CNY', 'USD'),
        due_month=nullable({'type': 'integer', 'minimum': 1, 'maximum': 12}), original_amount_minor=MINOR,
        settled=BOOLEAN, paid_period=NS, cash_position_id=NS,
        optional=('id', 'remaining_minor', 'paid_minor', 'status', 'fx_missing', 'cadence', 'currency',
            'due_month', 'original_amount_minor', 'settled', 'paid_period', 'cash_position_id')),
    'CashBudget': obj(month=MONTH, basis=choice('CONFIRMED', 'LEGACY_ESTIMATE', 'UNKNOWN'),
        items=array(ref('CashExpenseItem')), total_minor=_expense_amount, remaining_fixed_minor=_expense_amount,
        remaining_dca_minor=_expense_amount, balance_minor=_expense_amount, available_minor=_expense_amount,
        fx_rate=nullable(ref('FxRate')), fx_missing=BOOLEAN, **_budget_totals,
        optional=('fx_rate', 'fx_missing', *_budget_totals)),
    'CashFlow': obj(schema_version=choice('cashflow-v1'), state=choice('READY', 'UNSET', 'UNAVAILABLE'),
        missing_reasons=array(STRING), balance=METRIC, monthly_income=METRIC, monthly_expense=METRIC,
        pending_investment=METRIC, last_check=nullable(obj(as_of_date=DATE, actual=DECIMAL, simulated=DECIMAL,
            difference=DECIMAL)), simulation_plan=nullable(obj(as_of_date=DATE, amount=DECIMAL)),
        simulation_plans=array(obj(plan_id=STRING, plan_revision_id=STRING, amount=DECIMAL, as_of_date=DATE,
            enabled=BOOLEAN)), available_plans=array(ref('CashAvailablePlan')), pending_simulation_ids=array(STRING)),
    'BuyPrice': obj(side=choice('CLIENT_BUY'), **_price, optional=('quote_timestamp',)),
    'SellPrice': obj(side=choice('CLIENT_SELL'), **_price, optional=('quote_timestamp',)),
    'QuoteYield': obj(value=ND, unit=choice('DECIMAL_RATE'), origin=choice('SYSTEM_CALCULATED'), status=EVALUATION,
        reason=NS, quote_id=NS, quote_date=DAY, source_refs=array(ref('SourceIdentity')), used_in_current_run=BOOLEAN,
        metric_snapshot_id=NS, reference_observed_at=NS, computed_at=NS, scope=NS, modified_duration=ND, dv01_per_100=ND),
    'QuoteRow': obj(instrument_code=STRING, bank_code=BOND_BANK, bank_name=NONEMPTY,
        name=STRING, type=STRING, coupon=ND, coupon_unit=choice('PERCENT'),
        maturity=DAY, maturity_reason=NS, maturity_contract_revision_id=NS, remaining_maturity=NS,
        remaining_maturity_reason=NS, quote_date=obj(client_buy=DAY, client_sell=DAY),
        client_buy_price=ref('BuyPrice'), client_sell_price=ref('SellPrice'),
        client_buy_ytm=ref('QuoteYield'), client_sell_ytm=ref('QuoteYield'),
        coverage=obj(scope=choice('ADMITTED_CURRENT_QUOTE_SIDES'), available_sides=array(SIDE),
            full_market_coverage=choice('NOT_ASSERTED')), data_status=nullable(DATA_STATUS), data_status_reason=NS,
        used_in_current_run=BOOLEAN, optional=('bank_code', 'bank_name')),
    'OverviewData': obj(previous_day_delta=nullable(ref('OverviewDelta')), daily_series=array(ref('DailySeriesPoint')),
        personal_total=METRIC, strategic_base=METRIC, equity=METRIC, bond=METRIC, gold=METRIC, net_assets=METRIC,
        nav_disclosure_policy=nullable(choice('nav-disclosure-not-assessed-v1')), cash_balance=METRIC,
        pending_investment=METRIC, emergency_cash=METRIC, investment_cash=METRIC, pending_allocation_cash=METRIC,
        cash_total=METRIC, target_ranges=mapping(ref('Target')), top_level_weights=obj(
            equity=METRIC, bond=METRIC, gold=METRIC, cash=METRIC), equity_bucket_weights=mapping(METRIC),
        valuation_date_vector=INPUT_DATES, goal_summary=NULL, goal_summary_reason=STRING,
        monthly_trend=NULL, monthly_trend_reason=STRING, **_summary),
    'EquityData': obj(previous_day_delta=nullable(ref('EquityDelta')), **_valued, total_cost=METRIC,
        current_weight=METRIC, bucket_weights=mapping(METRIC), target_ranges=mapping(ref('Target')),
        target_range=ref('Target'), deviations=array(ref('Deviation')), holdings=array(ref('FundHolding')),
        dca_plans=array(ref('Dca')), pending_allocation=array(ref('CashHolding')),
        execution_constraints=array(ref('Constraint')), nav=array(ref('HoldingNav')), index_data=ref('Unavailable'),
        **_summary),
    'BondsData': obj(previous_day_delta=nullable(ref('BondDelta')), holdings=array(ref('BondHolding')),
        face_amount=METRIC, total_cost=METRIC, market_value=METRIC, portfolio_ytm=METRIC, cost_xirr=METRIC,
        modified_duration=METRIC, weighted_benchmark=METRIC, duration_target=METRIC, dv01=METRIC,
        presentation=obj(bands=array(obj(key=STRING, proportion=METRIC)), positions=array(obj(holding_id=STRING,
            code=STRING, duration_contribution=METRIC, dv01=METRIC, risk_share=METRIC))),
        maturity_structure=ref('Unavailable'), duration_contribution=ref('Unavailable'), dv01_contribution=ref('Unavailable'),
        liquidity_status=ref('Unavailable'), data_date=INPUT_DATES, coverage=ref('Coverage'),
        rebalance_assessment=ref('Rebalance'), target_parameters=mapping(obj(type=STRING, unit=STRING, value=JSON)),
        cashflows=ref('Unavailable')),
    'GoldData': obj(previous_day_delta=nullable(ref('GoldDelta')), funds=array(ref('FundHolding')),
        units=METRIC, total_cost=METRIC, **_valued, current_weight=METRIC, target_range=ref('Target'),
        dca_plans=array(ref('Dca')), nav=array(ref('HoldingNav')), nav_date=array(DAY), data_status=DATA_STATUS,
        last_confirmation=array(ref('Confirmation')), pending_fields=array(ref('HoldingPendingFields'))),
    'CashData': obj(previous_day_delta=nullable(ref('CashDelta')), total_cash=METRIC, emergency_cash=METRIC,
        investment_cash=METRIC, pending_allocation_cash=METRIC, cash_budget=nullable(ref('CashBudget')),
        categories=array(ref('CashHolding')), monthly_fixed_expense=METRIC,
        intended_asset=array(obj(position_id=STRING, intended_asset=NS)), living_expense_coverage=METRIC,
        cashflow=ref('CashFlow'), confirmation_date=array(ref('Confirmation')), data_status=DATA_STATUS,
        monthly_history=NULL, monthly_history_reason=STRING, emergency_in_strategic_denominator=BOOLEAN),
}

ENDPOINTS = {}
for _route, _name in (('overview', 'Overview'), ('equity', 'Equity'), ('bonds', 'Bonds'),
        ('gold', 'Gold'), ('cash', 'Cash'), ('bonds/quotes', 'BondQuotes')):
    _response = f'{_name}Response'
    _data = array(ref('QuoteRow')) if _name == 'BondQuotes' else ref(f'{_name}Data')
    _pagination = {'pagination': ref('Pagination')} if _name == 'BondQuotes' else {}
    DEFINITIONS[_response] = obj(**_envelope, data=_data, **_pagination, optional=('display_snapshot',))
    ENDPOINTS[f'/api/v1/{_route}/'] = ref(_response)


class SchemaValidationError(ValueError):
    def __init__(self, path, message):
        self.path = path
        super().__init__(f'{path}: {message}')


def _ref_name(schema):
    return schema['$ref'].removeprefix('#/$defs/')


def validate(schema, payload):
    """Raise a path-aware ValueError if a parsed JSON payload violates a contract."""
    _validate(schema, payload, '$')


def _validate(schema, value, path):
    if '$ref' in schema:
        return _validate(DEFINITIONS[_ref_name(schema)], value, path)
    if 'anyOf' in schema:
        failures = []
        for option in schema['anyOf']:
            try:
                return _validate(option, value, path)
            except SchemaValidationError as exc:
                failures.append(exc)
        raise max(failures, key=lambda exc: len(exc.path))
    if 'enum' in schema:
        if not any(type(value) is type(member) and value == member for member in schema['enum']):
            raise SchemaValidationError(path, f"expected one of {schema['enum']!r}")
        return

    kind = schema['type']
    matches = {
        'object': dict, 'array': list, 'string': str, 'integer': int, 'boolean': bool, 'null': type(None),
    }
    if kind == 'number':
        valid = type(value) is int or (type(value) is float and isfinite(value))
    else:
        valid = type(value) is matches[kind]
    if not valid:
        raise SchemaValidationError(path, f'expected {kind}')

    if kind == 'object':
        fields = schema.get('properties', {})
        for key in schema.get('required', ()):
            if key not in value:
                raise SchemaValidationError(f'{path}.{key}', 'required field is missing')
        extra = schema['additionalProperties']
        for key, child in value.items():
            child_path = f'{path}.{key}'
            if key in fields:
                _validate(fields[key], child, child_path)
            elif extra is False:
                raise SchemaValidationError(child_path, 'unexpected field')
            elif isinstance(extra, dict):
                _validate(extra, child, child_path)
    elif kind == 'array':
        for index, child in enumerate(value):
            _validate(schema['items'], child, f'{path}[{index}]')
    elif kind == 'integer':
        if value < schema.get('minimum', value) or value > schema.get('maximum', value):
            raise SchemaValidationError(path, 'integer is outside the permitted range')
    elif kind == 'string':
        if not schema.get('minLength', 0) <= len(value) <= schema.get('maxLength', len(value)):
            raise SchemaValidationError(path, 'string is outside the permitted length')
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            raise SchemaValidationError(path, f"expected pattern {schema['pattern']}")
        if schema.get('format') == 'date':
            try:
                date.fromisoformat(value)
            except ValueError:
                raise SchemaValidationError(path, 'expected a valid calendar date') from None


def to_json_schema():
    """Render the six response schemas and their route index as JSON text."""
    document = {'$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$comment': 'Generated by manage.py export_api_schema from pam.api.schemas.',
        'title': 'Personal Asset Management core read responses',
        'anyOf': list(ENDPOINTS.values()), 'x-endpoints': ENDPOINTS, '$defs': DEFINITIONS}
    return json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def _typescript(schema, depth=0):
    if '$ref' in schema:
        return _ref_name(schema)
    if 'enum' in schema:
        return ' | '.join(json.dumps(value) for value in schema['enum'])
    if 'anyOf' in schema:
        return ' | '.join(_typescript(option, depth) for option in schema['anyOf'])
    kind = schema['type']
    if kind == 'array':
        return f"Array<{_typescript(schema['items'], depth)}>"
    if kind != 'object':
        return 'number' if kind == 'integer' else kind

    fields = schema.get('properties', {})
    extra = schema['additionalProperties']
    index_type = 'unknown' if extra is True else _typescript(extra, depth + 1) if extra else None
    if not fields:
        return f'Record<string, {index_type}>'
    pad = '  ' * depth
    lines = ['{']
    if index_type is not None:
        lines.append(f'{pad}  [key: string]: {index_type};')
    for key, child in fields.items():
        optional = '' if key in schema['required'] else '?'
        lines.append(f'{pad}  {key}{optional}: {_typescript(child, depth + 1)};')
    lines.append(f'{pad}}}')
    return '\n'.join(lines)


def to_ts_dts():
    """Render importable TypeScript declarations for the same wire contracts."""
    declarations = ['// Generated by manage.py export_api_schema from pam.api.schemas.']
    declarations.extend(f'export type {name} = {_typescript(schema)};' for name, schema in DEFINITIONS.items())
    paths = '\n'.join(f'  {json.dumps(path)}: {_ref_name(schema)};' for path, schema in ENDPOINTS.items())
    declarations.append(f'export type CoreReadResponses = {{\n{paths}\n}};')
    return '\n\n'.join(declarations) + '\n'
