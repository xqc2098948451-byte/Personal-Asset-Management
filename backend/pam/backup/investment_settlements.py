"""Validate investment receipts against archive-local facts, never live ORM."""
from uuid import UUID

from pam.accounts.errors import ConfirmationError
from pam.accounts.investment_settlement import CASH_KINDS, KINDS, TRADE_COMPANION_KEY_PREFIXES, settlement_effect
from .restore import RestoreInvalid


def _rows(tables, table):
    value = tables.get(table)
    return [dict(zip(value['columns'], row, strict=True)) for row in value['rows']] if value else []


def validate_investment_settlements(tables):
    try:
        cash = {row['id']: row for row in _rows(tables, 'accounts_cashflowevent')}
        confirmations = {row['id']: row for row in _rows(tables, 'accounts_accountconfirmation')}
        positions = {row['id']: row for row in _rows(tables, 'accounts_cashposition')}
        cash_revisions = {row['revision_id']: row for row in _rows(tables, 'accounts_cashpositionrevision')}
        owners = {}
        histories = {}
        archive_children = {}
        for prefix in ('accounts_holding', 'accounts_bondholding'):
            owners[prefix] = {row['id']: row for row in _rows(tables, prefix)}
            histories[prefix] = {row['revision_id']: row for row in _rows(tables, prefix + 'revision')}
            archive_children[prefix] = {row['previous_revision_id']: row for row in histories[prefix].values()
                if row['operation'] == 'ARCHIVE'}
        seen, companions, trades = set(), set(), {}
        for receipt in _rows(tables, 'accounts_investmentsettlement'):
            event = cash[receipt['cash_event_id']]
            confirmation = confirmations[receipt['confirmation_id']]
            if receipt['kind'] in ('SELL', 'BUY'):
                trades[str(UUID(confirmation['id']))] = confirmation
            bond = receipt['bond_revision_id'] is not None
            if bond == (receipt['fund_revision_id'] is not None):
                raise ValueError('Exactly one typed holding revision required')
            prefix = 'accounts_bondholding' if bond else 'accounts_holding'
            parents, revisions = owners[prefix], histories[prefix]
            revision_id = receipt['bond_revision_id'] if bond else receipt['fund_revision_id']
            revision = revisions[revision_id]
            if (event['id'] in seen or receipt['kind'] not in KINDS
                    or event['owner_id'] != receipt['owner_id'] or confirmation['owner_id'] != receipt['owner_id']
                    or parents[revision['holding_id']]['owner_id'] != receipt['owner_id']
                    or revision['confirmation_id'] != confirmation['id']
                    or event['actual_revision_id'] != revision_id or event['amount_minor'] != receipt['amount_minor']
                    or event['as_of_date'] != confirmation['as_of_date']
                    or event['published_generation'] != confirmation['published_generation']
                    or event['kind'] != CASH_KINDS[KINDS.index(receipt['kind'])]
                    or receipt['kind'] in ('COUPON', 'REDEMPTION') and not bond):
                raise ValueError('Investment receipt relation closure differs')
            seen.add(event['id'])
            def fact(row):
                return dict(quantity=row['face_amount_minor'] if bond else row['units_scaled'], cost=row['total_cost_minor'])
            previous = revisions[revision['previous_revision_id']] if revision['previous_revision_id'] else None
            if previous and previous['holding_id'] != revision['holding_id']:
                raise ValueError('Investment previous holding differs')
            effect = settlement_effect(fact(previous) if previous else None, fact(revision), receipt['kind'], receipt['amount_minor'])
            if any(receipt[key] != effect[key] for key in ('quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')):
                raise ValueError('Investment receipt financial effect differs')
            destination = receipt.get('cash_position_revision_id')
            if destination:
                credited = cash_revisions[destination]
                opening = cash_revisions[credited['previous_revision_id']]
                position = positions[credited['position_id']]
                owner = receipt['owner_id']
                generation = confirmation['published_generation']
                confirmation_uuid = str(UUID(confirmation['id']))
                full_close = receipt['kind'] == 'SELL' and fact(revision)['quantity'] == 0
                cash_label = 'buy-cash:' if receipt['kind'] == 'BUY' else 'close-cash:' if full_close else 'reduce-cash:'
                companion_rows = [(confirmations[credited['confirmation_id']], 'cash', 'MANUAL_CONFIRMATION_V1', cash_label, generation + 1)]
                if full_close:
                    archived = archive_children[prefix][revision_id]
                    if (archived['holding_id'] != revision['holding_id'] or fact(archived) != fact(revision)
                            or parents[revision['holding_id']]['archived_at'] != archived['created_at']):
                        raise ValueError('Full close holding archive differs')
                    companion_rows.append((confirmations[archived['confirmation_id']], confirmation['module'],
                        'HOLDING_ARCHIVE_V1', 'close-archive:', generation + 2))
                if (receipt['kind'] not in ('BUY', 'SELL') or receipt['kind'] == 'SELL' and revision['operation'] != 'REVISE'
                        or credited['operation'] != 'REVISE' or opening['operation'] == 'ARCHIVE'
                        or position['owner_id'] != owner or opening['position_id'] != position['id']
                        or credited['cash_kind'] == 'FIXED_EXPENSE'
                        or credited['amount_minor'] - opening['amount_minor'] != effect['cash_delta_minor']
                        or any(credited[field] != opening[field] for field in ('cash_kind', 'currency', 'storage_label',
                            'planned_use', 'intended_asset_class', 'intended_equity_bucket'))):
                    raise ValueError('Sale cash destination and holding closure differs')
                for companion, module, purpose, label, version in companion_rows:
                    if (companion['id'] in companions or companion['owner_id'] != owner or companion['module'] != module
                            or companion['purpose'] != purpose or companion['published_generation'] != version
                            or companion['as_of_date'] != confirmation['as_of_date']
                            or companion['confirmed_at'] != confirmation['confirmed_at']
                            or companion['request_hash'] != confirmation['request_hash']
                            or companion['idempotency_key'] != label + confirmation_uuid):
                        raise ValueError('Sale confirmation binding differs')
                    companions.add(companion['id'])
        if 'cash_position_revision_id' in tables.get('accounts_investmentsettlement', {}).get('columns', []):
            expected = set()
            for row in confirmations.values():
                key = row['idempotency_key']
                trade = trades.get(key.partition(':')[2]) if key.startswith(TRADE_COMPANION_KEY_PREFIXES) else None
                # Older user keys could use these prefixes. A companion is bound
                # to the actual sale request and transaction timestamp.
                if trade and all(row[field] == trade[field] for field in ('owner_id', 'confirmed_at', 'request_hash')):
                    expected.add(row['id'])
            if companions != expected:
                raise ValueError('Sale companion is missing its settlement receipt')
        if seen != {row['id'] for row in cash.values() if row['kind'] in CASH_KINDS}:
            raise ValueError('Investment cash event lacks unique settlement receipt')
    except (KeyError, ValueError, TypeError, ConfirmationError) as exc:
        raise RestoreInvalid('PERSONAL investment settlement closure differs.') from exc
