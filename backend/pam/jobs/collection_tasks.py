"""Inputs and capability checks for scheduled public collection tasks."""

from contextlib import nullcontext
from functools import wraps

from .models import JobRun
from .scheduler import _check_context


def scheduled_collector(profile, collect, *, scope, body_error, scope_checker=None, recheck=True,
                        backoff=False, pending=False, finalize=None):
    """Bind a slot to its fences and translate collector totals into a job outcome."""
    from .market_refresh import MarketJobFailure
    from .scheduler import JobOutcome

    def run(context):
        inputs = collection_inputs(profile, context, body_error, scope_checker=scope_checker,
                                   require_live_setting=scope.require_live_setting,
                                   recheck_config=scope.recheck_config if recheck else None)
        result = collect(context, inputs)
        inputs['guard']()
        data_date = finalize(context, inputs, result) if finalize else None
        if result['failed'] or pending and result['pending']:
            raise MarketJobFailure('SOURCE_FAILED')
        if backoff and result.get('host_deferred'):
            raise MarketJobFailure('SOURCE_BACKOFF')
        return JobOutcome(True, latest_source_as_of=data_date, last_success_data_date=data_date)

    return run


def scoped_handler(handler, check, *, batch=None):
    @wraps(handler)
    def run(context):
        check(context, 'callback')
        with batch(context) if batch is not None else nullcontext():
            outcome = handler(context)
        check(context, 'publication')
        return outcome

    return run


def collection_inputs(profile, context, body_error, *, scope_checker, require_live_setting,
                      recheck_config=None):
    from pam.market.evidence import BodyStore
    from .calculation_closure import _fenced_context

    if scope_checker is None:
        from .trial_runtime import check_job_scope

        def scope_checker(context, operation):
            check_job_scope(profile, context, operation)

    def guard():
        scope_checker(context, 'wire')
        if recheck_config is not None:
            recheck_config()
        require_live_setting()
        _fenced_context(context)

    def writing():
        _check_context(context)
        require_live_setting()

    root = profile.data_root / 'raw-bodies'
    if not root.is_dir() or root.is_symlink():
        raise ValueError(body_error)
    slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
    return {'slot': slot, 'store': BodyStore(root), 'guard': guard, 'write_guard': writing}
