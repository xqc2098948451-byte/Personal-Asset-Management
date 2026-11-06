"""Forward hooks compose with the cached base module and sealed EID delegate."""
import importlib.util
from pathlib import Path
from types import ModuleType,SimpleNamespace

import pytest


def delegate():
    path=Path(__file__).resolve().parents[3]/'ops/server/eid_public_runtime.py'
    spec=importlib.util.spec_from_file_location('_test_original_sealed_eid',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def base_profile_module():
    module=ModuleType('_test_cached_trial_profile')
    module.events=[];module.profile=object()
    exec('''
def validate_code_seal(*args,**kwargs):return 'original-code-seal'
def load_trial_profile(config_root,test_root,**kwargs):
    events.append(('base',config_root,test_root,kwargs))
    return profile
def assert_trial_operation_allowed(config_root,test_root):
    return load_trial_profile(config_root,test_root)
''',module.__dict__)
    return module


def test_cached_base_loader_is_wrapped_without_replacing_its_identity_or_seal(monkeypatch):
    from pam.market import fund_product_summary_entry as entry,fund_product_summary_scope as scope
    cached=base_profile_module();seal=cached.validate_code_seal;old=cached.load_trial_profile
    # The base's other modules keep this exact module object and resolve its
    # loader through the same globals, as trial_v2.old and base guards do.
    consumer=SimpleNamespace(old=cached)
    monkeypatch.setattr(scope,'load_from_config',lambda root,*,profile:cached.events.append(('scope',root,profile)))
    entry.install_profile_loader(cached)
    wrapped=cached.load_trial_profile
    assert wrapped is not old and consumer.old is cached and cached.validate_code_seal is seal
    assert cached.load_trial_profile('/private/config','/private',allow_expired=True) is cached.profile
    assert cached.events==[('base','/private/config','/private',{'allow_expired':True}),('scope','/private/config',cached.profile)]
    cached.events.clear()
    assert cached.assert_trial_operation_allowed('/private/config','/private') is cached.profile
    assert [row[0] for row in cached.events]==['base','scope']
    entry.install_profile_loader(cached)
    assert cached.load_trial_profile is wrapped


def test_invalid_base_profile_never_installs_forward_scope(monkeypatch):
    from pam.market import fund_product_summary_entry as entry,fund_product_summary_scope as scope
    cached=base_profile_module()
    def invalid(*args,**kwargs):raise ValueError('base authority rejected')
    cached.load_trial_profile=invalid
    monkeypatch.setattr(scope,'load_from_config',lambda *args,**kwargs:pytest.fail('invalid base must not enable a scope'))
    entry.install_profile_loader(cached)
    with pytest.raises(ValueError,match='base authority rejected'):cached.load_trial_profile('/config','/root')


def test_eid_adapter_accepts_exact_daily_extension_and_preserves_later_outer_chain(monkeypatch):
    from pam.market import fund_product_summary_entry as entry,fund_product_summary_scope as scope
    from pam.jobs import trial_runtime
    from pam.config.trial_sources import SOURCE_JOB_KEYS
    module=delegate();profile=object();quote_module=object();events=[]
    daily=lambda context:'daily'
    daily._pam_source_batch=True
    root={key:(lambda context,k=key:'root:'+k) for key in entry.BASE_HANDLERS}
    root[scope.JOB_KEY]=daily
    monkeypatch.setattr(scope,'enabled',lambda p=None:p is profile)
    monkeypatch.setattr(trial_runtime,'build_trial_handlers',lambda p:dict(root))
    funds={key:(lambda context,k=key:'fund:'+k) for key in module.FUND_KEYS}
    def current_funds(p):assert p is profile;events.append('live-fund-provider');return funds
    module.fund_handlers=current_funds
    quote=lambda context:'quote'
    provider=SimpleNamespace(quote_handler=lambda p,q:quote if p is profile and q is quote_module else pytest.fail('quote provider changed'))
    entry.install_eid_build_adapter(module)
    inner=module.build_handlers
    # The installed artifact calls the delegate first, then adds the existing
    # reference/fee closures and SOURCE_JOB_KEYS batch guards. Keep that order.
    def wrapped(label,callback):
        def run(context):events.append(label);return callback(context)
        return run
    def current_outer(p,provider,q):
        handlers=inner(p,provider,q)
        handlers['bond-contract-refresh']=wrapped('reference',handlers['bond-contract-refresh'])
        handlers['fund-universe-refresh']=wrapped('platform-fee-closure',handlers['fund-universe-refresh'])
        for key in SOURCE_JOB_KEYS:handlers[key]=wrapped('source-batch:'+key,handlers[key])
        return handlers
    module.build_handlers=current_outer
    handlers=module.build_handlers(profile,provider,quote_module)
    assert set(handlers)==entry.BASE_HANDLERS|{scope.JOB_KEY}
    assert handlers[scope.JOB_KEY] is daily and handlers['valuation-risk-refresh'] is root['valuation-risk-refresh']
    assert handlers['fund-nav-refresh'](None)=='fund:fund-nav-refresh'
    assert handlers['bond-quote-refresh'](None)=='quote'
    assert handlers['bond-contract-refresh'](None)=='root:bond-contract-refresh'
    assert handlers['fund-universe-refresh'](None)=='fund:fund-universe-refresh'
    assert events==['live-fund-provider','source-batch:fund-nav-refresh','source-batch:bond-quote-refresh',
        'source-batch:bond-contract-refresh','reference','source-batch:fund-universe-refresh','platform-fee-closure']


@pytest.mark.parametrize('extra',['unexpected-source','missing-daily'])
def test_eid_adapter_rejects_any_handler_set_other_than_exact_admitted_extension(monkeypatch,extra):
    from pam.market import fund_product_summary_entry as entry,fund_product_summary_scope as scope
    from pam.jobs import trial_runtime
    module=delegate();profile=object()
    root=dict.fromkeys(entry.BASE_HANDLERS,lambda context:None)
    if extra=='unexpected-source':
        root['unexpected-source']=lambda context:None
        root[scope.JOB_KEY]=lambda context:None
    monkeypatch.setattr(scope,'enabled',lambda p=None:True)
    monkeypatch.setattr(trial_runtime,'build_trial_handlers',lambda p:root)
    entry.install_eid_build_adapter(module)
    with pytest.raises(ValueError,match='EID_HANDLER_SCOPE'):module.build_handlers(profile,object(),object())


def test_disabled_forward_scope_preserves_original_eid_builder(monkeypatch):
    from pam.market import fund_product_summary_entry as entry,fund_product_summary_scope as scope
    from pam.jobs import trial_runtime
    module=delegate();original=module.build_handlers
    root=dict.fromkeys(entry.BASE_HANDLERS,lambda context:None)
    monkeypatch.setattr(trial_runtime,'build_trial_handlers',lambda p:dict(root))
    monkeypatch.setattr(scope,'enabled',lambda p=None:False)
    funds={key:object() for key in module.FUND_KEYS};module.fund_handlers=lambda p:funds
    quote=object();provider=SimpleNamespace(quote_handler=lambda p,q:quote)
    entry.install_eid_build_adapter(module)
    actual=module.build_handlers(object(),provider,object())
    assert actual==original(object(),provider,object())
    assert actual['bond-quote-refresh'] is quote


def test_adapter_refuses_installation_after_outer_builder_already_captured_delegate():
    from pam.market import fund_product_summary_entry as entry
    module=delegate();inner=module.build_handlers
    def outer(*args,**kwargs):return inner(*args,**kwargs)
    module.build_handlers=outer
    with pytest.raises(ValueError,match='EID_FORWARD_ADAPTER_ORDER'):entry.install_eid_build_adapter(module)
