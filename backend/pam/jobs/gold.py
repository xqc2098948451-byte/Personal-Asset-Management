"""Three gold lanes under the original scheduler, lease and shared resource guards."""
from .collection_tasks import collection_inputs


def gold_handler(profile, job_key, *, scope_checker=None, owner_ids=None):
    from pam.market import gold_scope
    if owner_ids is None:
        owner_ids = lambda: (profile.synthetic_owner_id,)
    if job_key not in (*gold_scope.JOB_KEYS, 'gold-metadata-refresh'):raise ValueError('GOLD_JOB_KEY')
    def run(context):
        from pam.market import gold_collectors
        from pam.market.retention import OwnerRegistry
        from .scheduler import JobOutcome
        from .market_refresh import MarketJobFailure

        args = collection_inputs(profile, context, 'GOLD_BODY_ROOT', scope_checker=scope_checker,
                                 require_live_setting=gold_scope.require_live_setting,
                                 recheck_config=gold_scope.recheck_config)
        slot = args['slot']
        if job_key=='gold-metadata-refresh':
            result=gold_collectors.run_nav(**args, owners=OwnerRegistry(), work='metadata')
        elif job_key=='gold-nav-refresh':
            from pam.market.nav_collection_scope import collection_nav_codes, scheduled_nav_codes, record_scope
            from . import weekly_fund_policy as weekly
            books = owner_ids()
            targets = (scheduled_nav_codes(context, owner_ids=books, slot=slot)
                       if weekly.active_at(slot) else collection_nav_codes(owner_ids=books, at=slot))
            result=gold_collectors.run_nav(**args,owners=OwnerRegistry(),selected_codes=targets,
                                           work='nav' if weekly.active_at(slot) else 'legacy')
            record_scope(context, targets=result['targets'], profiles=result['profiles'], accepted=result['accepted'],
                         host_blocked_shares=result.get('unattempted', 0))
        elif job_key=='gold-fee-refresh':result=gold_collectors.run_fees(**args)
        else:result=gold_collectors.run_returns(**args)
        args['guard']()
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        if result.get('host_deferred'):raise MarketJobFailure('SOURCE_BACKOFF')
        return JobOutcome(True)
    return run
