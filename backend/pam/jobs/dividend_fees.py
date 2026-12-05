"""Optional dividend fee lane; no subscription eligibility or limit collection."""
from .collection_tasks import scheduled_collector


def dividend_fee_handler(profile, *, scope_checker=None):
    from pam.market import dividend_fee_scope as scope

    def collect(context, inputs):
        from pam.market.dividend_fee_collection import run_collection
        from pam.market.dividend_live_nav import catalog

        return run_collection(**inputs, parents=tuple(sorted(catalog()['parents'])))

    return scheduled_collector(profile, collect, scope=scope, body_error='DIVIDEND_FEE_BODY_ROOT',
                               scope_checker=scope_checker, backoff=True)
