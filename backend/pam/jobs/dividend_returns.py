"""One optional official report lane under the existing scheduler and fence."""
from .collection_tasks import collection_inputs
from .scheduler import JobOutcome
from .market_refresh import MarketJobFailure


def dividend_return_handler(profile, *, scope_checker=None):
    def run(context):
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_return_collection import run_collection, selected_periods
        from pam.market.dividend_benchmark_collection import run_collection as collect_benchmarks
        from pam.market.dividend_return_scope import expected_manifest, require_live_setting, recheck_config

        inputs = collection_inputs(profile, context, 'DIVIDEND_RETURN_BODY_ROOT', scope_checker=scope_checker,
                                   require_live_setting=require_live_setting, recheck_config=recheck_config)
        periods = selected_periods(inputs['slot'])
        benchmark = collect_benchmarks(**inputs, periods=periods) if periods else {'failed': 0, 'attempted': 0}
        result = run_collection(**inputs, parents=tuple(sorted(catalog()['parents'])),
            request_budget=expected_manifest()['max_requests_per_slot'] - benchmark['attempted'])
        inputs['guard']()
        if result['failed'] or benchmark['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run
