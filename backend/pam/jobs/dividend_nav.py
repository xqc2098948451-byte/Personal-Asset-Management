"""One optional dividend NAV lane under the existing scheduler and fence."""
from .collection_tasks import scheduled_collector


def dividend_nav_handler(profile, *, metadata=False, scope_checker=None, owner_ids=None):
    from pam.market import dividend_live_scope as scope

    if owner_ids is None:
        owner_ids = lambda: (profile.synthetic_owner_id,)
    def collect(context, inputs):
        from pam.market.dividend_live_nav import new_codes
        from pam.market.dividend_live_collection import run_collection
        from pam.market.retention import OwnerRegistry
        from pam.market.nav_collection_scope import collection_nav_codes, scheduled_nav_codes
        from . import weekly_fund_policy as weekly

        slot = inputs['slot']
        work = 'metadata' if metadata else 'nav' if weekly.active_at(slot) else 'legacy'
        targets = None
        if not metadata:
            books = owner_ids()
            targets = (scheduled_nav_codes(context, owner_ids=books, slot=slot)
                       if work=='nav' else collection_nav_codes(owner_ids=books, at=slot))
        return run_collection(**inputs, codes=new_codes(), owners=OwnerRegistry(), selected_codes=targets, work=work)

    def finalize(context, inputs, result):
        if not metadata:
            from pam.market.nav_collection_scope import record_scope

            record_scope(context, targets=result['targets'], profiles=result['profiles'], accepted=result['accepted'])
        return result['newest']

    return scheduled_collector(profile, collect, scope=scope, body_error='DIVIDEND_NAV_BODY_ROOT',
                               scope_checker=scope_checker, finalize=finalize)
