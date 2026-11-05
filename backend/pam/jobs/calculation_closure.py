"""Serial extension of the existing reference callback, without another job."""
from functools import wraps
from datetime import timedelta


def reference_handler(profile, callback):
    from pam.market.calculation_closure_scope import enabled
    if not enabled(profile):
        return callback

    @wraps(callback)
    def run(context):
        from django.utils import timezone
        from pam.market.yield_runtime import run_daily_yield_collection
        from .trial_runtime import check_job_scope, _metric_progress_scope
        from .scheduler import _check_context
        from pam.market.calculation_closure_scope import require_live_setting
        def write_guard():
            _check_context(context)
            require_live_setting()
        def guard():
            now = timezone.now()
            _metric_progress_scope(profile, at=now)
            run = _check_context(context)
            if run.started_at is None or now > min(run.started_at+timedelta(seconds=900),
                    run.scheduled_slot+timedelta(hours=1)):
                raise ValueError('YIELD_EXISTING_CALLBACK_WINDOW_EXPIRED')
        result = callback(context)
        # Separate durable public-curve receipts preserve SOURCE06's original
        # result, counters, schedule and quote/reference request budgets.
        run_daily_yield_collection(at=timezone.now(),
            guard=guard,
            write_guard=write_guard)
        from pam.market import daily_reference_scope
        if daily_reference_scope.enabled(profile):
            from pam.market.daily_reference_runtime import run_daily_references
            run_daily_references(at=timezone.now(), guard=guard, write_guard=write_guard)
        check_job_scope(profile, context, 'publication')
        return result
    return run
