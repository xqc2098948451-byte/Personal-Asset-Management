"""Archive-local personal revision and exact capture closure."""
import json
from datetime import date, datetime
from uuid import UUID

from pam.accounts.financial_state import (
    configured_cash_positions, normalize_financial_state, digest, POLICY, recorded_beijing_day, valid_revision_date,
)
from .restore import RestoreInvalid


def validate_financial_state(tables):
    def records(table):
        data=tables.get(table,dict(columns=[],rows=[]))
        return [dict(zip(data['columns'],r,strict=True)) for r in data['rows']]
    try:
        import re
        confirmations=records('accounts_accountconfirmation')
        previews={r['preview_id'] for r in confirmations}
        keys={(r['owner_id'], r['idempotency_key']) for r in confirmations}
        holding_owners={r['id']:r['owner_id'] for r in records('accounts_holding')}
        for row in records('accounts_datedfundcheck'):
            key=(holding_owners[row['holding_id']], row['idempotency_key'])
            if row['preview_id'] in previews or key in keys:
                raise ValueError('Conflicting successful preview or idempotency key')
            previews.add(row['preview_id'])
            keys.add(key)
        users={r['id'] for r in records('auth_user')}
        limits=records('core_systemstate')
        maximum=limits[0]['data_generation'] if limits else 0
        for row in records('accounts_investmentresolution'):
            if (row['owner_id'] not in users or row['preview_id'] in previews or not re.fullmatch(r'[0-9a-f]{64}',row['content_hash'])
                    or not 0<=row['base_generation']<row['published_generation']<=maximum):
                raise ValueError('Invalid abandoned preview closure')
        states={r['id']:r for r in records('accounts_financialstaterevision')}
        owners={r['id'] for r in records('auth_user')}
        generation=records('core_systemstate')
        maximum=generation[0]['data_generation'] if generation else 0
        events={str(UUID(str(e['id']))):e for e in records('accounts_cashflowevent')}
        cash_owners = {str(UUID(r['id'])): r['owner_id'] for r in records('accounts_cashposition')}
        cash_positions = {r['revision_id']: str(UUID(r['position_id'])) for r in records('accounts_cashpositionrevision')}
        states_by_generation = {(row['owner_id'], row['published_generation']): row for row in states.values()}
        confirmations_by_owner={}
        for c in records('accounts_accountconfirmation'):
            if c['module']=='cash' and c['idempotency_key'].startswith('cal:'):
                confirmations_by_owner.setdefault(c['owner_id'],set()).add((c['idempotency_key'],c['published_generation'],c['as_of_date']))
        for row in states.values():
            payload=json.loads(row['payload'])
            if (row['owner_id'] not in owners or normalize_financial_state(payload)!=payload
                    or digest(payload)!=row['content_hash'] or payload['as_of']!=row['as_of_date']
                    or not 1<=row['published_generation']<=maximum):
                raise ValueError('Financial state differs')
            if any(cash_owners.get(identity) != row['owner_id'] for identity in configured_cash_positions(payload)):
                raise ValueError('Financial cash account owner differs')
            if 'expense_budget' in payload:
                from pam.accounts.monthly_expenses import validate_evidence_rows
                budget=payload['expense_budget']
                ids={e for item in budget['items'] for e in item['expense_event_ids']}
                ids.update(item['calibration_event_id'] for item in budget['items'] if item['calibration_event_id'])
                evidence=[events[i] for i in ids]
                if any(e['owner_id']!=row['owner_id'] or e['published_generation']>row['published_generation'] for e in evidence):
                    raise ValueError('Financial evidence owner or generation differs')
                validate_evidence_rows(budget,date.fromisoformat(row['as_of_date']),evidence,confirmations_by_owner.get(row['owner_id'],set()))
        for identity, event in events.items():
            row = states_by_generation.get((event['owner_id'], event['published_generation']))
            matches = row and row['idempotency_key'] == 'payment_' + digest(identity)
            key = event.get('deduplication_key')
            if not key and not matches:
                continue
            if not key or not matches or row['previous_revision_id'] is None or not re.fullmatch(
                    r'payment:[0-9a-f]{64}', event['idempotency_key']):
                raise ValueError('Payment financial revision closure differs')
            payload = json.loads(row['payload'])
            previous = json.loads(states[row['previous_revision_id']]['payload'])
            _validate_payment(event, identity, payload, previous, row['previous_revision_id'], cash_positions)
        for owner in {r['owner_id'] for r in states.values()}:
            chain=sorted((r for r in states.values() if r['owner_id']==owner),key=lambda r:r['published_generation'])
            if chain[0]['previous_revision_id'] is not None:
                raise ValueError('Financial state chain has no root')
            for i, (previous, row) in enumerate(zip(chain, chain[1:])):
                if (row['previous_revision_id'] != previous['id']
                        or previous['published_generation'] >= row['published_generation']):
                    raise ValueError('Financial state chain is disconnected')
                if row['as_of_date'] < previous['as_of_date']:
                    day = recorded_beijing_day(datetime.fromisoformat(row['created_at']))
                    floor = next((date.fromisoformat(chain[j]['as_of_date']) for j in range(i, -1, -1)
                                  if chain[j]['as_of_date'] <= day.isoformat()), None)
                    if not valid_revision_date(date.fromisoformat(previous['as_of_date']), date.fromisoformat(row['as_of_date']), day, floor):
                        raise ValueError('Financial state correction precedes its effective predecessor')
        for capture in records('calculation_inputcapture'):
            manifest=json.loads(capture['manifest'])
            if manifest.get('financial_state_policy')!=POLICY:
                if 'financial_state' in manifest:
                    raise ValueError('Financial state policy missing')
                continue
            from pam.calculation.liabilities import COVERAGE_POLICY
            if manifest.get('coverage_evidence_policy') == COVERAGE_POLICY:
                eligible_bonds = (c for c in confirmations if c['module'] == 'bond' and c['owner_id'] == capture['owner_id']
                    and c['as_of_date'] <= capture['valuation_date'] and c['published_generation'] <= capture['generation']
                    and datetime.fromisoformat(c['confirmed_at']) <= datetime.fromisoformat(capture['valuation_at']))
                bond = max(eligible_bonds, key=lambda c: c['published_generation'], default=None)
                expected_bonds = [] if bond is None else [dict(id=str(UUID(bond['id'])), module='bond',
                    as_of_date=bond['as_of_date'], content_hash=bond['content_hash'], generation=bond['published_generation'])]
                if [c for c in manifest['confirmations'] if c['module'] == 'bond'] != expected_bonds:
                    raise ValueError('Dated bond confirmation differs')
            eligible=[row for row in states.values() if row['owner_id']==capture['owner_id']
                and row['as_of_date']<=capture['valuation_date']
                and datetime.fromisoformat(row['created_at'])<=datetime.fromisoformat(capture['valuation_at'])
                and row['published_generation']<=capture['generation']]
            selected=max(eligible,key=lambda r:r['published_generation']) if eligible else None
            expected=None if selected is None else dict(id=str(UUID(selected['id'])),
                payload=json.loads(selected['payload']),content_hash=selected['content_hash'])
            from pam.accounts.financial_state import coupon_receipts
            revisions={r['revision_id']:r for r in records('accounts_bondholdingrevision')}
            holdings={r['id']:r for r in records('accounts_bondholding')}
            instruments={r['id']:r for r in records('accounts_bondinstrument')}
            def code(identity):
                row=revisions.get(UUID(identity).hex)
                if row is None:return None
                holding=holdings[row['holding_id']]
                if holding['owner_id']!=capture['owner_id']:return None
                return instruments[holding['instrument_id']]['bond_code']
            expected_receipts=coupon_receipts(manifest.get('cashflow',{}).get('events',[]),date.fromisoformat(capture['valuation_date']),code)
            if manifest.get('settled_bond_coupons',[])!=expected_receipts:raise ValueError('Settled coupon capture differs')
            if manifest.get('financial_state')!=expected:
                raise ValueError('Financial capture selection differs')
            refs=json.loads(capture['context_manifest'])['account_revision_refs']
            found=[r['$ref']['id'] for r in refs if r['$ref']['entity_type']=='financial_state_revision']
            if found!=([expected['id']] if expected else []):
                raise ValueError('Financial context differs')
    except (KeyError,TypeError,ValueError) as exc:
        raise RestoreInvalid('PERSONAL financial state closure differs.') from exc


def _validate_payment(event, identity, payload, previous, previous_id, cash_positions):
    from pam.accounts.monthly_expenses import recurring_budget, settle_fixed_expense
    from pam.accounts.cashflow_settlement import _repay
    from pam.accounts.errors import ConfirmationError

    scope, obligation, *period = event['deduplication_key'].split(':')
    day = date.fromisoformat(event['as_of_date'])
    previous['as_of'] = max(previous['as_of'], event['as_of_date'])
    revision = event.get('cash_position_revision_id')
    if scope == 'salary':
        if cash_positions.get(revision) != previous.get('salary_cash_position_id'):
            raise ValueError('Salary cash binding differs')
        previous.update(salary_in_balance=True, salary_balance_month=obligation)
    elif scope == 'fixed':
        budget = recurring_budget(previous['expense_budget'])
        item = next((item for item in budget['items'] if item['id'] == obligation), None)
        if item is None or item.get('cash_position_id') and revision is None:
            raise ValueError('Fixed expense cash binding differs')
        if len(period) == 2 and period[1] != UUID(previous_id).hex:
            raise ValueError('Partial expense payment base differs')
        try:
            settle_fixed_expense(budget, item, day, identity, settled=len(period) == 1)
        except ConfirmationError as exc:
            raise ValueError('Fixed expense settlement differs') from exc
        previous['expense_budget'] = budget
    else:
        debts = {debt['id']: debt for debt in previous['liabilities']}
        updated = {debt['id']: debt for debt in payload['liabilities']}[obligation]
        debt = debts[obligation]
        if debt.get('cash_position_id') and revision is None:
            raise ValueError('Liability cash binding differs')
        principal = (None if debt['principal_minor'] is None else debt['principal_minor'] - updated['principal_minor'])
        if principal is not None and not 0 <= principal <= event['amount_minor']:
            raise ValueError('Liability principal payment differs')
        try:
            _repay(debt, int(period[0]), event['amount_minor'], principal)
        except ConfirmationError as exc:
            raise ValueError('Liability installment differs') from exc
    if normalize_financial_state(previous) != payload:
        raise ValueError('Payment financial state effect differs')
