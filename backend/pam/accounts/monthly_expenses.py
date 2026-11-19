"""One budget per confirmed Beijing month, with explicit cash-event evidence."""
from datetime import date
from calendar import monthrange
import re
from uuid import UUID

from .financial_state import integer

POLICY = 'CONFIRMED_MONTHLY_EXPENSES_V1'


def wire_budget(value):
    """Send out-of-safe-range integer cents as decimal text for browser JSON."""
    if isinstance(value,dict):
        return {k:wire_budget(v) for k,v in value.items()}
    if isinstance(value,list):
        return [wire_budget(v) for v in value]
    return str(value) if type(value) is int and abs(value)>2**53-1 else value


def validate_budget(value):
    if type(value) is not dict or set(value) != {'month','items'}:
        raise ValueError('Monthly expense budget required')
    month = value['month']
    if date.fromisoformat(month + '-01').isoformat()[:7] != month:
        raise ValueError('Invalid expense month')
    items = value['items']
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError('Bounded expense items required')
    ids, receipts = set(), set()
    for item in items:
        if type(item) is not dict or set(item) != {'id','name','amount_minor','expense_event_ids',
                'calibrated_paid_minor','calibration_event_id'}:
            raise ValueError('Expense fields differ')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', item['id']) or item['id'] in ids:
            raise ValueError('Unique item identity required')
        ids.add(item['id'])
        if not isinstance(item['name'],str) or not 1 <= len(item['name'].strip()) <= 80:
            raise ValueError('Expense name required')
        integer(item['calibrated_paid_minor'],integer(item['amount_minor']))
        if item['calibrated_paid_minor'] and not item['calibration_event_id']:
            raise ValueError('Calibrated deductions require a balance receipt')
        if item['calibration_event_id'] is not None and (not isinstance(item['calibration_event_id'],str)
                or str(UUID(item['calibration_event_id'])) != item['calibration_event_id']):
            raise ValueError('Invalid calibration reference')
        if not isinstance(item['expense_event_ids'],list) or len(item['expense_event_ids'])>100:
            raise ValueError('Bounded expense references required')
        for event in item['expense_event_ids']:
            if not isinstance(event,str) or str(UUID(event)) != event or event in receipts:
                raise ValueError('Expense receipt may be attributed only once')
            receipts.add(event)
    integer(sum(i['amount_minor'] for i in items))
    return value


def cash_budget(budget, day, legacy_items, events, balance_minor, remaining_dca_minor):
    month=day.isoformat()[:7]
    current=budget is not None and budget['month']==month
    lookup={e['id']:e for e in events if month+'-01' <= e['as_of_date'] <= day.isoformat()}
    items=[]
    for item in budget['items'] if current else legacy_items:
        paid=0
        if current:
            cutoff=0
            if item['calibration_event_id'] is not None:
                event=lookup.get(item['calibration_event_id'])
                if not event or event['kind'] not in ('BASELINE','BALANCE_CHECK'):
                    raise ValueError('Missing same-month balance evidence')
                paid=item['calibrated_paid_minor']
                cutoff=event['generation']
            for identity in item['expense_event_ids']:
                event=lookup.get(identity)
                if not event or event['kind']!='EXPENSE':
                    raise ValueError('Missing same-month expense receipt')
                if event['generation']>cutoff:
                    paid+=event['amount_minor']
        items.append(dict(name=item['name'],amount_minor=item['amount_minor'],
            remaining_minor=max(0,item['amount_minor']-paid)))
    total=sum(i['amount_minor'] for i in items) if current or items else None
    reserve=sum(i['remaining_minor'] for i in items) if total is not None else None
    available=None if None in (balance_minor,reserve,remaining_dca_minor) else balance_minor-reserve-remaining_dca_minor
    return dict(month=month,basis='CONFIRMED' if current else 'LEGACY_ESTIMATE' if items else 'UNKNOWN',
        items=items,total_minor=total,remaining_fixed_minor=reserve,remaining_dca_minor=remaining_dca_minor,
        balance_minor=balance_minor,available_minor=available)


def validate_evidence(owner_id, budget, as_of):
    from .models import CashflowEvent,AccountConfirmation
    ids={e for item in budget['items'] for e in item['expense_event_ids']}
    calibrations={item['calibration_event_id'] for item in budget['items'] if item['calibration_event_id']}
    rows=list(CashflowEvent.objects.filter(owner_id=owner_id,pk__in=ids|calibrations).values(
        'id','kind','as_of_date','amount_minor','published_generation','idempotency_key'))
    confirmation_keys={key for key in AccountConfirmation.objects.filter(owner_id=owner_id,module='cash',
        published_generation__in=[r['published_generation'] for r in rows if str(r['id']) in calibrations])
        .values_list('idempotency_key','published_generation','as_of_date')}
    validate_evidence_rows(budget,as_of,rows,{(key,gen,str(day)) for key,gen,day in confirmation_keys})


def validate_evidence_rows(budget,as_of,rows,confirmations):
    events=[dict(id=str(UUID(str(e['id']))),kind=e['kind'],as_of_date=str(e['as_of_date']),
        amount_minor=e['amount_minor'],generation=e['published_generation']) for e in rows]
    calibrations={i['calibration_event_id'] for i in budget['items'] if i['calibration_event_id']}
    if any(str(UUID(str(e['id']))) in calibrations and (not e['idempotency_key'].startswith('cal:')
            or (e['idempotency_key'],e['published_generation'],str(e['as_of_date'])) not in confirmations) for e in rows):
        raise ValueError('Account calibration required')
    start=date.fromisoformat(budget['month']+'-01')
    cutoff=min(as_of,start.replace(day=monthrange(start.year,start.month)[1]))
    if cutoff.isoformat()[:7]!=budget['month']:
        raise ValueError('Expense month exceeds financial date')
    cash_budget(budget,cutoff,[],events,None,None)
