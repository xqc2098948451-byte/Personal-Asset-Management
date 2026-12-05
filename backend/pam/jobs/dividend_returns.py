"""One optional official report lane under the existing scheduler and fence."""
from .collection_tasks import scheduled_collector


def dividend_return_handler(profile, *, scope_checker=None):
    from pam.market import dividend_return_scope as scope

    def collect(context, inputs):
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_return_collection import run_collection, selected_periods
        from pam.market.dividend_benchmark_collection import run_collection as collect_benchmarks
        periods = selected_periods(inputs['slot'])
        benchmark = collect_benchmarks(**inputs, periods=periods) if periods else {'failed': 0, 'attempted': 0}
        result = run_collection(**inputs, parents=tuple(sorted(catalog()['parents'])),
            request_budget=scope.expected_manifest()['max_requests_per_slot'] - benchmark['attempted'])
        return {**result, 'failed': result['failed'] + benchmark['failed']}

    return scheduled_collector(profile, collect, scope=scope, body_error='DIVIDEND_RETURN_BODY_ROOT',
                               scope_checker=scope_checker)
