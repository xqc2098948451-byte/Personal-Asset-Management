"""Three gold lanes under the original scheduler, lease and shared resource guards."""
def gold_handler(profile, job_key):
    from pam.market import gold_scope
    if job_key not in gold_scope.JOB_KEYS:raise ValueError('GOLD_JOB_KEY')
    def run(context):
        from pam.market import gold_collectors
        from pam.market.evidence import BodyStore
        from pam.market.retention import OwnerRegistry
        from .trial_runtime import check_job_scope
        from .scheduler import JobRun,JobOutcome,_check_context
        from .calculation_closure import _fenced_context
        from .market_refresh import MarketJobFailure
        def guard():
            check_job_scope(profile,context,'wire')
            gold_scope.recheck_config();gold_scope.require_live_setting();_fenced_context(context)
        def writing():
            _check_context(context);gold_scope.require_live_setting()
        root=profile.data_root/'raw-bodies'
        if not root.is_dir() or root.is_symlink():raise ValueError('GOLD_BODY_ROOT')
        slot=JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        args=dict(slot=slot,store=BodyStore(root),guard=guard,write_guard=writing)
        if job_key=='gold-nav-refresh':
            from pam.market.nav_collection_scope import active_nav_codes, record_scope
            result=gold_collectors.run_nav(**args,owners=OwnerRegistry(),selected_codes=active_nav_codes())
            record_scope(context, targets=result['targets'], profiles=result['profiles'], accepted=result['accepted'])
        elif job_key=='gold-fee-refresh':result=gold_collectors.run_fees(**args)
        else:result=gold_collectors.run_returns(**args)
        guard()
        if result['failed']:raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True)
    return run
