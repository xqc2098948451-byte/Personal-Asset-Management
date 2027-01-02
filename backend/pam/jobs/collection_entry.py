"""Final adapter after the existing sealed live-source builder has assembled."""
from functools import wraps
from inspect import unwrap
from . import collection_scope as scope
from .market_refresh import MarketJobFailure


def serial_bond(quote,reference):
    def run(context):
        failure=None;outcome=None
        try:outcome=quote(context)
        except MarketJobFailure as exc:failure=exc
        # No outer transaction: published quotes survive a later source failure.
        reference(context)
        if failure:raise failure
        return outcome
    return run


def yield_handler(profile, *, scope_checker=None):
    def run(context):
        from django.utils import timezone
        from pam.market.yield_runtime import run_daily_yield_collection
        from pam.market.calculation_closure_scope import require_live_setting
        from .trial_runtime import check_job_scope
        from .scheduler import _check_context,JobOutcome
        def guard():
            if scope_checker is None:
                check_job_scope(profile,context,'wire')
            else:
                scope_checker(context,'wire')
            require_live_setting()
        def writing():_check_context(context);require_live_setting()
        result=run_daily_yield_collection(at=timezone.now(),guard=guard,write_guard=writing)
        if result.get('status')=='FAILED':raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run


def fx_handler(scope_checker, store):
    from h11 import ProtocolError
    from pam.market.trading_calendars import evaluate_calendar
    from pam.market.fx_rates import SHANGHAI, collect_fx_rate, retry_is_due
    from pam.market.official_network import TransportRejected
    from .collection_context import current
    from .scheduler import JobOutcome

    def run(context):
        _, slot, _, _ = current()
        day = slot.astimezone(SHANGHAI).date()
        if evaluate_calendar('cn_interbank_bond', day).status == 'CLOSED':
            return JobOutcome(True)
        if not retry_is_due(slot):
            return JobOutcome(True, day, day)
        try:
            published_day, _ = collect_fx_rate(store, day=day,
                guard=lambda: scope_checker(context, 'wire'),
                write_guard=lambda: scope_checker(context, 'publication'))
        except (OSError, ValueError, ProtocolError, TransportRejected):
            raise MarketJobFailure('FX_SOURCE_FAILED') from None
        if published_day < day:
            if evaluate_calendar('cn_interbank_bond', day).status != 'OPEN':
                return JobOutcome(True)
            raise MarketJobFailure('FX_NOT_PUBLISHED_TODAY')
        return JobOutcome(True, published_day, published_day)

    return run


def install(delegate,outer_command):
    from . import trial_runtime
    from .collection_worker import IndependentSchedulerRuntime,configure_entry
    configure_entry(outer_command)
    original=delegate.build_handlers
    @wraps(original)
    def build(profile,*args):
        handlers=original(profile,*args)
        if not scope.enabled(profile):raise ValueError('COLLECTION_SCOPE_NOT_LOADED')
        required=scope.BASE_KEYS
        if set(handlers)!=required:raise ValueError('COLLECTION_PREVIOUS_HANDLER_SET')
        reference=unwrap(handlers.pop('bond-contract-refresh'))
        collector=getattr(reference,'__self__',None)
        if collector is None or not getattr(collector,'reference_missing_only',False):
            raise ValueError('COLLECTION_REFERENCE_MISSING_ONLY_REQUIRED')
        handlers['bond-quote-refresh']=serial_bond(handlers['bond-quote-refresh'],
            trial_runtime.source_batch_handler(profile,reference))
        handlers['yield-curve-refresh']=trial_runtime.source_batch_handler(profile,yield_handler(profile))
        # Remove the superseded platform-fee extension; official fee summaries
        # already have their own handler. Each child builds its own collectors.
        handlers['fund-universe-refresh']=trial_runtime.source_batch_handler(profile,unwrap(handlers['fund-universe-refresh']))
        from . import weekly_fund_policy as weekly
        handlers.update({key: trial_runtime.source_batch_handler(profile, handler)
                         for key, handler in scope.optional_handlers(profile).items()})
        if weekly.suspended():
            for key in weekly.BOUND | weekly.EXTRA.keys():
                handlers.pop(key,None)
        return handlers
    delegate.build_handlers=build
    trial_runtime.TrialSchedulerRuntime=IndependentSchedulerRuntime
