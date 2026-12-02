"""Archive-local UDR-015 logical references; never query runtime model managers."""
from collections import defaultdict
from datetime import date, datetime, timezone
import json
from types import SimpleNamespace
from uuid import UUID

from django.core.exceptions import ValidationError

from .restore import RestoreInvalid

POLICY = 'UDR015_CALCULATION_CLOSURE_V1'


def _records(tables, table):
    from . import split_contract as personal
    if tables is None or table not in tables:
        return []
    return [dict(zip(personal.table_columns(tables, table), row, strict=True))
            for row in tables[table]['rows']]


def _utc(value):
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _captures(tables):
    for row in _records(tables, 'calculation_inputcapture'):
        yield row, json.loads(row['manifest']), json.loads(row['context_manifest'])


def yield_capture_ids(tables):
    """Every retained immutable PERSONAL capture keeps its exact public bundle."""
    try:
        return {UUID(leaf['identity']).hex for _, manifest, _ in _captures(tables)
                for leaf in manifest.get('market', ()) if leaf['model'] == 'yield_benchmark_snapshot'}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise RestoreInvalid('PERSONAL yield capture closure is invalid.') from exc


def validate_yield_closure(objects, tables):
    from pam.calculation.inputs import row_data
    from . import split_contract as personal
    for capture, manifest, context in _captures(tables):
        leaves = [leaf for leaf in manifest.get('market', ()) if leaf['model'] == 'yield_benchmark_snapshot']
        refs = [ref['$ref'] for ref in context.get('market_observation_refs', ())
                if ref['$ref']['entity_type'] == 'yield_benchmark_observation']
        if leaves and manifest.get('calculation_closure_policy') != POLICY:
            raise ValueError('Yield capture lacks calculation closure policy')
        if sorted((ref['id'], ref['version']) for ref in refs) != sorted((leaf['identity'], 1) for leaf in leaves):
            raise ValueError('Yield context references differ')
        if len(leaves) > 1:
            raise ValueError('A capture cannot select multiple benchmark bundles')
        for leaf in leaves:
            row = objects.get(UUID(leaf['identity']).hex)
            if row is None or row.business_date > date.fromisoformat(capture['valuation_date']) or row.captured_at > _utc(capture['valuation_at']):
                raise ValueError('Yield capture dependency missing or after valuation')
            data = row_data(row)
            if data != leaf['data'] or personal.digest(data) != leaf['leaf_hash']:
                raise ValueError('Yield capture frozen data differs')


def validate_personal_closure(tables):
    """Reconcile personal event facts, frozen vectors, context refs and compact cash.

    CashflowEvent.clean sees only cached archive relations. It must never lazily
    resolve an absent simulation, plan or plan revision against the live DB.
    """
    from pam.accounts.cashflow import SCHEMA, pending_actual_changes, project_cashflow, serialize_event
    from pam.accounts.cashflow_models import CashflowEvent
    from pam.calculation.assessment import packed
    from pam.calculation.cashflow_archive import ARCHIVED_CASH_POLICY, archive_cash_ancestry, archive_revision
    from . import split_contract as personal
    try:
        rows = _records(tables, 'accounts_cashflowevent')
        owners = {row['id'] for row in _records(tables, 'auth_user')}
        plans = {row['id']: row for row in _records(tables, 'accounts_dcaplan')}
        plan_revisions = {row['revision_id']: row for row in _records(tables, 'accounts_dcaplanrevision')}
        confirmations = {row['id']: row for row in _records(tables, 'accounts_accountconfirmation')}
        cash_positions = {row['id']: row for row in _records(tables, 'accounts_cashposition')}
        cash_revisions = {row['revision_id']: row for row in _records(tables, 'accounts_cashpositionrevision')}
        payment_keys, payment_revisions = set(), set()
        events = {}
        state_rows = _records(tables, 'core_systemstate')
        maximum_generation = state_rows[0]['data_generation'] if len(state_rows) == 1 else -1
        for row in rows:
            values = {field.attname: (date.fromisoformat(row[field.column]) if field.column == 'as_of_date'
                else _utc(row[field.column]) if field.column == 'created_at'
                else field.to_python(row[field.column])) for field in CashflowEvent._meta.local_fields if field.column in row}
            obj = CashflowEvent(**values)
            if row['id'] in events or row['owner_id'] not in owners or obj.published_generation > maximum_generation:
                raise ValueError('Cashflow event owner or identity is missing')
            events[row['id']] = obj
        from pam.core.audit import AuditChange
        for audit in _records(tables, 'core_coreaudit'):
            payload = json.loads(audit['payload'])
            refs = [payload.get(key) for key in ('entity', 'old_revision', 'new_revision')]
            refs = [ref for ref in refs if ref and ref.get('entity_type') in ('cashflow_event', 'cashflow_event_revision')]
            if not refs:
                continue
            entry = AuditChange.from_json(audit['payload'])
            if entry.content_hash != audit['content_hash']:
                raise ValueError('Cashflow audit hash differs')
            for ref in refs:
                obj = events.get(UUID(ref['id']).hex)
                if obj is None or obj.owner_id != audit['actor_id']:
                    raise ValueError('Cashflow audit event reference closure missing')
        by_owner = defaultdict(list)
        for row in rows:
            obj = events[row['id']]
            if obj.deduplication_key is not None:
                key = (obj.owner_id, obj.deduplication_key)
                if key in payment_keys:
                    raise ValueError('Duplicate owner payment identity')
                payment_keys.add(key)
            if obj.cash_position_revision_id:
                identity = obj.cash_position_revision_id.hex
                if identity in payment_revisions:
                    raise ValueError('Cash revision already used by another payment')
                payment_revisions.add(identity)
                revision = cash_revisions[identity]
                previous = cash_revisions[revision['previous_revision_id']]
                confirmation = confirmations[revision['confirmation_id']]
                cash = SimpleNamespace(**revision, position=SimpleNamespace(**cash_positions[revision['position_id']]),
                    previous_revision=SimpleNamespace(**previous),
                    confirmation=SimpleNamespace(**{**confirmation, 'as_of_date': date.fromisoformat(confirmation['as_of_date']),
                        'confirmed_at': _utc(confirmation['confirmed_at'])}))
                CashflowEvent._meta.get_field('cash_position_revision').set_cached_value(obj, cash)
            if obj.simulation_id:
                simulation = events.get(obj.simulation_id.hex)
                if simulation is None or simulation.published_generation >= obj.published_generation:
                    raise ValueError('Cashflow simulation closure missing')
                CashflowEvent._meta.get_field('simulation').set_cached_value(obj, simulation)
            if bool(obj.plan_id) != bool(obj.plan_revision_id):
                raise ValueError('Cashflow plan revision closure differs')
            if obj.plan_id:
                plan, revision = plans.get(obj.plan_id.hex), plan_revisions.get(obj.plan_revision_id.hex)
                if plan is None or revision is None:
                    raise ValueError('Cashflow plan closure missing')
                CashflowEvent._meta.get_field('plan').set_cached_value(obj, SimpleNamespace(owner_id=plan['owner_id']))
                CashflowEvent._meta.get_field('plan_revision').set_cached_value(obj, SimpleNamespace(plan_id=UUID(revision['plan_id'])))
                if obj.kind=='SIMULATED_INVESTMENT':
                    from pam.accounts.dca_schedule import source_dates
                    sources=source_dates(obj.label,obj.amount_minor)
                    for source_id,source_day,amount in sources or ():
                        source=plan_revisions.get(UUID(source_id).hex)
                        if (source is None or source['plan_id']!=row['plan_id'] or not source['active']
                                or source['amount_minor']!=amount or source['as_of_date']>source_day
                                or source['effective_date']>source_day
                                or confirmations.get(source['confirmation_id'],{}).get('published_generation',maximum_generation)>=obj.published_generation):
                            raise ValueError('DCA original natural date/revision amount differs')

            obj.clean()
            by_owner[obj.owner_id].append(obj)
        if payment_revisions.intersection(row.get('cash_position_revision_id')
                for row in _records(tables, 'accounts_investmentsettlement')):
            raise ValueError('Cash revision already used by an investment settlement')
        for owner, values in by_owner.items():
            ordered = sorted(values, key=lambda obj: obj.published_generation)
            project_cashflow({'schema_version': SCHEMA, 'events': [serialize_event(obj) for obj in ordered]}, date.max)
        revisions, typed_revisions, holding_maps = {}, {}, {}
        archive_roots = defaultdict(list)
        for kind, table, parent in (('holding_revision', 'accounts_holdingrevision', 'accounts_holding'),
                ('bond_holding_revision', 'accounts_bondholdingrevision', 'accounts_bondholding')):
            typed_revisions[kind] = {}
            parents = holding_maps[kind] = {row['id']: row for row in _records(tables, parent)}
            for row in _records(tables, table):
                identity = row['revision_id']
                typed_revisions[kind][identity] = row
                holding = parents.get(row['holding_id'], {})
                owner_id = holding.get('owner_id')
                revisions[identity] = (row, owner_id)
                if row.get('operation') == 'ARCHIVE' and holding.get('archived_at') is not None:
                    archive_roots[owner_id].append((kind, identity))
        for obj in events.values():
            if obj.actual_revision_id:
                actual, owner = revisions.get(obj.actual_revision_id.hex, ({}, None))
                if owner != obj.owner_id or actual.get('as_of_date', '') > obj.as_of_date.isoformat():
                    raise ValueError('Cashflow actual revision closure differs')
        holdings, holding_revisions = holding_maps['holding_revision'], typed_revisions['holding_revision']

        def lookup_archive_revision(kind, identity):
            row = typed_revisions[kind].get(UUID(identity).hex)
            if row is None:
                return None
            holding = holding_maps[kind][row['holding_id']]
            if holding.get('archived_at') is None:
                return None
            return archive_revision(kind, row, holding, confirmations[row['confirmation_id']])

        projections, bound_captures = {}, {}
        for capture, manifest, context in _captures(tables):
            if manifest.get('calculation_closure_policy') != POLICY:
                if any(key in manifest for key in ('cashflow', 'cashflow_actual_revisions', 'cashflow_pending_actual_changes')):
                    raise ValueError('Cashflow capture lacks calculation closure policy')
                continue
            if 'accounts_cashflowevent' not in tables:
                raise ValueError('Cashflow capture cannot use a historical schema without events')
            selected = sorted((obj for obj in by_owner[capture['owner_id']]
                if obj.as_of_date.isoformat() <= capture['valuation_date'] and obj.created_at <= _utc(capture['valuation_at'])
                and obj.published_generation <= capture['generation']), key=lambda obj: obj.published_generation)
            snapshot = {'schema_version': SCHEMA, 'events': [serialize_event(obj) for obj in selected]}
            if manifest.get('cashflow') != snapshot:
                raise ValueError('Cashflow frozen event vector differs')
            refs = [ref['$ref'] for ref in context.get('account_revision_refs', ())
                    if ref['$ref']['entity_type'] == 'cashflow_event_revision']
            evidence = snapshot['events']
            if 'cashflow_checkpoint' in manifest:
                from pam.calculation.closure_inputs import cashflow_evidence
                if not manifest['cashflow_checkpoint']:
                    raise ValueError('Cashflow checkpoint missing')
                evidence, _ = cashflow_evidence(snapshot, manifest['cashflow_checkpoint'],
                    project_cashflow(snapshot, date.fromisoformat(capture['valuation_date'])))
            if sorted((ref['id'], ref['version']) for ref in refs) != sorted((row['id'], 1) for row in evidence):
                raise ValueError('Cashflow event context references differ')
            wanted = {str(obj.actual_revision_id) for obj in selected if obj.actual_revision_id}
            represented = set()
            for account in manifest.get('accounts', ()):
                if account['reference']['entity_type'] not in ('holding_revision', 'bond_holding_revision'):
                    continue
                identity = UUID(account['reference']['id']).hex
                seen = set()
                for _ in range(1024):
                    row, owner = revisions.get(identity, ({}, None))
                    if not row or owner != capture['owner_id'] or identity in seen:
                        raise ValueError('Cashflow actual revision ancestry is incomplete')
                    seen.add(identity)
                    if str(UUID(identity)) in wanted:
                        represented.add(str(UUID(identity)))
                    identity = row['previous_revision_id']
                    if identity is None:
                        break
                else:
                    raise ValueError('Cashflow actual revision ancestry exceeds bound')
            # Reconstruct the same pure dependency graph as capture_inputs.
            # Matching fund/module and every revision's confirmation generation
            # come from archive facts, not the manifest's claimed pending list.
            pending_plans = {}
            for identity, plan in plans.items():
                holding = holdings.get(plan.get('holding_id'), {})
                if plan.get('owner_id', holding.get('owner_id')) != capture['owner_id']:
                    continue
                fund_id, module = plan.get('fund_id', holding.get('fund_id')), plan.get('module', holding.get('module'))
                if fund_id is not None and module is not None:
                    pending_plans[str(UUID(identity))] = dict(fund_id=str(UUID(fund_id)), module=module)

            archived_pending = []
            if manifest.get('liability_forecast_policy') == ARCHIVED_CASH_POLICY:
                def roots(actual_holdings, pending_funds):
                    for kind, identity in archive_roots[capture['owner_id']]:
                        holding_id = typed_revisions[kind][identity]['holding_id']
                        holding = holding_maps[kind][holding_id]
                        fund_id = holding.get('fund_id')
                        if ((kind, str(UUID(holding_id))) in actual_holdings or fund_id is not None
                                and (str(UUID(fund_id)), holding['module']) in pending_funds):
                            yield lookup_archive_revision(kind, identity)

                historical, archived_pending = archive_cash_ancestry(roots, lookup_archive_revision, snapshot,
                    pending_plans, represented, owner_id=capture['owner_id'],
                    valuation_date=date.fromisoformat(capture['valuation_date']), valuation_at=_utc(capture['valuation_at']),
                    generation=capture['generation'])
                represented.update(historical)
            if manifest.get('cashflow_actual_revisions') != sorted(represented):
                raise ValueError('Cashflow captured actual revision vector differs')

            def lookup_revision(identity):
                row = holding_revisions.get(UUID(identity).hex)
                if row is None:
                    return None
                holding = holdings.get(row['holding_id'], {})
                confirmation = confirmations.get(row['confirmation_id'], {})
                if (holding.get('owner_id') != capture['owner_id']
                        or confirmation.get('owner_id') != capture['owner_id']
                        or 'published_generation' not in confirmation):
                    raise ValueError('Cashflow pending revision confirmation closure differs')
                return dict(previous_revision_id=str(UUID(row['previous_revision_id'])) if row['previous_revision_id'] else None,
                    units_scaled=row['units_scaled'], total_cost_minor=row['total_cost_minor'],
                    published_generation=confirmation['published_generation'])

            pending_accounts = []
            for account in manifest.get('accounts', ()):
                if account['reference']['entity_type'] != 'holding_revision':
                    continue
                identity = UUID(account['reference']['id']).hex
                row = holding_revisions.get(identity)
                holding = holdings.get(row['holding_id'], {}) if row is not None else {}
                if row is None or holding.get('owner_id') != capture['owner_id']:
                    raise ValueError('Cashflow pending holding closure missing')
                pending_accounts.append(dict(reference=account['reference'],
                    entity=dict(fund_id=str(UUID(holding['fund_id'])), module=holding['module'])))
            pending_changes = pending_actual_changes(snapshot, pending_plans, [*pending_accounts, *archived_pending], lookup_revision)
            if manifest.get('cashflow_pending_actual_changes', []) != pending_changes:
                raise ValueError('Cashflow pending actual change vector differs')
            projection = project_cashflow(snapshot, date.fromisoformat(capture['valuation_date']))
            if set(projection['actual_revision_ids']) - represented:
                projection = {**projection, 'state': 'UNAVAILABLE',
                    'missing_reasons': [*projection['missing_reasons'], 'CASH_RECONCILIATION_NOT_CAPTURED']}
            if pending_changes:
                projection = {**projection, 'state': 'UNAVAILABLE',
                    'missing_reasons': [*projection['missing_reasons'], 'CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED']}
            projections[capture['id']] = packed(projection)
            bound_captures[capture['id']] = capture
        for run in _records(tables, 'calculation_valuationrun'):
            bound = bound_captures.get(run['capture_id'])
            if bound is not None or json.loads(run['input_manifest']).get('calculation_closure_policy') == POLICY:
                if bound is None or any(run[key] != bound[key] for key in ('owner_id', 'strategy_version_id',
                    'context_manifest', 'context_hash')) or any(run[key] != bound[other] for key, other in (
                        ('input_manifest', 'manifest'), ('input_hash', 'input_hash'), ('data_generation', 'generation'),
                        ('valuation_date', 'valuation_date'))) or _utc(run['valuation_at']) != _utc(bound['valuation_at']):
                    raise ValueError('Cashflow publication does not bind its exact capture')
            compact = json.loads(run['compact_manifest'])
            expected = projections.get(run['capture_id'], {})
            if compact.get('cashflow', {}) != expected:
                raise ValueError('Cashflow compact publication differs from captured facts')
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        raise RestoreInvalid('PERSONAL cashflow calculation closure differs.') from exc
