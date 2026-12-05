"""Optional dividend fee lane; no subscription eligibility or limit collection."""
from .collection_tasks import collection_inputs
from .scheduler import JobOutcome
from .market_refresh import MarketJobFailure


def dividend_fee_handler(profile, *, scope_checker=None):
    def run(context):
        from pam.market.dividend_live_nav import catalog
        from pam.market.dividend_fee_collection import run_collection
        from pam.market.dividend_fee_scope import require_live_setting, recheck_config

        inputs = collection_inputs(profile, context, 'DIVIDEND_FEE_BODY_ROOT', scope_checker=scope_checker,
                                   require_live_setting=require_live_setting, recheck_config=recheck_config)
        result = run_collection(**inputs, parents=tuple(sorted(catalog()['parents'])))
        inputs['guard']()
        if result['failed']:
            raise MarketJobFailure('SOURCE_FAILED')
        if result.get('host_deferred'):
            raise MarketJobFailure('SOURCE_BACKOFF')
        return JobOutcome(True)
    return run
