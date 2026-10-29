"""Admitted-source job capabilities; registration and imports never execute jobs."""
from pathlib import Path
import re

import httpx
from django.db.models import Count

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.market.adapters.fund_nav import FundNAVAdapter
from pam.market.adapters.fund_universe import load_packaged as universe_candidate
from pam.market.adapters.purchase_constraints import load_packaged as constraint_candidate
from pam.market.adapters.bond_contracts import BondContractAdapter
from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter, ChinaBondAdapterRejected
from pam.market.body_intents import register_source05_validation_owner
from pam.market.bond_quote_store import BondQuoteStore, OWNER as QUOTE_OWNER
from pam.market.funds import NAV_CONTRACTS
from pam.market.models import BondEnrichmentRequest, MarketSource, Observation
from pam.market.observations import select_latest
from pam.market.purchase_constraint_store import PurchaseConstraintStore
from pam.market.universe_store import UniverseStore
from pam.market.retention import RetentionService
from .market_retention import MarketDataRetentionJob, _checked
from .health import JobFailure
from .models import JobBatch, JobDefinition
from .scheduler import BatchResult, JobOutcome, _json, _versions, commit_batch


JOB_KEYS = ('market-reference-refresh', 'fund-nav-refresh', 'fund-universe-refresh',
    'purchase-constraint-refresh', 'bond-quote-refresh', 'bond-contract-refresh',
    'freshness-evaluation', 'market-data-retention')
DEFAULT_CONFIG = {'fund-nav-refresh': {'codes': sorted(NAV_CONTRACTS)},
    'market-data-retention': {'cleanup_enabled': False, 'batch_size': 100, 'runtime_budget_seconds': 30}}


class MarketJobFailure(JobFailure):
    pass


def _source_error(error):
    if isinstance(error, MarketJobFailure):
        raise error
    if isinstance(error, ChinaBondAdapterRejected):
        category = 'SOURCE_ADAPTER_REJECTED'
    elif isinstance(error, httpx.TimeoutException):
        category = 'SOURCE_TIMEOUT'
    elif isinstance(error, httpx.HTTPStatusError):
        category = 'SOURCE_HTTP_429' if error.response.status_code == 429 else 'SOURCE_HTTP'
    elif isinstance(error, httpx.HTTPError):
        category = 'SOURCE_HTTP'
    elif isinstance(error, PermissionError):
        category = 'SOURCE_PERMISSION'
    elif isinstance(error, ValueError):
        category = 'SOURCE_SCHEMA'
    else:
        raise error
    raise MarketJobFailure(category) from None


def register_market_jobs(*, start_at, version_bindings, configs=None, config_version=1):
    """Explicit idempotent registration, with exact mismatch refusal and no activation."""
    require_utc(start_at)
    if type(config_version) is not int or config_version < 1 or not version_bindings:
        raise ValueError('Explicit versioned job bindings are required.')
    configs = configs or {}
    if set(configs) - set(JOB_KEYS):
        raise ValueError('Unknown market job configuration.')
    def register():
        _versions(version_bindings)
        result = {}
        for key in JOB_KEYS:
            config = _json(configs.get(key, DEFAULT_CONFIG.get(key, {})))
            # Registration can never activate destructive cleanup, even if a
            # caller supplies a configuration intended for a later activation.
            if key == 'market-data-retention' and config.get('cleanup_enabled', False) is not False:
                raise ValueError('Cleanup activation is outside registration authority.')
            fields = dict(handler_key=key, enabled=False, config_version=config_version,
                config=config, version_bindings=dict(version_bindings), start_at=start_at,
                interval_seconds=604800 if key in ('fund-universe-refresh', 'market-data-retention') else
                    60 if key == 'freshness-evaluation' else 3600,
                missed_policy='LATEST', misfire_grace_seconds=120, max_attempts=3)
            existing = JobDefinition.objects.filter(job_key=key).first()
            if existing:
                if any(getattr(existing, field) != value for field, value in fields.items()):
                    raise ValueError('Existing market definition/configuration differs from registration.')
                result[key] = existing
            else:
                result[key] = JobDefinition.objects.create(job_key=key, **fields)
        return result
    return run_short_write(register)


class MarketRefreshJobs:
    def __init__(self, store, owners, *, nav_client=None, quote_adapter=None, date_binding_provider=None,
                 contract_client=None, clock=utc_now, reader=None, scope_checker=None,
                 nav_validation_mode='LEGACY_VALIDATION_V1', trial_profile_identity=None):
        if quote_adapter is not None and type(quote_adapter) is not ChinaBondABCAdapter:
            raise ValueError('Only the admitted ChinaBondABCAdapter may fetch quotes.')
        self.store, self.owners, self.clock = store, owners, clock
        if scope_checker is not None and not callable(scope_checker):
            raise ValueError('A callable trial scope checker is required.')
        self.scope_checker = scope_checker
        if trial_profile_identity is not None and (nav_validation_mode != 'NORMAL_V2' or scope_checker is None
            or type(trial_profile_identity) is not dict
            or set(trial_profile_identity) != {'profile_sha256', 'contract_sha256', 'scope_sha256', 'rc_manifest_sha256'}
            or any(type(value) is not str or not re.fullmatch('[0-9a-f]{64}', value) for value in trial_profile_identity.values())):
            raise ValueError('Exact guarded V2 runtime profile identity required.')
        self.trial_profile_identity = dict(trial_profile_identity) if trial_profile_identity is not None else None
        root = Path(__file__).resolve().parents[3]
        self.reader = reader or (lambda path: (root / path).read_bytes())
        self.nav = FundNAVAdapter(store, owners, client=nav_client, validation_mode=nav_validation_mode)
        self.universe = UniverseStore(store, owners)
        self.constraints = PurchaseConstraintStore(store, owners)
        self.quotes = BondQuoteStore(store, owners)
        owners.register(QUOTE_OWNER, self.quotes.resolve)
        register_source05_validation_owner(owners)
        self.contracts = BondContractAdapter(store, owners, client=contract_client)
        self.quote_adapter, self.date_binding_provider = quote_adapter, date_binding_provider
        self.retention = MarketDataRetentionJob(RetentionService(store, owners), clock=clock)

    def handlers(self):
        return dict(zip(JOB_KEYS, (self.references, self.fund_nav, self.fund_universe,
            self.purchase_constraints, self.bond_quotes, self.bond_contracts,
            self.freshness, self.retention), strict=True))

    def _scope(self, context, operation):
        if self.scope_checker is not None:
            self.scope_checker(context, operation)

    def _start(self, context):
        self._scope(context, 'callback')
        run_short_write(lambda: _checked(context))

    @staticmethod
    def _done(context, key):
        return JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=key).exists()

    @staticmethod
    def _outcome(context):
        # Only dates from actually committed publications may advance success.
        from datetime import date
        dates = [date.fromisoformat(b['data_date']) for b in JobBatch.objects.filter(
            run_id=context.ref.run_id).values_list('checkpoint', flat=True) if b.get('data_date')]
        day = max(dates) if dates else None
        # Accepted business dates do not establish an observed source timestamp.
        return JobOutcome(True, last_success_data_date=day)

    def _writer(self, context, key, kind):
        def write(operation, *, data_date=None):
            # File/scope checks stay outside the short database transaction.
            self._scope(context, 'publication')
            checkpoint = {'batch': key, 'kind': kind, 'data_date': data_date.isoformat() if data_date else None}
            if self.trial_profile_identity is not None:
                checkpoint.update(trial_profile_identity=self.trial_profile_identity, nav_validation_mode='NORMAL_V2')
            published = []
            def mutation():
                _checked(context)
                value = operation()
                published.append(value)
                if kind == 'quote-failure':
                    # The failed adapter produced no typed business candidate.
                    # Its attempt/refresh state records failure; these are actual
                    # publication counts and must not poison a successful retry.
                    return BatchResult()
                if kind == 'universe':
                    count = value.members.count()
                elif kind == 'constraints':
                    count = len(value)
                elif kind == 'quotes':
                    count = value.snapshot.sides.count() if value.snapshot else 0
                else:
                    count = 1
                return BatchResult(candidates=count, accepted=count, skipped=int(count == 0))
            commit_batch(context, key, checkpoint, mutation)
            return published[0] if published else None
        return write

    def _skip(self, context, reason):
        self._start(context)
        self._scope(context, 'publication')
        commit_batch(context, 'explicit-skip', {'reason': reason}, lambda: BatchResult(skipped=1))
        return JobOutcome(True)

    def references(self, context):
        # WU015 admits no live reference producer. Conditional FX cannot add one.
        return self._skip(context, 'SKIPPED_SOURCE_NOT_ADMITTED')

    def fund_nav(self, context):
        self._start(context)
        codes = context.config.get('codes', sorted(NAV_CONTRACTS))
        if (type(codes) is not list or not codes or len(codes) > len(NAV_CONTRACTS)
                or len(set(codes)) != len(codes) or any(code not in NAV_CONTRACTS for code in codes)):
            raise MarketJobFailure('SOURCE_SCOPE')
        failures = []
        for code in sorted(codes):
            key = 'nav:'+code
            if self._done(context, key):
                contract = NAV_CONTRACTS[code]
                source = MarketSource.objects.get(identifier=contract.spec.identifier, version=contract.spec.version)
                if select_latest(source.pk, contract.key).status == 'CONFLICT':
                    failures.append(MarketJobFailure('SOURCE_CONFLICT'))
                continue
            self._start(context)
            try:
                self._scope(context, 'wire')
                result = self.nav.refresh(code, now=self.clock(), _commit=self._writer(context, key, 'nav'),
                    _on_error=_source_error)
                if result.reason == 'REFRESH_FAILED':
                    raise MarketJobFailure('SOURCE_FAILED')
                if result.status == 'CONFLICT':
                    raise MarketJobFailure('SOURCE_CONFLICT')
            except (MarketJobFailure, httpx.HTTPError, ValueError, PermissionError) as error:
                failures.append(error)
        if failures:
            _source_error(failures[0])
        return self._outcome(context)

    def fund_universe(self, context):
        self._start(context)
        key = 'universe-complete'
        if not self._done(context, key):
            candidate = universe_candidate()
            self.universe.publish(candidate, reader=self.reader, created_at=self.clock(),
                _commit=self._writer(context, key, 'universe'))
        return self._outcome(context)

    def purchase_constraints(self, context):
        self._start(context)
        key = 'constraints-complete'
        if not self._done(context, key):
            candidate = constraint_candidate()
            rows = self.constraints.publish(candidate, upstream=self.universe.current(), reader=self.reader,
                created_at=self.clock(), _commit=self._writer(context, key, 'constraints'))
            if not self._done(context, key):
                # The existing store explicitly returns its exact immutable
                # already-current version without publishing again.
                def existing():
                    self.constraints._upstream(candidate, self.universe.current(), validate_payloads=False)
                    if self.constraints._versions()[0][0] != candidate.snapshot_version:
                        raise MarketJobFailure('SOURCE_VERSION_CHANGED')
                    return rows
                self._writer(context, key, 'constraints')(existing)
        return self._outcome(context)

    def bond_quotes(self, context):
        self._start(context)
        key = 'quote-complete'
        if self._done(context, key):
            return self._outcome(context)
        if self.quote_adapter is None or self.date_binding_provider is None:
            return self._skip(context, 'ACCEPTED_QUOTE_INPUT_UNAVAILABLE')
        from datetime import date
        requested = context.config.get('quotation_date')
        try:
            requested = date.fromisoformat(requested).isoformat()
        except (ValueError, TypeError):
            raise MarketJobFailure('QUOTE_CONTEXT_UNAVAILABLE') from None
        try:
            self._scope(context, 'wire')
            candidate = self.quote_adapter.fetch(quotation_date=requested)
            binding = self.date_binding_provider(candidate)
            self.quotes.publish(candidate, date_binding=binding, created_at=self.clock(),
                _commit=self._writer(context, key, 'quotes'))
        except (ValueError, httpx.HTTPError, PermissionError) as error:
            self.quotes.failed_refresh(attempted_at=self.clock(), _commit=self._writer(context,
                'quote-failed:'+str(context.ref.attempt), 'quote-failure'))
            _source_error(error)
        return self._outcome(context)

    def bond_contracts(self, context):
        self._start(context)
        codes = list(BondEnrichmentRequest.objects.order_by('code').values_list('code', flat=True).distinct()[:1025])
        if len(codes) > 1024:
            raise MarketJobFailure('SOURCE_SCOPE')
        if not codes:
            return self._skip(context, 'NOT_APPLICABLE_NO_CONTRACT_SCOPE')
        # Enrichment scopes are already owned by WU018. No quote endpoint is
        # consulted and no contract fact is inferred from a quote.
        from pam.market.bond_conventions import DOCUMENTS
        for code in codes:
            contracts = [c for c in DOCUMENTS.values() if c.code == code]
            if not contracts:
                commit_batch(context, 'unavailable:'+code, {'code':code, 'reason':'SKIPPED_SOURCE_NOT_ADMITTED'},
                    lambda: BatchResult(skipped=1))
                continue
            def skipped(contract):
                return self._done(context, 'contract:'+contract.spec.identifier)
            pending = [c for c in contracts if not skipped(c)]
            def write(operation, *, data_date=None):
                contract = pending.pop(0)
                return self._writer(context, 'contract:'+contract.spec.identifier, 'contract')(
                    operation, data_date=data_date)
            result = self.contracts.collect_code(code, as_of=self.clock().date(), _commit=write,
                _skip=skipped, _on_error=_source_error)
            if result.get('refresh_result') == 'REFRESH_FAILED':
                raise MarketJobFailure('SOURCE_FAILED')
        return self._outcome(context)

    def freshness(self, context):
        self._start(context)
        # With no admitted complete calendars, a read-only evaluation remains
        # explicitly unknown. Neither fetch time nor an invented date is used.
        counts = dict(Observation.objects.values('kind').annotate(n=Count('pk')).values_list('kind', 'n'))
        commit_batch(context, 'freshness-evaluated', {'reason': 'CALENDAR_UNKNOWN', 'facts_by_kind': counts},
            lambda: BatchResult(candidates=sum(counts.values()), skipped=sum(counts.values())))
        return JobOutcome(True)
