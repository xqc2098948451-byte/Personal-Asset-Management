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
            if manifest.get('financial_state')!=expected:
                raise ValueError('Financial capture selection differs')
            refs=json.loads(capture['context_manifest'])['account_revision_refs']
            found=[r['$ref']['id'] for r in refs if r['$ref']['entity_type']=='financial_state_revision']
            if found!=([expected['id']] if expected else []):
                raise ValueError('Financial context differs')
    except (KeyError,TypeError,ValueError) as exc:
        raise RestoreInvalid('PERSONAL financial state closure differs.') from exc
