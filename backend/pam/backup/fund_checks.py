"""Validate archived reconciliation records without reading the live database."""
from datetime import date, datetime, timezone
import json
from types import SimpleNamespace
from uuid import UUID

from django.core.exceptions import ValidationError

from .restore import RestoreInvalid


def validate_fund_checks(tables):
    from pam.accounts.reconciliation_models import FundCalculationCheck
    from .split_contract import table_columns

    def records(table):
        return [dict(zip(table_columns(tables, table), row, strict=True))
            for row in tables.get(table, {}).get('rows', [])]

    try:
        rows = records('accounts_fundcalculationcheck')
        historical = records('accounts_datedfundcheck')
        if not rows and not historical:
            return
        holdings = {r['id']: r for r in records('accounts_holding')}
        funds = {r['id']: r for r in records('accounts_fundinstrument')}
        revisions = {r['revision_id']: r for r in records('accounts_holdingrevision')}
        confirmations = {r['id']: r for r in records('accounts_accountconfirmation')}
        for row in historical:
            _validate_historical(row, holdings, funds, revisions, confirmations)
        seen = set()
        for row in rows:
            source = revisions[row['holding_revision_id']]
            holding = holdings[source['holding_id']]
            created_at = datetime.fromisoformat(source['created_at']).replace(tzinfo=timezone.utc)
            revision = SimpleNamespace(pk=UUID(source['revision_id']), as_of_date=date.fromisoformat(source['as_of_date']),
                units_scaled=source['units_scaled'], total_cost_minor=source['total_cost_minor'], created_at=created_at,
                previous_revision_id=UUID(source['previous_revision_id']) if source['previous_revision_id'] else None,
                confirmation=SimpleNamespace(period=confirmations[source['confirmation_id']]['period']),
                holding=SimpleNamespace(module=holding['module'], fund=SimpleNamespace(fund_code=funds[holding['fund_id']]['fund_code'])))
            if source['revision_id'] in seen:
                raise ValueError('Duplicate check')
            seen.add(source['revision_id'])
            obj = FundCalculationCheck(id=UUID(row['id']), payload=json.loads(row['payload']), payload_hash=row['payload_hash'],
                created_at=datetime.fromisoformat(row['created_at']).replace(tzinfo=timezone.utc))
            FundCalculationCheck._meta.get_field('holding_revision').set_cached_value(obj, revision)
            obj.clean()
    except (KeyError, TypeError, ValueError, AttributeError, ValidationError) as exc:
        raise RestoreInvalid('PERSONAL fund check binding or comparison differs.') from exc


def _validate_historical(row, holdings, funds, revisions, confirmations):
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.fund_reconciliation import actual_values, compare
    from pam.accounts.funds import digest, normalize_candidate, scaled, MONEY, UNITS

    payload = json.loads(row['payload'])
    try:
        candidate = normalize_candidate(payload['candidate'])
        change = candidate['changes'][0]
        check = payload['check']
        holding = holdings[row['holding_id']]
        anchor = revisions[row['anchor_revision_id']]
        baseline_id = check['baseline_revision_id']
        baseline = revisions[UUID(baseline_id).hex] if baseline_id else None
        request = dict(preview_id=str(UUID(row['preview_id'])), content_hash=row['content_hash'],
            base_revisions=payload['base_revisions'], base_generation=payload['base_generation'],
            owner=holding['owner_id'], purpose='MANUAL_CONFIRMATION_V1')
        actual = actual_values(SimpleNamespace(units_scaled=scaled(change['units'], UNITS),
            total_cost_minor=scaled(change['total_cost'], MONEY)), change['reported'])
        if (payload['schema_version'] != 1 or digest(payload) != row['payload_hash'] or candidate != payload['candidate']
                or 'fund_check_basis' not in candidate or digest(candidate) != row['content_hash']
                or digest(request) != row['request_hash'] or request['base_generation'] + 1 != row['published_generation']
                or anchor['holding_id'] != row['holding_id'] or str(UUID(row['holding_id'])) != change['holding_id']
                or request['base_revisions'][change['holding_id']]['holding_revision'] != str(UUID(row['anchor_revision_id']))
                or digest(dict(**check['date_basis'], prediction=check['prediction'])) != candidate['fund_check_basis']
                or check['date_basis']['latest_revision_id'] != str(UUID(row['anchor_revision_id']))
                or check['date_basis']['holding_id'] != change['holding_id'] or check['date_basis']['as_of_date'] != candidate['as_of']
                or check['date_basis']['baseline_revision_id'] != baseline_id or check['date_basis']['mode'] != check['mode']
                or check['mode'] != 'HISTORICAL' or candidate['as_of'] != row['as_of_date']
                or check['as_of_date'] != row['as_of_date'] or row['as_of_date'] >= anchor['as_of_date']
                or confirmations[anchor['confirmation_id']]['published_generation'] > request['base_generation']
                or baseline and (baseline['holding_id'] != row['holding_id'] or baseline['as_of_date'] >= row['as_of_date'])
                or check['module'] != holding['module'] or candidate['module'] != holding['module']
                or check['period'] != candidate['period'] or check['fund_code'] != funds[holding['fund_id']]['fund_code']
                or check['reported'] != change['reported'] or compare(check['prediction'], actual) != check['comparison']):
            raise ValueError('Historical check binding differs')
    except (ConfirmationError, ArithmeticError) as exc:
        raise ValueError('Invalid dated check') from exc
