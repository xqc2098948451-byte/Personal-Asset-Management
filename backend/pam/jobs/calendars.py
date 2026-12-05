"""Independent calendar collector; page reads never invoke this handler."""
from .collection_tasks import scheduled_collector
from .scheduler import BatchResult, commit_batch


def calendar_handler(profile, *, scope_checker=None):
    from pam.market import calendar_scope as scope

    def collect(context, inputs):
        from pam.market.calendar_collection import run_collection

        return run_collection(**inputs, scheduled=True)

    def finalize(context, inputs, result):
        if not (result['failed'] or result['pending'] or result['attempted']):
            from pam.market.calendar_models import CalendarCheck
            if not CalendarCheck.objects.filter(slot_at=inputs['slot']).exists():
                commit_batch(context, 'calendar-cadence', {'reason': 'CALENDAR_NO_CHECK_DUE'}, BatchResult)

    return scheduled_collector(profile, collect, scope=scope, body_error='CALENDAR_BODY_ROOT',
                               scope_checker=scope_checker, pending=True, finalize=finalize)
