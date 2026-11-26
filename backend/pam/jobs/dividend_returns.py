"""One optional official report lane under the existing scheduler and fence."""
from .trial_runtime import check_job_scope
from .scheduler import _check_context, JobRun, JobOutcome
from .market_refresh import MarketJobFailure


def dividend_return_handler(profile, *, scope_checker=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_return_collection import run_collection
        from pam.market.dividend_return_collection import selected_periods
        from pam.market.dividend_benchmark_collection import run_collection as collect_benchmarks
        from pam.market.dividend_return_scope import expected_manifest, require_live_setting, recheck_config
        from .calculation_closure import _fenced_context

        def guard():
            scope_checker(context, 'wire')
            recheck_config(); require_live_setting(); _fenced_context(context)

        def writing():
            _check_context(context); require_live_setting()

        root = profile.data_root / 'raw-bodies'
        if not root.is_dir() or root.is_symlink():
            raise ValueError('DIVIDEND_RETURN_BODY_ROOT')
        slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        periods = selected_periods(slot)
        benchmark = collect_benchmarks(slot=slot, periods=periods, store=BodyStore(root),
            guard=guard, write_guard=writing) if periods else {'failed': 0, 'attempted': 0}
        result = run_collection(slot=slot, parents=tuple(sorted(catalog()['parents'])),
            store=BodyStore(root), guard=guard, write_guard=writing,
            request_budget=expected_manifest()['max_requests_per_slot'] - benchmark['attempted'])
        guard()
        if result['failed'] or benchmark['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run
