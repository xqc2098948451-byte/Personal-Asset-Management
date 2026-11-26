"""Official daily summaries use the existing scheduler lease and lifetime guards."""
from django.utils import timezone

from .calculation_closure import _fenced_context
from .trial_runtime import check_job_scope
from .scheduler import _check_context, JobOutcome, BatchResult, commit_batch
from .market_refresh import MarketJobFailure
from pam.market import fund_product_summary_scope as scope
from pam.market.fund_fee_contracts import fee_codes


def product_summary_handler(profile,store,owners, *, scope_checker=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    def handler(context):
        from pam.market.fund_product_summary_runtime import run_product_summaries
        if not scope.enabled(profile):raise ValueError('Official product summary scope disabled.')
        if context.config != {'codes':list(fee_codes())}:raise ValueError('Exact58 official product summary scope required.')
        scope_checker(context,'callback')
        def guard():
            scope_checker(context,'wire')
            scope.require_live_setting()
            _fenced_context(context)
        def writing():
            _check_context(context)
            scope.require_live_setting()
        result=run_product_summaries(at=timezone.now(),store=store,owners=owners,guard=guard,write_guard=writing)
        scope_checker(context,'publication')
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        if result['status']=='DEFERRED':raise MarketJobFailure('SOURCE_BACKOFF')
        if result['status']=='CLAIM_WINDOW_CLOSED':raise MarketJobFailure('MISSED_SLOT')
        commit_batch(context,'official-product-summary-daily',{'source':'EID_PRODUCT_SUMMARIES',
            'attempted':result['attempted'],'succeeded':result['succeeded']},
            lambda:BatchResult(candidates=result['attempted'],accepted=result['succeeded']))
        return JobOutcome(True)
    return handler
