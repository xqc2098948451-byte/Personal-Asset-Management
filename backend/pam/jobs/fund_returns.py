"""One optional report lane under the existing lease, fencing and trial end."""
from django.utils import timezone
from .trial_runtime import check_job_scope
from .scheduler import _check_context,JobRun,JobOutcome
from .market_refresh import MarketJobFailure


def return_handler(profile, *, scope_checker=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.fund_return_collection import run_fund_return_collection
        from pam.market.fund_return_scope import require_live_setting
        from .calculation_closure import _fenced_context
        def guard():
            scope_checker(context,'wire');require_live_setting();_fenced_context(context)
        def writing():_check_context(context);require_live_setting()
        root=profile.data_root/'raw-bodies'
        if not root.is_dir() or root.is_symlink():raise ValueError('FUND_RETURN_BODY_ROOT')
        slot=JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        result=run_fund_return_collection(at=timezone.now(),slot_at=slot,store=BodyStore(root),guard=guard,write_guard=writing)
        guard()
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run
