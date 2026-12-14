"""Owner-scoped portfolio trial against one published run."""
import json
import re
from datetime import date
from decimal import Decimal, DecimalException

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError

from pam.accounts.api import _body, endpoint
from pam.authentication.errors import error
from pam.calculation.asymmetric_capital import minor
from pam.calculation.context import arithmetic
from pam.calculation.models import ValuationRun
from pam.calculation.portfolio_trial import BUCKETS, LEGS, NegativeBalance, simulate
from pam.core.transactions import read_transaction
from .common import AssetReadError, CurrentAssetReadContext, json_response


def inputs(ctx, owner_id):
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
        compact = ValuationRun.objects.values_list('compact_manifest', flat=True).get(
            owner_id=owner_id, pk=ctx.run_id)
        captured = json.loads(compact)['financial']['capital']['floor']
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
    body = _body(request, set(), optional=LEGS)
    if request.GET or any(type(v) not in (str, int) or not re.fullmatch(
            r'-?[0-9]{1,16}(?:\.[0-9]{1,2})?', str(v)) for v in body.values()):
        return error(request, 'TRIAL_INVALID_AMOUNT', 'Use decimal CNY strings with at most two places.', 400)
    changes = {key: Decimal(value) for key, value in body.items()}
    try:
        with read_transaction(), arithmetic():
            ctx = CurrentAssetReadContext.load(request.user.pk)
            data = simulate(**inputs(ctx, request.user.pk), changes=changes)
            return json_response(request, ctx.envelope(data))
    except NegativeBalance:
        return error(request, 'TRIAL_NEGATIVE_BALANCE', 'Negative balance after trial.', 400)
    except AssetReadError as exc:
        return error(request, exc.code, 'Trial assessment unavailable.', exc.status)
    except (DatabaseError, ObjectDoesNotExist, ValidationError, ValueError, TypeError, KeyError, DecimalException):
        return error(request, 'TRIAL_INPUT_UNAVAILABLE', 'Trial inputs unavailable.', 503)
