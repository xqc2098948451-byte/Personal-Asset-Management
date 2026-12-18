"""Owner-scoped portfolio trial against one published run."""
import re
from datetime import date
from decimal import Decimal, DecimalException

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError

from pam.accounts.api import _body, endpoint
from pam.accounts.monthly_expenses import wire_budget
from pam.authentication.errors import error
from pam.calculation.asymmetric_capital import InvalidHandoff, explain_allocation_plan, minor
from pam.calculation.context import arithmetic
from pam.calculation.portfolio_trial import BUCKETS, LEGS, NegativeBalance, simulate, simulate_coverage
from pam.core.transactions import read_transaction
from .common import AssetReadError, CurrentAssetReadContext, json_response


def inputs(ctx):
    def metric(key, unit='CNY'):
        row = ctx.metrics[key]
        if row['state'] != 'EVALUATED' or row['unit'] != unit:
            raise AssetReadError('TRIAL_INPUT_UNAVAILABLE', 503)
        return Decimal(row['value'])

    config = ctx.manifest['strategy_configuration']
    params = config['parameters']

    def parameter(key):
        return params[key]['value']

    amounts = {key: metric('allocation.' + key) for key in (
        'personal_total', 'strategic_base', 'equity', 'bond', 'gold', 'cash_total',
        'emergency_cash', 'active_cash', 'pending_cash', 'pending_investment')}
    # Current cashflow captures carry the reconciled balance as EMERGENCY.
    # Only legacy runs without a floor keep that balance outside the trial.
    amounts['cash'] = amounts['cash_total'] if (config['schema_version'] == 4 or
        parameter('cash.emergency.include_in_strategic_denominator')) else (
            amounts['active_cash'] + amounts['pending_cash'])
    equity = amounts['equity']
    for key in BUCKETS:
        # Remove only the division residue of the persisted fractional weights.
        value = equity * metric('weight.' + key, 'fraction') if equity else Decimal(0)
        cents = value.quantize(Decimal('.01'))
        amounts[key] = cents if abs(cents - value) < Decimal('1e-28') else value
    largest = max(BUCKETS, key=amounts.get)
    amounts[largest] += equity - sum(amounts[k] for k in BUCKETS)

    bands = {}
    for key in (*LEGS, 'equity'):
        group = 'equity' if key in BUCKETS else 'allocation'
        if not params.get('settings.' + group + '.enabled', {'value': True})['value']:
            continue
        target = ctx.target(group + '.' + ('investment_cash' if key == 'cash' else key))
        if target['lower'] is not None and target['upper'] is not None:
            bands[key] = Decimal(target['lower']), Decimal(target['upper'])

    floor = None
    if config['schema_version'] == 4:
        captured = ctx.assessment['financial']['capital']['floor']
        state = ctx.manifest['financial_state']['payload']
        floor = dict(eligible=captured['eligible_bond_minor'], requirements=dict(
            fixed=minor(metric('allocation.monthly_fixed_expense', 'CNY_PER_MONTH')),
            liabilities=state['liabilities'] if state['liabilities_confirmed'] else None,
            day=date.fromisoformat(ctx.valuation_date), tier1=parameter('survival.tier1_cash_months'),
            tier2=parameter('survival.tier2_total_months')))
    return dict(amounts=amounts, bands=bands, floor_inputs=floor,
                include_emergency=parameter('cash.emergency.include_in_strategic_denominator'))


@endpoint('POST')
def trial(request):
    body = _body(request, set(), optional=(*LEGS, 'include_coverage'))
    include = body.pop('include_coverage', False)
    if type(include) is not bool:
        return error(request, 'TRIAL_INVALID_COVERAGE', 'Expected boolean.', 400)
    if request.GET or any(type(v) not in (str, int) or not re.fullmatch(
            r'-?[0-9]{1,16}(?:\.[0-9]{1,2})?', str(v)) for v in body.values()):
        return error(request, 'TRIAL_INVALID_AMOUNT', 'Use decimal CNY strings with at most two places.', 400)
    changes = {key: Decimal(value) for key, value in body.items()}
    try:
        with read_transaction(), arithmetic():
            ctx = CurrentAssetReadContext.load(request.user.pk)
            data = simulate(**inputs(ctx), changes=changes)
            if include:
                data['coverage_comparison'] = wire_budget(simulate_coverage(
                    ctx.manifest, ctx.assessment.get('financial'), date.fromisoformat(ctx.valuation_date), changes))
            return _trial_response(request, ctx, data)
    except NegativeBalance:
        return error(request, 'TRIAL_NEGATIVE_BALANCE', 'Negative balance after trial.', 400)
    except AssetReadError as exc:
        return error(request, exc.code, 'Trial assessment unavailable.', exc.status)
    except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError, KeyError, DecimalException):
        return error(request, 'TRIAL_INPUT_UNAVAILABLE', 'Trial inputs unavailable.', 503)


def _trial_response(request, ctx, data):
    response = json_response(request, ctx.envelope(data))
    if request.method == 'POST' and hasattr(request, 'session'):
        # Read-only simulations must not persist an idle-timeout renewal.
        request.session.modified = False
    return response


def _plan_inputs(ctx):
    p = ctx.manifest
    captured = (ctx.assessment.get('financial') or {}).get('capital')
    if not captured or captured.get('plan') is None:
        return p, captured, {}, {}, []

    def cents(key):
        metric = ctx.metrics[key]
        if metric['unit'] != 'CNY' or metric['state'] != 'EVALUATED':
            raise AssetReadError('TRIAL_INPUT_UNAVAILABLE', 503)
        return minor(Decimal(metric['value']))

    amounts = {k: cents('allocation.' + k) for k in ('cash_total', 'equity', 'bond', 'gold')}
    # Match capital_report's per-position rounding, including standalone DCA positions.
    equity = dict.fromkeys(BUCKETS, 0)
    for account in p['accounts']:
        bucket = account['entity'].get('bucket')
        if bucket in equity:
            equity[bucket] += cents('fund.' + account['reference']['id'] + '.market_value')
    for fund in p.get('dca_deduction_effects', {}).get('funds', {}).values():
        if not fund['manual_holding'] and fund['confirmed_ref'] and fund['bucket'] in equity:
            equity[fund['bucket']] += cents('fund.' + fund['confirmed_ref']['id'] + '.market_value')
    return p, captured, amounts, equity, ctx.assessment['rebalance_assessment']['execution_constraints']


def plan(request):
    return _get_plan(request) if request.method == 'GET' else _post_plan(request)


@endpoint('GET')
def _get_plan(request):
    return _plan(request, {})


@endpoint('POST')
def _post_plan(request):
    return _plan(request, _body(request, set(), optional=('hypothetical_inflow', 'handoff_amount')))


def _plan(request, body):
    if request.GET or any(type(v) not in (str, int) or not re.fullmatch(
            r'[0-9]{1,16}(?:\.[0-9]{1,2})?', str(v)) for v in body.values()):
        return error(request, 'TRIAL_INVALID_AMOUNT', 'Expected nonnegative decimal CNY.', 400)
    try:
        with read_transaction(), arithmetic():
            inflow = minor(Decimal(body.get('hypothetical_inflow', 0)))
            amount = minor(Decimal(body['handoff_amount'])) if 'handoff_amount' in body else None
            if amount == 0:
                raise InvalidHandoff
            ctx = CurrentAssetReadContext.load(request.user.pk)
            data = explain_allocation_plan(*_plan_inputs(ctx), hypothetical_inflow_minor=inflow,
                                           handoff_executable_minor=amount)
            return _trial_response(request, ctx, wire_budget(data))
    except InvalidHandoff:
        return error(request, 'TRIAL_INVALID_HANDOFF', 'Handoff must be positive and within executable buys.', 400)
    except AssetReadError as exc:
        return error(request, exc.code, 'Trial assessment unavailable.', exc.status)
    except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError, KeyError, DecimalException):
        return error(request, 'TRIAL_INPUT_UNAVAILABLE', 'Trial inputs unavailable.', 503)


@endpoint('POST')
def scenarios(request):
    from pam.calculation.portfolio_scenarios import scenarios as compare

    if hasattr(request, 'session'):
        request.session.modified = False
    body = _body(request, set(), optional=('run_id', 'strategy_version_id', 'data_generation', 'pause_window_months'))
    months = body.pop('pause_window_months', 6)
    if (request.GET or type(months) is not int or not 1 <= months <= 120
            or any(type(value) is not (int if key == 'data_generation' else str) for key, value in body.items())):
        return error(request, 'TRIAL_INVALID_CONTEXT', 'Invalid scenario parameters.', 400)
    try:
        with read_transaction(), arithmetic():
            ctx = CurrentAssetReadContext.load(request.user.pk)
            if any(getattr(ctx, key) != value for key, value in body.items()):
                return error(request, 'TRIAL_CONTEXT_MISMATCH', 'Published context changed.', 409)
            params = inputs(ctx)
            data = compare(ctx, params['amounts'], params['floor_inputs'], params['include_emergency'], months)
            return _trial_response(request, ctx, wire_budget(data))
    except AssetReadError as exc:
        return error(request, exc.code, 'Trial assessment unavailable.', exc.status)
    except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError, KeyError, DecimalException):
        return error(request, 'TRIAL_INPUT_UNAVAILABLE', 'Trial inputs unavailable.', 503)
