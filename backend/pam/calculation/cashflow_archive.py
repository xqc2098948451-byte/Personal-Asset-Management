"""Shared cash dependency checks for archived holdings and offline restore."""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pam.core.references import UUID

ARCHIVED_CASH_POLICY = 'LIABILITY_FORECAST_RECONCILED_CASH_V2'


@dataclass(frozen=True)
class CashArchiveRevision:
    kind: str
    identity: str
    holding_id: str
    owner_id: int
    module: str
    fund_id: str | None
    operation: str
    day: date
    created_at: datetime
    archived_at: datetime | None
    generation: int
    previous: str | None
    confirmation_matches: bool


def _identity(value):
    return str(UUID(str(value))) if value is not None else None


def _day(value):
    return date.fromisoformat(value) if isinstance(value, str) else value


def _instant(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def archive_revision(kind, revision, holding, confirmation):
    """Bind immutable revision, holding, and signed confirmation for either database adapter."""
    module = holding['module'] if kind == 'holding_revision' else 'bond'
    operation = revision['operation']
    day = _day(revision['as_of_date'])
    created_at = _instant(revision['created_at'])
    matches = (
        revision['logical_entity_id'] == revision['holding_id'] == holding['id']
        and revision['confirmation_id'] == confirmation['id']
        and holding['owner_id'] == confirmation['owner_id'] and module == confirmation['module']
        and day == _day(confirmation['as_of_date']) and created_at == _instant(confirmation['confirmed_at'])
        and confirmation['purpose'] == ('HOLDING_ARCHIVE_V1' if operation == 'ARCHIVE' else 'MANUAL_CONFIRMATION_V1')
    )
    return CashArchiveRevision(kind, _identity(revision['revision_id']), _identity(holding['id']),
        holding['owner_id'], module, _identity(holding.get('fund_id')), operation, day, created_at,
        _instant(holding['archived_at']), confirmation['published_generation'],
        _identity(revision['previous_revision_id']), matches)


def archive_cash_ancestry(roots, lookup, snapshot, plans, represented, *, owner_id, valuation_date, valuation_at, generation):
    """Recover actual links and pending simulation checks from eligible archive chains."""
    events = snapshot['events']
    actuals = {event['actual_revision_id']: event for event in events
               if event['actual_revision_id'] and event['actual_revision_id'] not in represented}
    closed = {event['simulation_id'] for event in events if event['kind'] in ('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION')}
    pending_funds = {(plans[event['plan_id']]['fund_id'], plans[event['plan_id']]['module'])
                     for event in events if event['kind'] == 'SIMULATED_INVESTMENT'
                     and event['id'] not in closed and event['plan_id'] in plans}
    actual_holdings = set()
    for identity in actuals:
        for kind in ('holding_revision', 'bond_holding_revision'):
            row = lookup(kind, identity)
            if row is not None and row.archived_at is not None and row.owner_id == owner_id:
                actual_holdings.add((kind, row.holding_id))
    historical, pending_accounts = set(), []
    if not actual_holdings and not pending_funds:
        return historical, pending_accounts

    for root in roots(actual_holdings, pending_funds):
        if root.day > valuation_date or root.created_at > valuation_at or root.generation > generation:
            continue
        if root.operation != 'ARCHIVE' or root.archived_at != root.created_at or root.previous is None:
            raise ValueError('CASH_ARCHIVE_CONFIRMATION_MISMATCH')
        row, after = root, generation + 1
        for _ in range(1024):
            if (row is None or not row.confirmation_matches or row.holding_id != root.holding_id
                    or row.owner_id != owner_id or row.day > valuation_date or row.created_at > valuation_at
                    or not 0 < row.generation < after or row is not root and row.operation not in ('CREATE', 'REVISE')):
                raise ValueError('CASH_ARCHIVE_REVISION_ANCESTRY_MISMATCH')
            event = actuals.get(row.identity)
            if event is not None:
                event_day = _day(event['as_of_date'])
                if row is root or (event['kind'] == 'RECONCILE_INVESTMENT' and
                        (row.day > event_day or row.generation >= event['generation'])) or (
                        event['kind'] != 'RECONCILE_INVESTMENT' and
                        (row.day != event_day or row.generation != event['generation'])):
                    raise ValueError('CASH_ARCHIVE_EVENT_REVISION_MISMATCH')
                historical.add(row.identity)
            if row.previous is None:
                if row.operation != 'CREATE':
                    raise ValueError('CASH_ARCHIVE_REVISION_ANCESTRY_MISMATCH')
                break
            row, after = lookup(root.kind, row.previous), row.generation
        else:
            raise ValueError('CASHFLOW_RECONCILIATION_CHAIN_BOUND')
        if root.kind == 'holding_revision' and (root.fund_id, root.module) in pending_funds:
            pending_accounts.append(dict(reference=dict(entity_type=root.kind, id=root.identity),
                entity=dict(fund_id=root.fund_id, module=root.module)))
    return historical, pending_accounts
