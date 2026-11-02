"""Disabled valuation-risk-refresh capability; no timer, IO or second ledger."""
from datetime import date, datetime
from uuid import UUID

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.calculation.inputs import HistoryWindow, capture_inputs, release_capture
from pam.calculation.publication import calculate, publish
from .models import JobDefinition
from .scheduler import JobOutcome, _check_context, _json, _versions

JOB_KEY = 'valuation-risk-refresh'
TRIGGERS = ('MARKET_GENERATION_CHANGED', 'STRATEGY_GENERATION_CHANGED',
    'FRESHNESS_STATUS_CHANGED', 'ACCOUNT_CONFIRMATION_CHANGED')


def register_valuation_job(*, start_at, version_bindings, config, config_version=1):
    require_utc(start_at)
    if type(config_version) is not int or config_version < 1 or not version_bindings:
        raise ValueError('Explicit version bindings/configuration required.')
    config = _json(config)
    def save():
        _versions(version_bindings)
        values = dict(handler_key=JOB_KEY, enabled=False, config_version=config_version, config=config,
            version_bindings=version_bindings, start_at=start_at, interval_seconds=60,
            missed_policy='LATEST', misfire_grace_seconds=120, max_attempts=3)
        existing = JobDefinition.objects.filter(job_key=JOB_KEY).first()
        if existing:
            if any(getattr(existing, k) != v for k, v in values.items()):
                raise ValueError('Existing valuation registration differs.')
            return existing
        return JobDefinition.objects.create(job_key=JOB_KEY, **values)
    return run_short_write(save)


class ValuationRefreshJob:
    def __init__(self, owners, *, input_provider=None, calculator=calculate, scope_checker=None):
        self.owners, self.input_provider, self.calculator = owners, input_provider, calculator
        self.scope_checker = scope_checker

    def _scope(self, context, operation):
        if self.scope_checker is not None:
            self.scope_checker(context, operation)

    def __call__(self, context):
        self._scope(context, 'callback')
        run_short_write(lambda: _check_context(context))
        config = self.input_provider(context) if self.input_provider else dict(context.config)
        trigger = config.pop('trigger', 'MARKET_GENERATION_CHANGED')
        if trigger not in TRIGGERS:
            raise ValueError('Unknown valuation trigger.')
        for field in ('observation_ids', 'bond_quote_ids', 'bond_revision_ids', 'constraint_ids','bond_metric_ids','fund_disclosure_ids'):
            config[field] = tuple(UUID(str(v)) for v in config.get(field, ()))
        if isinstance(config['valuation_date'], str):
            config['valuation_date'] = date.fromisoformat(config['valuation_date'])
        if isinstance(config['valuation_at'], str):
            config['valuation_at'] = datetime.fromisoformat(config['valuation_at'].replace('Z', '+00:00'))
        config['execution_policy'] = tuple(tuple(v) for v in config.get('execution_policy', ()))
        windows = []
        for w in config.get('windows', ()):
            windows.append(w if isinstance(w, HistoryWindow) else HistoryWindow(UUID(w['source_id']), w['semantic_key'],
                date.fromisoformat(w['start']), date.fromisoformat(w['end']), w['calendar'],
                tuple(UUID(v) for v in w['boundary_ids']), required_complete=w['required_complete'],
                adjustment_basis=w['adjustment_basis'], return_basis=w['return_basis'],
                calendar_version=w.get('calendar_version'),
                calendar_dates=tuple(date.fromisoformat(d) for d in w.get('calendar_dates', ()))))
        config['windows'] = tuple(windows)
        self._scope(context, 'publication')
        capture = capture_inputs(owners=self.owners, **config)
        try:
            result = self.calculator(capture)
            self._scope(context, 'publication')
            published = publish(result, owners=self.owners, job_context=context)
        except Exception:
            # Explicit discard is durable; failure to release only over-retains.
            try:
                release_capture(capture.pk, self.owners, reason='VALUATION_ATTEMPT_DISCARDED')
            except Exception:
                pass
            raise
        if published.assessment_id is None:
            raise ValueError('Incomplete assessment publication.')
        # A valuation date is not a source observation timestamp.
        return JobOutcome(True, last_success_data_date=capture.valuation_date)
