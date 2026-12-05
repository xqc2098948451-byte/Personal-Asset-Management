"""One optional dividend NAV lane under the existing scheduler and fence."""
from .collection_tasks import collection_inputs
from .scheduler import JobOutcome
from .market_refresh import MarketJobFailure


def dividend_nav_handler(profile, *, metadata=False, scope_checker=None, owner_ids=None):
    if owner_ids is None:
        owner_ids = lambda: (profile.synthetic_owner_id,)
    def run(context):
        from pam.market.dividend_live_nav import new_codes
        from pam.market.dividend_live_collection import run_collection
        from pam.market.dividend_live_scope import require_live_setting, recheck_config
        from pam.market.retention import OwnerRegistry
        from pam.market.nav_collection_scope import collection_nav_codes, scheduled_nav_codes, record_scope
        from . import weekly_fund_policy as weekly

        inputs = collection_inputs(profile, context, 'DIVIDEND_NAV_BODY_ROOT', scope_checker=scope_checker,
                                   require_live_setting=require_live_setting, recheck_config=recheck_config)
        slot = inputs['slot']
        work = 'metadata' if metadata else 'nav' if weekly.active_at(slot) else 'legacy'
        targets = None
        if not metadata:
            books = owner_ids()
            targets = (scheduled_nav_codes(context, owner_ids=books, slot=slot)
                       if work=='nav' else collection_nav_codes(owner_ids=books, at=slot))
        result = run_collection(**inputs, codes=new_codes(), owners=OwnerRegistry(),
                                selected_codes=targets, work=work)
        inputs['guard']()
        if not metadata:
            record_scope(context, targets=result['targets'], profiles=result['profiles'], accepted=result['accepted'])
        if result['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True, latest_source_as_of=result['newest'],
                          last_success_data_date=result['newest'])
    return run
