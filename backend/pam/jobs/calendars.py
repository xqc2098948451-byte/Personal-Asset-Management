"""Independent calendar collector; page reads never invoke this handler."""
from .trial_runtime import check_job_scope
from .scheduler import _check_context,JobRun,JobOutcome,BatchResult,commit_batch
from .market_refresh import MarketJobFailure


def calendar_handler(profile, *, scope_checker=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.calendar_collection import run_collection
        from pam.market.calendar_scope import require_live_setting,recheck_config
        from .calculation_closure import _fenced_context
        def guard():
            scope_checker(context,'wire');recheck_config();require_live_setting();_fenced_context(context)
        def writing():_check_context(context);require_live_setting()
        root=profile.data_root/'raw-bodies'
        if not root.is_dir()or root.is_symlink():raise ValueError('CALENDAR_BODY_ROOT')
        slot=JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        result=run_collection(slot=slot,store=BodyStore(root),guard=guard,write_guard=writing,scheduled=True)
        guard()
        if result['failed']or result['pending']:raise MarketJobFailure('SOURCE_FAILED')
        if not result['attempted']:
            from pam.market.calendar_models import CalendarCheck
            if not CalendarCheck.objects.filter(slot_at=slot).exists():
                commit_batch(context, 'calendar-cadence', {'reason': 'CALENDAR_NO_CHECK_DUE'}, BatchResult)
        return JobOutcome(True)
    return run
