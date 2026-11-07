"""Explicit hooks for a newly verified forward overlay, never import activation.

Install the profile hook before role consumers capture loader aliases. Install
the EID hook on the verified original delegate before the native runtime adds
its reference/fee/source-batch wrappers. Historical files and seals stay intact.
"""
from functools import wraps

from . import fund_product_summary_scope as scope

FUND_HANDLERS=('fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh')
BASE_HANDLERS=frozenset((*FUND_HANDLERS,'bond-quote-refresh','bond-contract-refresh','valuation-risk-refresh'))


def install_profile_loader(profile_module=None):
    """Preserve the cached base module; wrap only its already verified loader."""
    if profile_module is None:
        from pam.config import trial_profile as profile_module
    original=profile_module.load_trial_profile
    if getattr(original,'_pam_product_summary_loader',False):return original
    if not callable(original):raise ValueError('PRODUCT_SUMMARY_FORWARD_LOADER')

    @wraps(original)
    def load(config_root,test_root,*args,**kwargs):
        from .gold_scope import load_from_config as load_gold
        load_gold(config_root)
        from pam.jobs.collection_scope import load_from_config
        load_from_config(config_root)
        from .fund_return_scope import load_from_config as load_returns
        load_returns(config_root)
        from .dividend_live_scope import load_from_config as load_dividend
        load_dividend(config_root)
        from .dividend_return_scope import load_from_config as load_dividend_returns
        load_dividend_returns(config_root)
        profile=original(config_root,test_root,*args,**kwargs)
        scope.load_from_config(config_root,profile=profile)
        return profile
    load._pam_product_summary_loader=True
    profile_module.load_trial_profile=load
    return load


def install_eid_build_adapter(delegate):
    """Replace the original six-key builder before later wrappers capture it.

    This is an explicit builder for the exact forward scope. It neither edits
    the global trial builder nor filters an unexpected handler set into scope.
    """
    original=delegate.build_handlers
    if getattr(original,'_pam_product_summary_eid_builder',False):return original
    if (not callable(original) or getattr(original,'__globals__',None) is not vars(delegate)
            or tuple(delegate.FUND_KEYS)!=FUND_HANDLERS or not callable(delegate.fund_handlers)):
        raise ValueError('EID_FORWARD_ADAPTER_ORDER')

    @wraps(original)
    def build(profile,provider,quote_module):
        if not scope.enabled(profile):return original(profile,provider,quote_module)
        from pam.jobs.trial_runtime import build_trial_handlers
        handlers=build_trial_handlers(profile)
        if type(handlers) is not dict or set(handlers)!=BASE_HANDLERS|{scope.JOB_KEY}:
            raise ValueError('EID_HANDLER_SCOPE')
        # Resolve these at invocation time: the native outer entry replaces
        # fund_handlers with its existing live collector before calling build.
        funds=delegate.fund_handlers(profile)
        if type(funds) is not dict or set(funds)!=set(FUND_HANDLERS):
            raise ValueError('EID_FUND_HANDLER_SCOPE')
        handlers.update(funds)
        handlers['bond-quote-refresh']=provider.quote_handler(profile,quote_module)
        return handlers
    build._pam_product_summary_eid_builder=True
    delegate.build_handlers=build
    return build
