"""Explicit synthetic trial dispatch. Imports never register or activate work."""
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import datetime, timedelta
from functools import wraps
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone

from pam.config.trial_profile import assert_trial_operation_allowed
from pam.core.transactions import read_generation, run_short_write
from pam.core.values import require_utc
from .models import JobAttempt, JobDefinition, JobRun
from .scheduler import (BatchResult, JobOutcome, SchedulerRuntime, _check_context,
                        _versions, commit_batch)

IMPLEMENTED_HANDLERS = frozenset(('fund-nav-refresh', 'valuation-risk-refresh'))
ALL_CONFIRMED_HANDLERS = IMPLEMENTED_HANDLERS | frozenset(('fund-universe-refresh', 'purchase-constraint-refresh', 'bond-quote-refresh', 'bond-contract-refresh'))
EXECUTION_PROMPT_POLICY = (('NORMAL', 'GREEN'), ('CONSTRAINED', 'YELLOW'), ('SUSPENDED', 'RED'))
_source_batch = ContextVar('trial_source_batch',default=None)


def _source_batch_identity(profile,context):
    return (profile.profile_sha256,context.ref.run_id,context.ref.attempt,context.token.owner,context.token.generation)


def source_batch_handler(profile,handler):
    """Native launcher opt-in: full seals per batch, live scope per operation."""
    @wraps(handler)
    def scoped(context):
        from pam.config.trial_sources import is_all_confirmed,SOURCE_JOB_KEYS
        if not is_all_confirmed(profile)or _source_batch.get()is not None:
            raise ValueError('Explicit nonnested confirmed source batch required.')
        check_job_scope(profile,context,'callback')
        run=JobRun.objects.select_related('definition').get(pk=context.ref.run_id)
        from pam.market import fund_product_summary_scope as product_scope
        extra={product_scope.JOB_KEY} if product_scope.enabled(profile) else set()
        from . import collection_scope
        if collection_scope.enabled(profile):extra|={'yield-curve-refresh'}
        from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope
        if fund_return_scope.enabled(profile):extra|={fund_return_scope.JOB_KEY}
        if dividend_live_scope.enabled(profile):extra|={dividend_live_scope.JOB_KEY}
        if dividend_return_scope.enabled(profile):extra|={dividend_return_scope.JOB_KEY}
        if dividend_fee_scope.enabled(profile):extra|={dividend_fee_scope.JOB_KEY}
        from pam.market import calendar_scope
        if calendar_scope.enabled(profile):extra|={calendar_scope.JOB_KEY}
        from pam.market import gold_scope
        if gold_scope.enabled(profile):extra|=set(gold_scope.JOB_KEYS)
        from . import weekly_fund_policy as weekly
        if weekly.enabled():extra.update(key for key, parent in weekly.EXTRA.items() if parent in extra)
        if run.definition.job_key not in SOURCE_JOB_KEYS | extra:raise ValueError('Source batch handler required.')
        token=_source_batch.set(_source_batch_identity(profile,context))
        try:result=handler(context)
        finally:_source_batch.reset(token)
        check_job_scope(profile,context,'publication')
        return result
    scoped._pam_source_batch=True
    return scoped


def _handler_keys(profile):
    from pam.config.trial_sources import is_all_confirmed
    keys=ALL_CONFIRMED_HANDLERS if is_all_confirmed(profile) else IMPLEMENTED_HANDLERS
    from pam.market import fund_product_summary_scope as product_scope
    return keys | {product_scope.JOB_KEY} if is_all_confirmed(profile) and product_scope.enabled(profile) else keys


def _plain(value):
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def _expected(profile):
    from . import collection_scope
    if collection_scope.enabled(profile):return collection_scope.expected_fields()
    from pam.config.trial_sources import is_all_confirmed
    amended = is_all_confirmed(profile)
    result = {}
    from pam.market import fund_product_summary_scope as product_scope
    for item in product_scope.effective_jobs(profile):
        from pam.market.fund_live_scope import effective_job,enabled as fund_live_enabled
        item=effective_job(profile,item)
        if item['key'] not in _handler_keys(profile) or item['handler'] != item['key']:
            raise ValueError('Trial handler is not implemented with its required proof provider.')
        if item['key'] in result:
            raise ValueError('Duplicate trial handler.')
        if type(item['config_version']) is not int or item['config_version'] < 2:
            if item['key'] != product_scope.JOB_KEY or not product_scope.enabled(profile):
                raise ValueError('Trial activation requires a version after disabled registration.')
        if item['key'] == product_scope.JOB_KEY:
            fields=product_scope.job_fields()
            result[item['key']]={key:value for key,value in fields.items() if key != 'enabled'}
            continue
        source = amended and item['key'] != 'valuation-risk-refresh'
        bindings = {'trial-runtime': 1, 'source-activation': 1} if source else {'trial-runtime': 1}
        live_nav=source and fund_live_enabled(profile)and item['key']=='fund-nav-refresh'
        if live_nav:bindings['fund-live-cny']=1
        if source and (item['interval_seconds'] != 3600 or item['max_attempts'] != 1
                       or item['config_version'] != (4 if live_nav else 3 if item['key'] == 'fund-nav-refresh' else 2)):
            raise ValueError('Exact confirmed-source cadence/version required.')
        if _plain(item['version_bindings']) != bindings:
            raise ValueError('Exact trial runtime version binding required.')
        result[item['key']] = dict(handler_key=item['handler'], config_version=item['config_version'],
            config=_plain(item['config']), version_bindings=_plain(item['version_bindings']),
            interval_seconds=item['interval_seconds'], max_attempts=item['max_attempts'],
            missed_policy='LATEST', misfire_grace_seconds=900 if source else 120)
    if set(result) != _handler_keys(profile):
        raise ValueError('Required trial handler is missing.')
    return result


def _database(profile):
    if connection.vendor == 'postgresql':
        from .postgresql_runtime import verify_trial_database

        return verify_trial_database(profile)
    if Path(connection.settings_dict['NAME']).absolute() != profile.db_path:
        raise ValueError('Trial database binding differs.')


def validate_trial_definitions(profile, *, require_enabled=True):
    _database(profile)
    from pam.config.trial_sources import is_all_confirmed
    if is_all_confirmed(profile):
        validate_confirmed_source_database(profile)
    elif getattr(profile, 'schema_version', 1) == 2:
        if connection.vendor == 'postgresql':
            raise ValueError('PostgreSQL trial requires the confirmed-source activation binding.')
        from pam.config.trial_v2 import validate_carry_database
        validate_carry_database(profile)
    expected = _expected(profile)
    enabled = set(JobDefinition.objects.filter(enabled=True).values_list('job_key', flat=True))
    active={key for key,fields in expected.items()if fields.get('enabled',True)}
    if enabled - active or (require_enabled and enabled != active):
        raise ValueError('Trial enabled job set differs.')
    for key, fields in expected.items():
        definition = JobDefinition.objects.filter(job_key=key).first()
        if definition is None or any(getattr(definition, field) != value for field, value in fields.items()):
            raise ValueError('Trial definition or configuration differs.')
        _versions(definition.version_bindings)


def configure_trial_jobs(profile, *, start_at, activate=False):
    """Operator-only, atomic exact registration; normal process startup never enables jobs."""
    if getattr(profile, 'schema_version', 1) == 2:
        raise ValueError('V2 cannot register or activate existing carried jobs.')
    require_utc(start_at)
    if type(activate) is not bool:
        raise ValueError('Explicit activation flag required.')
    assert_trial_operation_allowed(profile, operation='start')
    _database(profile)
    expected = _expected(profile)
    def configure():
        if JobDefinition.objects.filter(enabled=True).exclude(job_key__in=expected).exists():
            raise ValueError('Unexpected enabled job blocks trial registration.')
        rows = {}
        for key, fields in expected.items():
            _versions(fields['version_bindings'])
            row = JobDefinition.objects.filter(job_key=key).first()
            if row is None:
                disabled = dict(fields, config_version=fields['config_version'] - 1)
                row = JobDefinition.objects.create(job_key=key, start_at=start_at, enabled=False, **disabled)
            expected_version = fields['config_version'] if row.enabled else fields['config_version'] - 1
            if (row.start_at != start_at or row.config_version != expected_version
                    or any(getattr(row, f) != v for f, v in fields.items() if f != 'config_version')):
                raise ValueError('Existing trial definition differs; no silent reconfiguration.')
            if activate and not row.enabled:
                row.enabled = True
                row.config_version = fields['config_version']
                row.save(update_fields=['enabled', 'config_version'])
            rows[key] = row
        return rows
    return run_short_write(configure)


def check_job_scope(profile, context, operation):
    """Private-file checks precede, and never execute inside, short writer transactions."""
    if (_source_batch.get()is not None and operation in('callback','wire','publication')and
            _source_batch.get()==_source_batch_identity(profile,context)):
        _metric_progress_scope(profile,at=timezone.now())
    else:assert_trial_operation_allowed(profile, operation=operation)
    validate_trial_definitions(profile)
    run = JobRun.objects.select_related('definition').get(pk=context.ref.run_id)
    if run.definition.job_key not in _expected(profile):
        raise ValueError('Run is outside the admitted trial handler set.')
    if (context.config_version != run.definition.config_version or
            context.config != run.definition.config or context.version_bindings != run.definition.version_bindings):
        raise ValueError('Trial callback configuration differs.')
    from pam.config.trial_sources import is_all_confirmed
    from pam.market import fund_product_summary_scope as product_scope
    from . import collection_scope,collection_context
    if collection_scope.enabled(profile):
        from .collection_schedule import JOB_LANES,eligible,deadline
        collection_scope.recheck_config();collection_scope.require_live_setting()
        lane=JOB_LANES.get(run.definition.job_key);active=collection_context.current();now=timezone.now()
        if (active is None or active[:2]!=(lane,run.scheduled_slot)or run.status!='RUNNING'
                or not eligible(lane,run.scheduled_slot,now)or now>=active[2]):
            raise ValueError('Independent collection callback window expired.')
    elif run.definition.job_key == product_scope.JOB_KEY and product_scope.enabled(profile):
        product_scope.validate_job(run.definition)
        now=timezone.now();started=run.started_at
        if (run.status != 'RUNNING' or started is None or not run.scheduled_slot <= started <= run.scheduled_slot+timedelta(seconds=7200)
                or not started <= now <= min(started+timedelta(seconds=7200),run.scheduled_slot+timedelta(seconds=7200))):
            raise ValueError('Official product summary callback window expired.')
    elif is_all_confirmed(profile) and run.definition.job_key != 'valuation-risk-refresh':
        slot=run.scheduled_slot
        local=slot.astimezone(ZoneInfo('Asia/Shanghai'))
        now=timezone.now()
        # The scheduler's 900-second misfire grace admits the physical attempt.
        # A later job in the serial queue still has at most 900 seconds to
        # finish that same attempt, bounded by the next canonical slot. STOP,
        # lifetime, versions, fencing and source budgets are checked separately.
        started=run.started_at
        if (slot.minute or slot.second or slot.microsecond or not 8 <= local.hour <= 19
                or run.status != 'RUNNING' or started is None
                or not slot <= started <= slot+timedelta(seconds=900)
                or not started <= now <= min(started+timedelta(seconds=900),slot+timedelta(hours=1))):
            raise ValueError('Confirmed source callback exceeds its admitted hourly opportunity.')
    if run.definition.job_key == 'fund-nav-refresh' and not is_all_confirmed(profile):
        # Count physical attempts on their real local execution day, never on an
        # operator-supplied historical/future slot. The current attempt is included.
        now = timezone.now()
        day = now.astimezone(ZoneInfo('Asia/Shanghai')).replace(hour=0, minute=0, second=0, microsecond=0)
        attempts = JobAttempt.objects.filter(run__definition=run.definition,
            started_at__gte=day, started_at__lt=day + timedelta(days=1)).count()
        if attempts > profile.sources['nav_max_runs_per_local_day']:
            raise ValueError('Trial NAV daily attempt budget exhausted.')
    if connection.vendor == 'postgresql':
        from .scheduler import check_context_readonly
        check_context_readonly(context)
    else:
        run_short_write(lambda: _check_context(context))


def _configured_freshness(day, at, parameters, scope):
    """Use accepted dates and exact covered market rules, never NAV deadline guesses."""
    from pam.market.freshness import DataEvaluation
    from pam.market.trading_calendars import evaluate_calendar,get_calendar
    require_utc(at)
    today=at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    if day is None:return DataEvaluation('MISSING','NO_ACCEPTED_OBSERVATION',None)
    if day>today:return DataEvaluation('MISSING','FUTURE_INPUT_DATE',day)
    basis=parameters.get(f'freshness.{scope}.basis',{}).get('value')
    age=parameters.get(f'freshness.{scope}.max_age',{}).get('value')
    if basis=='DISCLOSURE_CADENCE':
        # There is currently no admitted concrete disclosure schedule provider.
        # Never infer T+n deadlines from an identifier or a recent HTTP capture.
        return DataEvaluation('STALE','CALENDAR_UNKNOWN',day)
    if basis not in ('CALENDAR_DAYS','TRADING_DAYS') or type(age)is not int or age<0:
        return DataEvaluation('MISSING','FRESHNESS_POLICY_MISSING',day)
    if basis=='TRADING_DAYS':
        identifier=parameters.get(f'freshness.{scope}.calendar',{}).get('value')
        if scope=='abc_quote' and identifier is None:
            identifier='abc_counter_bond'
        allowed={
            'abc_quote':frozenset({'abc_counter_bond'}),
            'equity_market':frozenset({'cn_sse','us_nyse','us_nasdaq'}),
            'gold_market':frozenset({'cn_sge'}),
        }
        calendar=get_calendar(identifier) if identifier in allowed.get(scope,()) else None
        if calendar is None:return DataEvaluation('STALE','CALENDAR_UNKNOWN',day)
        local_today=at.astimezone(ZoneInfo(calendar.timezone)).date()
        if day>local_today:return DataEvaluation('MISSING','FUTURE_INPUT_DATE',day)
        if not calendar.coverage_start<=day<=local_today<=calendar.coverage_end:
            return DataEvaluation('STALE','CALENDAR_UNKNOWN',day)
        if any(evaluate_calendar(calendar,day+timedelta(days=offset)).status=='UNKNOWN'
                for offset in range((local_today-day).days+1)):
            return DataEvaluation('STALE','CALENDAR_UNKNOWN',day)
        # TRADING_DAYS measures elapsed business-date labels. This policy has no
        # intraday disclosure cutoff and cannot stand in for DISCLOSURE_CADENCE.
        trading_age=sum(day<opened<=local_today for opened in calendar.trading_dates)
        fresh=trading_age<=age
        return DataEvaluation('FRESH'if fresh else'STALE',
            'WITHIN_CONFIGURED_AGE'if fresh else'TRADING_AGE_EXCEEDED',day)
    fresh=(today-day).days<=age
    return DataEvaluation('FRESH'if fresh else'STALE',
        'WITHIN_CONFIGURED_AGE'if fresh else'CALENDAR_AGE_EXCEEDED',day)


def accepted_input_config(profile, context, *, at):
    """Select admitted inputs and preserve explicit freshness dependencies."""
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.models import MarketSource, MarketState
    from pam.market.observations import select_latest
    from pam.strategy.service import current_activation,configuration
    from pam.market.freshness import DataEvaluation
    from pam.risk.rules import DataStatus,aggregate_data_status
    from pam.market.nav_disclosure_policy import NOT_ASSESSED, REASON
    require_utc(at)
    generation = read_generation()
    market_generation = MarketState.objects.values_list('data_generation', flat=True).get(pk=1)
    strategy = current_activation().strategy_version
    parameters=configuration(strategy)['parameters']
    freshness=[]
    ids, conflict = [], False
    from pam.market.fund_live_scope import effective_nav_codes,enabled as fund_live_enabled
    from pam.config.trial_sources import is_all_confirmed
    from .collection_scope import enabled as independent_collection_enabled
    needed_nav_codes = None
    nav_codes = effective_nav_codes(profile)
    nav_scope = {}
    if independent_collection_enabled(profile) and fund_live_enabled(profile):
        from pam.market.nav_collection_scope import active_nav_codes
        needed_nav_codes = active_nav_codes(owner_id=profile.synthetic_owner_id, at=at)
        nav_codes = [code for code in nav_codes if code in needed_nav_codes]
        nav_scope = {'active_nav_only': True}
    contracts = []
    for code in nav_codes:
        if is_all_confirmed(profile):
            from pam.market.fund_live_nav import resolve_live_nav_contract
            contract=resolve_live_nav_contract(code)
        else:
            contract = NAV_CONTRACTS[code]
        contracts.append(contract)
    if is_all_confirmed(profile):
        from pam.market.dividend_live_nav import new_codes, resolve_contract
        dividend_codes = needed_nav_codes
        if dividend_codes is None:
            from pam.accounts.models import Holding
            dividend_codes = set(Holding.objects.filter(owner_id=profile.synthetic_owner_id, module='equity',
                bucket='china_low_vol_dividend', archived_at=None).values_list('fund__fund_code', flat=True))
        contracts.extend(resolve_contract(code) for code in sorted(dividend_codes & set(new_codes())))
    from pam.market import gold_scope
    if gold_scope.enabled(profile):
        from pam.market.gold_nav import held_contracts, new_codes, resolve_contract
        if needed_nav_codes is None:
            contracts.extend(held_contracts(profile.synthetic_owner_id))
        else:
            contracts.extend(resolve_contract(code) for code in sorted(needed_nav_codes & set(new_codes())))
    for contract in contracts:
        source = MarketSource.objects.filter(identifier=contract.spec.identifier, version=contract.spec.version).first()
        if source is None:
            freshness.append(DataEvaluation('MISSING','NO_ACCEPTED_OBSERVATION',None))
            continue
        selection = select_latest(source.pk, contract.key)
        # Preserve all surviving conflicting identities so existing calculation
        # policy sees the contradiction; no last-fetch-wins selection.
        conflict |= selection.status == 'CONFLICT'
        ids.extend(row.pk for row in selection.rows)
        if not selection.rows:freshness.append(DataEvaluation('MISSING','NO_ACCEPTED_OBSERVATION',None))
        # Owner removed the unavailable per-fund deadline judgment. FRESH here
        # means eligible under the remaining checks, not proof of timely NAV
        # publication. Record the omission explicitly and retain actual dates.
        for row in selection.rows:
            if row.as_of_date>at.astimezone(ZoneInfo('Asia/Shanghai')).date():
                freshness.append(DataEvaluation('MISSING','FUTURE_INPUT_DATE',row.as_of_date))
            else:
                freshness.append(DataEvaluation('FRESH',REASON,row.as_of_date))
    if len(ids) > 1024:
        raise ValueError('Trial exact input bound exceeded.')
    bond_inputs={}
    from pam.calculation.inputs import account_inputs
    from datetime import date
    active_accounts = account_inputs(profile.synthetic_owner_id)
    for account in active_accounts:
        scope='cash'if account['reference']['entity_type']=='cash_position_revision'else'manual_holdings'
        freshness.append(_configured_freshness(date.fromisoformat(account['data']['as_of_date']),at,parameters,scope))
    if is_all_confirmed(profile):
        from pam.market.models import BondQuoteCurrent,BondQuoteSide
        from pam.market.bond_metric_store import current_metrics
        codes = {a['entity']['bond_code'] for a in active_accounts
                 if a['reference']['entity_type'] == 'bond_holding_revision'}
        quote_ids=tuple(BondQuoteCurrent.objects.filter(instrument_code__in=codes,source__identifier='SOURCE05',
            source__version='2',side='CLIENT_SELL',price_basis='DIRTY',currency='CNY',face_unit=100).values_list('quote_id',flat=True))
        derived=current_metrics(quote_ids)
        for quote in BondQuoteSide.objects.filter(pk__in=quote_ids).select_related('snapshot'):
            freshness.append(_configured_freshness(quote.snapshot.quote_date,at,parameters,'abc_quote'))
        bond_inputs=dict(bond_quote_ids=quote_ids,bond_metric_ids=tuple(r.pk for r in derived.values()),bond_metrics_enabled=True)
    if fund_live_enabled(profile):
        from pam.accounts.models import Holding
        from pam.market.models import PurchaseConstraintObservation
        from pam.market.fund_disclosure_store import current_events
        held=set(Holding.objects.filter(owner_id=profile.synthetic_owner_id,archived_at=None).values_list('fund__fund_code',flat=True))
        latest={}
        for r in PurchaseConstraintObservation.objects.filter(share_code__in=held,currency='CNY').order_by('created_at','snapshot_version'):
            latest[r.share_code]=r.pk
        disclosures=[r.pk for r in current_events(at=at)if any(e['share_code']in held for e in r.payload['events'])]
        bond_inputs.update(constraint_ids=tuple(latest[c]for c in sorted(latest)),fund_disclosure_ids=tuple(disclosures))
    if not freshness:
        freshness.append(DataEvaluation('MISSING', 'NO_ACCEPTED_OBSERVATION', None))
    state='CONFLICT'if conflict else aggregate_data_status(tuple(DataStatus(r.status)for r in freshness)).value
    reason='UNRESOLVED_CONFLICT'if conflict else next(r.reason for r in freshness if r.status==state)
    from pam.market.calculation_closure_scope import enabled as closure_enabled
    closure_inputs = {}
    if closure_enabled(profile):
        from pam.market.yield_models import YieldBenchmarkSnapshot
        benchmark = YieldBenchmarkSnapshot.objects.filter(business_date__lte=at.astimezone(ZoneInfo('Asia/Shanghai')).date(),
            captured_at__lte=at).order_by('-business_date', '-captured_at', '-id').values_list('id', flat=True).first()
        closure_inputs = dict(calculation_closure_enabled=True, yield_benchmark_id=benchmark, financial_state_enabled=True)
    return dict(owner_id=profile.synthetic_owner_id, strategy_version_id=strategy.pk,
        valuation_date=at.astimezone(ZoneInfo('Asia/Shanghai')).date(), valuation_at=at,
        observation_ids=tuple(sorted(set(ids), key=str)), data_status=state,data_status_reason=reason,
        nav_disclosure_policy=NOT_ASSESSED,
        execution_policy=EXECUTION_PROMPT_POLICY,
        expected_generation=generation, expected_market_generation=market_generation,
        **closure_inputs, **bond_inputs, **nav_scope)


def _same_inputs(owner_id, config):
    from pam.calculation.models import CurrentAssessment
    pointer = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=owner_id).first()
    if pointer is None:
        return False
    run = pointer.assessment.run
    manifest = json.loads(run.input_manifest)
    if manifest.get('execution_policy', []) != sorted(map(list, config.get('execution_policy', ()))):
        return False
    from pam.calculation.bonds.market_metrics import PORTFOLIO_POLICY
    if config.get('bond_metrics_enabled') and manifest.get('bond_portfolio_policy') != PORTFOLIO_POLICY:
        return False
    if config.get('financial_state_enabled'):
        from pam.accounts.monthly_expenses import POLICY as expense_policy
        if config.get('calculation_closure_enabled') and manifest.get('expense_budget_policy')!=expense_policy:
            return False
        from pam.calculation.bonds.presentation import POLICY as presentation_policy
        from pam.calculation.liabilities import POLICY as liability_forecast_policy
        # A code-policy change is not a market/account generation change. Do
        # not let a matching business token preserve a pre-policy output run.
        if (manifest.get('bond_presentation_policy') != presentation_policy or
                manifest.get('liability_forecast_policy') != liability_forecast_policy):
            return False
    from .collection_scope import enabled
    if enabled():
        from .collection_inputs import same
        return same(config)
    from pam.calculation.bonds.market_metrics import VERSION as bond_policy
    expected_policy=bond_policy if config.get('bond_metrics_enabled',False)else None
    from pam.calculation.closure_inputs import POLICY
    closure_policy = POLICY if config.get('calculation_closure_enabled') else None
    return (run.strategy_version_id == config['strategy_version_id']
        and run.data_generation == config['expected_generation']
        and run.valuation_date == config['valuation_date']
        and manifest['market_generation'] == config['expected_market_generation']
        and manifest['data_status'] == config['data_status']
        and manifest.get('data_status_reason') == config.get('data_status_reason')
        and manifest['selected_observation_ids'] == sorted(str(i) for i in config['observation_ids'])
        and manifest.get('bond_metric_policy_version')==expected_policy
        and manifest.get('calculation_closure_policy')==closure_policy
        and manifest.get('nav_disclosure_policy')==config.get('nav_disclosure_policy'))


def _metric_progress_scope(profile, *, at):
    """Cheap per-insert file/time boundary; complete release seals are batch checks."""
    from hashlib import sha256
    from pam.config.trial_profile import private_bytes, strict_json
    from pam.config.trial_lifecycle import validate_trial_lifetime
    require_utc(at)
    marker=profile.config_root/'STOP_REQUESTED'
    if marker.exists()or marker.is_symlink():raise ValueError('Trial STOP requested.')
    if sha256(private_bytes(profile.config_root/'trial-profile.json')).hexdigest()!=profile.profile_sha256:
        raise ValueError('Trial profile changed during operation.')
    from pam.market.fund_product_summary_scope import recheck_config
    recheck_config()
    validate_trial_lifetime(profile,strict_json(private_bytes(profile.config_root/'test-lifetime.json')),now=at)
    from pam.market.calculation_closure_scope import enabled as closure_enabled, require_live_setting
    if closure_enabled(profile):
        require_live_setting()


def trial_valuation_handler(profile, owners, *, clock=timezone.now):
    from .valuation_refresh import ValuationRefreshJob
    def handler(context):
        check_job_scope(profile, context, 'callback')
        from pam.config.trial_sources import is_all_confirmed
        if is_all_confirmed(profile):
            from pam.market.bond_metric_store import refresh_metrics
            from pam.market.evidence import BodyStore
            refresh_metrics(BodyStore(profile.data_root/'raw-bodies'),at=clock(),
                guard=lambda:check_job_scope(profile,context,'publication'),
                progress_guard=lambda:_metric_progress_scope(profile,at=clock()),
                write_guard=lambda:_check_context(context))
            from pam.market.calculation_closure_scope import enabled as closure_enabled
            if closure_enabled(profile):
                from django.contrib.auth import get_user_model
                from .cash_simulation import process_due_simulations
                process_due_simulations(get_user_model().objects.get(pk=profile.synthetic_owner_id), context,
                    at=clock(), guard=lambda:_metric_progress_scope(profile,at=clock()))
        config = accepted_input_config(profile, context, at=clock())
        if _same_inputs(profile.synthetic_owner_id, config):
            check_job_scope(profile, context, 'publication')
            commit_batch(context, 'trial-inputs-unchanged', {'reason':'NO_INPUT_GENERATION_CHANGE'},
                lambda: BatchResult(skipped=1))
            return JobOutcome(True, last_success_data_date=config['valuation_date'])
        from .collection_scope import enabled as independent_enabled
        if independent_enabled(profile):
            from .collection_inputs import token
            business_token=token(config)
        job = ValuationRefreshJob(owners, input_provider=lambda _: dict(config),
            scope_checker=lambda ctx, op: check_job_scope(profile, ctx, op))
        outcome=job(context)
        if independent_enabled(profile) and outcome.complete:
            from .collection_inputs import remember
            commit_batch(context,'collection-business-input-token',{'reason':'BUSINESS_INPUTS_CAPTURED'},
                lambda:(remember(profile.synthetic_owner_id,business_token),BatchResult())[1])
        return outcome
    return handler


def build_trial_handlers(profile):
    from pam.market.evidence import BodyStore
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.http import PublicHTTP
    from pam.market.registry import SourceRegistry
    from pam.market.retention import OwnerRegistry
    from .market_refresh import MarketRefreshJobs, MarketJobFailure
    assert_trial_operation_allowed(profile, operation='start')
    validate_trial_definitions(profile)
    body_root = profile.data_root / 'raw-bodies'
    if not body_root.is_dir() or body_root.is_symlink():
        raise ValueError('Pre-provisioned private trial body root required.')
    owners, store = OwnerRegistry(), BodyStore(body_root)
    from pam.config.trial_sources import is_all_confirmed
    if is_all_confirmed(profile):return _build_confirmed_handlers(profile,store,owners)
    specs = tuple({c.spec.identifier:c.spec for code, c in NAV_CONTRACTS.items()
                   if code in profile.sources['source01_codes']}.values())
    def nav(context):
        def check(ctx, operation):
            try:
                check_job_scope(profile, ctx, operation)
            except ValueError as exc:
                raise MarketJobFailure('TRIAL_SCOPE_REJECTED') from exc
        client = PublicHTTP(SourceRegistry(specs), max_attempts=1,
            request_guard=lambda: check(context, 'wire'))
        jobs = MarketRefreshJobs(store, owners, nav_client=client, scope_checker=check,
            nav_validation_mode='NORMAL_V2' if getattr(profile, 'schema_version', 1) == 2 else 'LEGACY_VALIDATION_V1',
            trial_profile_identity={key: getattr(profile, key) for key in
                ('profile_sha256', 'contract_sha256', 'scope_sha256', 'rc_manifest_sha256')}
                if getattr(profile, 'schema_version', 1) == 2 else None)
        return jobs.fund_nav(context)
    return {'fund-nav-refresh':nav, 'valuation-risk-refresh':trial_valuation_handler(profile, owners)}


class TrialSchedulerRuntime(SchedulerRuntime):
    def __init__(self, profile, **kwargs):
        self.profile = profile
        super().__init__(**kwargs)

    def _guard(self, operation):
        try:
            assert_trial_operation_allowed(self.profile, operation=operation)
            validate_trial_definitions(self.profile)
        except Exception:
            self._stop.set()
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)
            raise

    def prepare(self):
        self._guard('start')
        if set(self.handlers) != _handler_keys(self.profile):
            raise ValueError('Exact implemented trial handler set required.')
        return super().prepare()

    def _tick(self, definition_id):
        self._guard('tick')
        return super()._tick(definition_id)

    def _execute_pending(self, definition_id, *, startup=False):
        self._guard('retry')
        self._skip_source_calendar(definition_id)
        return super()._execute_pending(definition_id, startup=startup)


    def _skip_source_calendar(self, definition_id):
        from pam.config.trial_sources import is_all_confirmed,SOURCE_JOB_KEYS
        from .lease import assert_fence
        if not is_all_confirmed(self.profile):return
        def skip():
            assert_fence(self.token)
            job=JobDefinition.objects.get(pk=definition_id)
            if job.job_key not in SOURCE_JOB_KEYS:return
            if not job.enabled:raise ValueError('Source definition disabled before calendar selection.')
            _versions(job.version_bindings)
            now=timezone.now()
            pending=JobRun.objects.filter(definition=job,status='QUEUED',attempt=0,
                config_version=job.config_version,version_bindings=job.version_bindings,scheduled_slot__lte=now)
            for run in pending.order_by('scheduled_slot')[:100]:
                slot=run.scheduled_slot
                local=slot.astimezone(ZoneInfo('Asia/Shanghai'))
                outside=slot.minute or slot.second or slot.microsecond or not 8 <= local.hour <= 19
                if outside or now > slot+timedelta(seconds=900):
                    run.status='SKIPPED'
                    run.error_category='SKIPPED_CALENDAR' if outside else 'MISSED_SLOT'
                    run.finished_at=now
                    run.save(update_fields=['status','error_category','finished_at'])
            assert_fence(self.token)
        self.storage.write(lambda:run_short_write(skip,idempotent=True,max_attempts=3))


# Configuration preimages include mutable cursors; execution lineage pins only
# static identities so normal scheduling never invalidates its own admission.
_DEFINITION_FIELDS = ('id job_key handler_key enabled config_version config version_bindings start_at interval_seconds next_slot missed_policy misfire_grace_seconds max_attempts last_success_at last_success_data_date').split()
_STATIC_FIELDS = tuple(k for k in _DEFINITION_FIELDS if k not in {'next_slot','last_success_at','last_success_data_date'})


def snapshot_trial_definitions(*, static=False):
    fields = _STATIC_FIELDS if static else _DEFINITION_FIELDS
    values=[]
    for row in JobDefinition.objects.order_by('job_key'):
        value={k:getattr(row,k) for k in fields}
        for key in ('id','start_at','next_slot','last_success_at','last_success_data_date'):
            if key in value and value[key] is not None:
                value[key] = value[key].isoformat() if hasattr(value[key],'isoformat') else str(value[key])
        values.append(value)
    return values


def _validate_amendment(profile):
    from pam.config.trial_sources import source_amendment
    return source_amendment(profile)


def _activation_path(profile):
    return Path(profile.admission['records_root'])/'source-activation-execution.json'


def _write_activation(profile, value):
    import os
    from pam.config.trial_profile import private_bytes, strict_json
    from pam.config.trial_v2 import hash_json
    path=_activation_path(profile)
    if any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('Source activation receipt symlink rejected.')
    if path.exists():
        if hash_json(strict_json(private_bytes(path))) != hash_json(value):
            raise ValueError('Existing activation receipt differs.')
        return
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    raw=json.dumps(value,sort_keys=True,separators=(',',':')).encode()
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())


def register_confirmed_source_jobs(profile, *, registered_at):
    """Explicit operator staging, never invoked by process startup."""
    require_utc(registered_at)
    _validate_amendment(profile)
    assert_trial_operation_allowed(profile,operation='start')
    _database(profile)
    expected=_expected(profile)
    if set(expected)!=ALL_CONFIRMED_HANDLERS:raise ValueError('Confirmed-source profile required.')
    from .models import SystemSetting
    if SystemSetting.objects.filter(pk='source-activation').exists():
        validate_confirmed_source_database(profile)
        return
    _validate_predecessor_database(profile)
    def register():
        if JobRun.objects.filter(status__in=('RUNNING','QUEUED')).exists():
            raise ValueError('Drain active trial runs before source amendment.')
        if JobDefinition.objects.exclude(job_key__in=expected).exists():
            raise ValueError('Unexpected trial job definition.')
        for key in sorted(ALL_CONFIRMED_HANDLERS-IMPLEMENTED_HANDLERS):
            fields=dict(expected[key],config_version=1)
            row=JobDefinition.objects.filter(job_key=key).first()
            if row is None:
                JobDefinition.objects.create(job_key=key,enabled=False,start_at=registered_at,**fields)
            elif row.enabled or row.start_at!=registered_at or any(getattr(row,k)!=v for k,v in fields.items()):
                raise ValueError('Staged source definition differs.')
    return run_short_write(register)


def activate_confirmed_source_jobs(profile, *, activated_at, preimage):
    """One audited forward CAS; the original accepted month is never rewritten."""
    from pam.config.trial_v2 import hash_json
    from .models import SystemSetting
    require_utc(activated_at)
    _validate_amendment(profile)
    assert_trial_operation_allowed(profile,operation='start')
    _database(profile)
    expected=_expected(profile)
    if set(expected)!=ALL_CONFIRMED_HANDLERS:raise ValueError('Confirmed-source profile required.')
    if type(preimage) is not list or len(preimage)!=6:raise ValueError('Exact six-row preimage required.')
    preimage_hash=hash_json(preimage)
    if not SystemSetting.objects.filter(pk='source-activation').exists():_validate_predecessor_database(profile)
    binding={k:getattr(profile,k) for k in ('profile_sha256','scope_sha256','contract_sha256','rc_manifest_sha256')}
    def activate():
        if JobRun.objects.filter(status__in=('RUNNING','QUEUED')).exists():
            raise ValueError('Drain active trial runs before source amendment.')
        existing=SystemSetting.objects.filter(pk='source-activation').first()
        if existing:
            value=existing.value
            if (existing.version!=1 or value.get('job_preimage_sha256')!=preimage_hash
                    or value.get('integrated_at')!=activated_at.isoformat()
                    or any(value.get(k)!=v for k,v in binding.items())
                    or snapshot_trial_definitions(static=True)!=value.get('job_definitions')):
                raise ValueError('Existing source activation differs.')
            return value
        if snapshot_trial_definitions()!=preimage:raise ValueError('Trial job CAS preimage differs.')
        setting=SystemSetting.objects.get(pk='trial-runtime')
        if setting.version!=1:raise ValueError('Original runtime setting changed.')
        future=activated_at.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1)
        for row in JobDefinition.objects.order_by('job_key'):
            fields=expected[row.job_key]
            if row.job_key=='valuation-risk-refresh':
                if not row.enabled or any(getattr(row,k)!=v for k,v in fields.items()):
                    raise ValueError('Original valuation definition changed.')
                continue
            original_nav=row.job_key=='fund-nav-refresh'
            if row.config_version!=(2 if original_nav else 1) or row.enabled is not original_nav:
                raise ValueError('Source activation version precondition differs.')
            changes=dict(fields,enabled=True,next_slot=future)
            if JobDefinition.objects.filter(pk=row.pk,config_version=row.config_version,enabled=row.enabled).update(**changes)!=1:
                raise ValueError('Source definition CAS failed.')
        value=dict(schema_version=1,kind='PAMTrialConfirmedSourcesActivation',**binding,
            amendment_sha256=profile.admission['source_activation']['sha256'],integrated_at=activated_at.isoformat(),
            sources_enabled_at=dict.fromkeys(('SOURCE01','SOURCE02','SOURCE04','SOURCE05','SOURCE06'),activated_at.isoformat()),
            job_preimage_sha256=preimage_hash,job_definitions=snapshot_trial_definitions(static=True))
        SystemSetting.objects.create(key='source-activation',version=1,value=value)
        return value
    value=run_short_write(activate)
    _write_activation(profile,value)
    return value


def validate_confirmed_source_database(profile):
    from pam.config.trial_profile import private_bytes,strict_json,closed,digest
    from pam.config.trial_v2 import hash_json
    from .models import SystemSetting
    _validate_amendment(profile)
    value=strict_json(private_bytes(_activation_path(profile)))
    closed(value,'schema_version kind profile_sha256 scope_sha256 contract_sha256 rc_manifest_sha256 amendment_sha256 integrated_at sources_enabled_at job_preimage_sha256 job_definitions')
    if (type(value['schema_version']) is not int or value['schema_version']!=1
            or value['kind']!='PAMTrialConfirmedSourcesActivation'
            or any(value[k]!=getattr(profile,k) for k in ('profile_sha256','scope_sha256','contract_sha256','rc_manifest_sha256'))
            or value['amendment_sha256']!=profile.admission['source_activation']['sha256']
            or set(value['sources_enabled_at'])!={'SOURCE01','SOURCE02','SOURCE04','SOURCE05','SOURCE06'}
            or any(v!=value['integrated_at'] for v in value['sources_enabled_at'].values())):
        raise ValueError('Confirmed-source execution binding differs.')
    require_utc(datetime.fromisoformat(value['integrated_at']))
    digest(value['job_preimage_sha256'])
    setting=SystemSetting.objects.get(pk='source-activation')
    from pam.market.fund_live_scope import enabled,effective_job,require_setting
    expected_rows=value['job_definitions']
    if enabled(profile):
        if connection.vendor == 'postgresql':
            from pam.market.fund_live_scope import require_live_setting

            require_live_setting()
        else:
            require_setting(connection.connection)
        expected_rows=[effective_job(profile,item)for item in expected_rows]
    actual_rows=snapshot_trial_definitions(static=True)
    from pam.market import fund_product_summary_scope as product_scope
    from . import collection_scope
    if collection_scope.enabled(profile):
        collection_scope.validate_original(expected_rows)
        collection_scope.validate_rows(actual_rows)
        actual_rows=expected_rows
    elif product_scope.enabled(profile):
        product_scope.validate_job(JobDefinition.objects.filter(job_key=product_scope.JOB_KEY).first())
        actual_rows=[row for row in actual_rows if row['job_key'] != product_scope.JOB_KEY]
    if setting.version!=1 or hash_json(setting.value)!=hash_json(value) or actual_rows!=expected_rows:
        raise ValueError('Confirmed-source native configuration differs.')
    original=SystemSetting.objects.get(pk='trial-runtime')
    if original.version!=1 or hash_json(original.value)!=profile.carry['setting_value_sha256']:
        raise ValueError('Original runtime setting changed.')


def _validate_predecessor_database(profile):
    if connection.vendor == 'postgresql':
        raise ValueError('PostgreSQL trial requires the confirmed-source activation binding.')
    from pam.config.trial_v2 import validate_carry_database
    return validate_carry_database(profile,predecessor=True)


def _build_confirmed_handlers(profile,store,owners,*,reference_enrichment=False):
    from datetime import date
    from pam.market.confirmed_funds import ConfirmedFundCollectors
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.market.collection_reports import write_collection_report,claim_collection_batch
    from pam.market.bond_quotes import OwnerTimezonePolicy
    from pam.market.quote_capture import SandboxedQuoteCapture
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.source_policy import SourceCoordinator
    reporter=lambda context,report:write_collection_report(profile,context,report)
    check=lambda context,operation:check_job_scope(profile,context,operation)
    from pam.market.fund_live_scope import enabled as fund_live_enabled
    if fund_live_enabled(profile):
        from pam.market.fund_live_collectors import LiveFundCollectors
        fund_collector=LiveFundCollectors
    else:fund_collector=ConfirmedFundCollectors
    funds=fund_collector(store,owners,scope_checker=check,clock=timezone.now,reporter=reporter)
    if fund_collector is not ConfirmedFundCollectors:
        funds.collection_owner_ids=(profile.synthetic_owner_id,)
    coordinator=SourceCoordinator()
    quote_transport=GenericOfficialSourceTransport(coordinator)
    # The existing Owner-confirmed timezone basis remains the same; the
    # amendment changes collection scope, never the interpretation of old time.
    bonds=ConfirmedBondCollectors(store,owners,scope_checker=check,clock=timezone.now,reporter=reporter,
        reference_enrichment=reference_enrichment,
        timezone_policy=OwnerTimezonePolicy(date(2026,10,19),None),
        batch_claimer=lambda context:claim_collection_batch(profile,'SOURCE06',context.ref.run_id,
            timezone.now(),max_per_day=1))
    def quotes(context):
        check(context,'callback')
        run=JobRun.objects.get(pk=context.ref.run_id)
        coordinator._bind_approved_slot(run.scheduled_slot)
        bonds.quote_capture=SandboxedQuoteCapture(store,
            binary=Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell'),
            transport=quote_transport)
        return bonds.quotes(context)
    handlers={'fund-nav-refresh':funds.nav,'fund-universe-refresh':funds.universe,
        'purchase-constraint-refresh':funds.constraints,'bond-quote-refresh':quotes,
        'bond-contract-refresh':bonds.contracts,'valuation-risk-refresh':trial_valuation_handler(profile,owners)}
    from pam.market import fund_product_summary_scope as product_scope
    if product_scope.enabled(profile):
        from .fund_product_summary import product_summary_handler
        handlers[product_scope.JOB_KEY]=source_batch_handler(profile,product_summary_handler(profile,store,owners))
    return handlers
