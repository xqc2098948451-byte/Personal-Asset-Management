"""Three gold lanes under the original scheduler, lease and shared resource guards."""
def gold_handler(profile, job_key, *, scope_checker=None, owner_ids=None):
    from pam.market import gold_scope
    from .trial_runtime import check_job_scope
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    if owner_ids is None:
        owner_ids = lambda: (profile.synthetic_owner_id,)
    if job_key not in (*gold_scope.JOB_KEYS, 'gold-metadata-refresh'):raise ValueError('GOLD_JOB_KEY')
    def run(context):
        from pam.market import gold_collectors
        from pam.market.evidence import BodyStore
        from pam.market.retention import OwnerRegistry
        from .scheduler import JobRun,JobOutcome,_check_context
        from .calculation_closure import _fenced_context
        from .market_refresh import MarketJobFailure
        def guard():
            scope_checker(context,'wire')
            gold_scope.recheck_config();gold_scope.require_live_setting();_fenced_context(context)
        def writing():
            _check_context(context);gold_scope.require_live_setting()
        root=profile.data_root/'raw-bodies'
        if not root.is_dir() or root.is_symlink():raise ValueError('GOLD_BODY_ROOT')
        slot=JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        args=dict(slot=slot,store=BodyStore(root),guard=guard,write_guard=writing)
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
        guard()
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        if result.get('host_deferred'):raise MarketJobFailure('SOURCE_BACKOFF')
        return JobOutcome(True)
    return run
