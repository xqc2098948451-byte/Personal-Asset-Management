"""Independent calendar collector; page reads never invoke this handler."""
from .collection_tasks import collection_inputs
from .scheduler import JobOutcome, BatchResult, commit_batch
from .market_refresh import MarketJobFailure


def calendar_handler(profile, *, scope_checker=None):
    def run(context):
        from pam.market.calendar_collection import run_collection
        from pam.market.calendar_scope import require_live_setting, recheck_config

        inputs = collection_inputs(profile, context, 'CALENDAR_BODY_ROOT', scope_checker=scope_checker,
                                   require_live_setting=require_live_setting, recheck_config=recheck_config)
        result = run_collection(**inputs, scheduled=True)
        inputs['guard']()
        if result['failed']or result['pending']:raise MarketJobFailure('SOURCE_FAILED')
        if not result['attempted']:
            from pam.market.calendar_models import CalendarCheck
            if not CalendarCheck.objects.filter(slot_at=inputs['slot']).exists():
                commit_batch(context, 'calendar-cadence', {'reason': 'CALENDAR_NO_CHECK_DUE'}, BatchResult)
        return JobOutcome(True)
    return run
