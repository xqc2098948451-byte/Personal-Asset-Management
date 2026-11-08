"""Archive-local personal revision and exact capture closure."""
import json
from datetime import date, datetime
from uuid import UUID

from pam.accounts.financial_state import normalize_financial_state, digest, POLICY
from .restore import RestoreInvalid


def validate_financial_state(tables):
    def records(table):
        data=tables.get(table,dict(columns=[],rows=[]))
        return [dict(zip(data['columns'],r,strict=True)) for r in data['rows']]
    try:
        import re
        previews={r['preview_id'] for r in records('accounts_accountconfirmation')}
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
        for row in states.values():
            payload=json.loads(row['payload'])
            if (row['owner_id'] not in owners or normalize_financial_state(payload)!=payload
                    or digest(payload)!=row['content_hash'] or payload['as_of']!=row['as_of_date']
                    or not 1<=row['published_generation']<=maximum):
                raise ValueError('Financial state differs')
            if row['previous_revision_id']:
                previous=states[row['previous_revision_id']]
                if (previous['owner_id']!=row['owner_id'] or previous['published_generation']>=row['published_generation']
                        or previous['as_of_date']>row['as_of_date']):
                    raise ValueError('Financial state chain differs')
        for owner in {r['owner_id'] for r in states.values()}:
            chain=sorted((r for r in states.values() if r['owner_id']==owner),key=lambda r:r['published_generation'])
            if chain[0]['previous_revision_id'] is not None or any(b['previous_revision_id']!=a['id'] for a,b in zip(chain,chain[1:])):
                raise ValueError('Financial state chain is disconnected or has multiple roots')
        for capture in records('calculation_inputcapture'):
            manifest=json.loads(capture['manifest'])
            if manifest.get('financial_state_policy')!=POLICY:
                if 'financial_state' in manifest:
                    raise ValueError('Financial state policy missing')
                continue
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
