"""One optional dividend NAV lane under the existing scheduler and fence."""
from .trial_runtime import check_job_scope
from .scheduler import _check_context, JobRun, JobOutcome
from .market_refresh import MarketJobFailure


def dividend_nav_handler(profile, *, metadata=False, scope_checker=None, owner_ids=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    if owner_ids is None:
        owner_ids = lambda: (profile.synthetic_owner_id,)
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.dividend_live_nav import new_codes
        from pam.market.dividend_live_collection import run_collection
        from pam.market.dividend_live_scope import require_live_setting, recheck_config
        from pam.market.retention import OwnerRegistry
        from .calculation_closure import _fenced_context

        def guard():
            scope_checker(context, 'wire')
            recheck_config(); require_live_setting(); _fenced_context(context)

        def writing():
            _check_context(context); require_live_setting()

        root = profile.data_root / 'raw-bodies'
        if not root.is_dir() or root.is_symlink():
            raise ValueError('DIVIDEND_NAV_BODY_ROOT')
        slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        from pam.market.nav_collection_scope import collection_nav_codes, scheduled_nav_codes, record_scope
        from . import weekly_fund_policy as weekly
        work = 'metadata' if metadata else 'nav' if weekly.active_at(slot) else 'legacy'
        targets = None
        if not metadata:
            books = owner_ids()
            targets = (scheduled_nav_codes(context, owner_ids=books, slot=slot)
                       if work=='nav' else collection_nav_codes(owner_ids=books, at=slot))
        result = run_collection(slot=slot, codes=new_codes(), store=BodyStore(root),
                                owners=OwnerRegistry(), guard=guard, write_guard=writing, selected_codes=targets, work=work)
        guard()
        if not metadata:
            record_scope(context, targets=result['targets'], profiles=result['profiles'], accepted=result['accepted'])
        if result['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True, latest_source_as_of=result['newest'],
                          last_success_data_date=result['newest'])
    return run
