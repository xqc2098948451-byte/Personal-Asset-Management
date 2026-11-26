"""Optional dividend fee lane; no subscription eligibility or limit collection."""
from .trial_runtime import check_job_scope
from .scheduler import _check_context, JobRun, JobOutcome
from .market_refresh import MarketJobFailure


def dividend_fee_handler(profile, *, scope_checker=None):
    if scope_checker is None:
        scope_checker = lambda context, operation: check_job_scope(profile, context, operation)
    def run(context):
        from pam.market.evidence import BodyStore
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_fee_collection import run_collection
        from pam.market.dividend_fee_scope import require_live_setting, recheck_config
        from .calculation_closure import _fenced_context
        def guard():
            scope_checker(context, 'wire')
            recheck_config(); require_live_setting(); _fenced_context(context)
        def writing():
            _check_context(context); require_live_setting()
        root = profile.data_root / 'raw-bodies'
        if not root.is_dir() or root.is_symlink():
            raise ValueError('DIVIDEND_FEE_BODY_ROOT')
        slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        result = run_collection(slot=slot, parents=tuple(sorted(catalog()['parents'])),
            store=BodyStore(root), guard=guard, write_guard=writing)
        guard()
        if result['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        if result.get('host_deferred'):
            raise MarketJobFailure('SOURCE_BACKOFF')
        return JobOutcome(True)
    return run
