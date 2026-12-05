"""One optional report lane under the existing lease, fencing and trial end."""
from django.utils import timezone
from .collection_tasks import collection_inputs
from .scheduler import JobOutcome
from .market_refresh import MarketJobFailure


def return_handler(profile, *, scope_checker=None):
    def run(context):
        from pam.market.fund_return_collection import run_fund_return_collection
        from pam.market.fund_return_scope import require_live_setting

        inputs = collection_inputs(profile, context, 'FUND_RETURN_BODY_ROOT', scope_checker=scope_checker,
                                   require_live_setting=require_live_setting)
        slot = inputs.pop('slot')
        result = run_fund_return_collection(at=timezone.now(), slot_at=slot, **inputs)
        inputs['guard']()
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run
