"""One optional dividend NAV lane under the existing scheduler and fence."""
from .trial_runtime import check_job_scope
from .scheduler import _check_context, JobRun, JobOutcome
from .market_refresh import MarketJobFailure


def dividend_nav_handler(profile):
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.dividend_live_nav import new_codes
        from pam.market.dividend_live_collection import run_collection
        from pam.market.dividend_live_scope import require_live_setting, recheck_config
        from pam.market.retention import OwnerRegistry
        from .calculation_closure import _fenced_context

        def guard():
            check_job_scope(profile, context, 'wire')
            recheck_config(); require_live_setting(); _fenced_context(context)

        def writing():
            _check_context(context); require_live_setting()

        root = profile.data_root / 'raw-bodies'
        if not root.is_dir() or root.is_symlink():
            raise ValueError('DIVIDEND_NAV_BODY_ROOT')
        slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        result = run_collection(slot=slot, codes=new_codes(), store=BodyStore(root),
                                owners=OwnerRegistry(), guard=guard, write_guard=writing)
        guard()
        if result['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        return JobOutcome(True, latest_source_as_of=result['newest'],
                          last_success_data_date=result['newest'])
    return run
