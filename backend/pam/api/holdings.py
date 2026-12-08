"""Captured account facts; no calls to current_revision or mutable account state."""
from pam.calculation.bond_quote_inputs import captured_sell_quote
from pam.market.official_profiles import DEFAULT_BOND_BANK

from .common import asset_get, page
from .metrics import metric, scaled_fact


def nav_for(ctx, code):
    leaves = [l for l in ctx.manifest['market'] if l['model'] == 'observation'
        and l['identity'] in ctx.manifest['selected_observation_ids']
        and l['data']['kind'] == 'nav' and l['data']['payload']['instrument'] == code]
    if len(leaves) != 1:
        return dict(value=None, unit='NAV_PER_FUND_UNIT', as_of_date=None, source_refs=[],
            observation_id=None, reason='EXACT_NAV_INPUT_UNAVAILABLE', valuation_binding='NOT_IN_CURRENT_RUN')
    leaf = leaves[0]
    return dict(value=leaf['data']['payload']['unit_nav'], unit='NAV_PER_FUND_UNIT',
        currency=leaf['data']['payload']['currency'], as_of_date=leaf['data']['as_of_date'],
        source_refs=[leaf['source_identity']], observation_id=leaf['identity'],
        reason=None, valuation_binding='IN_CURRENT_RUN')


def dca_facts(ctx, module):
    holdings = {a['entity']['id']: a['entity']['module'] for a in ctx.manifest['accounts']
        if a['reference']['entity_type'] == 'holding_revision'}
    result = []
    for item in ctx.manifest['accounts']:
        if item['reference']['entity_type'] != 'dca_plan_revision':
            continue
        data, entity = item['data'], item['entity']
        if data.get('removed'):
            continue
        if entity.get('module', holdings.get(entity['holding_id'])) != module:
            continue
        result.append(dict(holding_id=entity['holding_id'], fund_code=entity.get('fund_code'), plan_id=entity['id'],
            revision_id=item['reference']['id'], amount=scaled_fact(data['amount_minor'], 2), unit='CNY',
            frequency_kind=data['frequency_kind'], active=data['active'], effective_date=data['effective_date'],
            as_of_date=data['as_of_date'], confirmation=ctx.confirmations[data['confirmation_id']],
            **({'purchase_terms':data['purchase_terms']} if data.get('purchase_terms') is not None else {}),
            valuation_binding='IN_CURRENT_RUN'))
    return sorted(result, key=lambda r: r['plan_id'])


def account_facts(ctx, module=None):
    result = []
    deductions = ctx.manifest.get('dca_deduction_effects', {})
    for item in ctx.manifest['accounts']:
        reference, data, entity = item['reference'], item['data'], item['entity']
        kind = reference['entity_type']
        if kind == 'dca_plan_revision':
            continue
        asset_module = entity.get('module', 'bond' if kind == 'bond_holding_revision' else 'cash')
        if module and module != asset_module:
            continue
        prefix = ('fund.' if kind == 'holding_revision' else 'bond.') + reference['id']
        row = dict(module=asset_module, asset_id=entity.get('fund_id', entity.get('instrument_id', entity['id'])),
            asset_code=entity.get('fund_code', entity.get('bond_code')), holding_id=entity['id'],
            position_id=entity['id'] if asset_module == 'cash' else None,
            revision_id=reference['id'], revision_reference=reference,
            confirmation_id=data['confirmation_id'], confirmation=ctx.confirmations[data['confirmation_id']],
            as_of_date=data['as_of_date'], units=scaled_fact(data.get('units_scaled', data.get('original_units_scaled')), 6),
            face_amount=scaled_fact(data.get('face_amount_minor'), 2), amount=scaled_fact(data.get('amount_minor'), 2),
            total_cost=scaled_fact(data.get('total_cost_minor'), 2), unit='CNY',
            classification=data.get('cash_kind') or entity.get('bucket') or entity.get('cash_kind') or asset_module,
            intended_asset=data.get('intended_equity_bucket') or data.get('intended_asset_class'),
            archived=bool(entity.get('archived_at') or data.get('operation') == 'ARCHIVE'),
            valuation_binding='IN_CURRENT_RUN',
            pending_fields=dict(kind=data.get('pending_kind'), amount=scaled_fact(data.get('pending_amount_minor'), 2),
                units=scaled_fact(data.get('pending_units_scaled'), 6), attribution=data.get('attribution'),
                included_in_cash=data.get('included_in_cash'), included_in_total_cost=data.get('included_in_total_cost')),
            data_status=None, data_status_reason='FIELD_LEVEL_STATUS_NOT_AVAILABLE')
        if asset_module == 'cash':
            row['storage_label'] = data.get('storage_label')
            row['planned_use'] = data.get('planned_use')
            adjustment = deductions.get('cash', {}).get(entity['id'], 0)
            if adjustment:
                row['amount'] = scaled_fact(data['amount_minor'] + adjustment, 2)
        if asset_module != 'cash':
            row.update(market_value=metric(ctx, prefix + '.market_value'),
                unrealized_pl=metric(ctx, prefix + '.unrealized_pl'),
                unrealized_return=metric(ctx, prefix + '.unrealized_return', 'fraction'))
        if kind == 'holding_revision':
            row['nav'] = nav_for(ctx, entity['fund_code'])
            automatic = deductions.get('funds', {}).get(entity['id'])
            if automatic:
                row['units'] = scaled_fact(data['units_scaled'] + automatic['units_micro'], 6)
                row['total_cost'] = scaled_fact(data['total_cost_minor'] + automatic['cost_minor'], 2)
                row['pending_fields']['automatic_amount'] = scaled_fact(automatic['pending_minor'], 2)
        if kind == 'bond_holding_revision':
            side = captured_sell_quote(entity, ctx.manifest['market'])
            row['bank_code'] = entity.get('bank_code', DEFAULT_BOND_BANK)
            row['bond_type'] = side['data'].get('category') if side else None
            row.update(ytm=metric(ctx, prefix + '.ytm', 'DECIMAL_RATE'),
                cost_xirr=metric(ctx, prefix + '.cost_xirr', 'DECIMAL_RATE'),
                modified_duration=metric(ctx, prefix + '.duration', 'YEARS'),
                dv01=metric(ctx, prefix + '.dv01', 'CNY_PER_1BP'))
            if data.get('purchase_lots') is not None:
                row['purchase_lots'] = data['purchase_lots']
        result.append(row)
    return sorted(result, key=lambda r: (r['module'], r['holding_id']))


@asset_get(selectors=('archived',), paginated=True)
def holdings(ctx, query):
    archived = query.get('archived', 'false') == 'true'
    rows = [r for r in account_facts(ctx) if r['archived'] == archived]
    return page(rows, query)
