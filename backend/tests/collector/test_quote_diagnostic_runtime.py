"""The old delegate still verifies its seals, then uses the current capture code."""
import sys
from pathlib import Path
from types import SimpleNamespace,ModuleType

def test_delegate_validation_precedes_explicit_current_navigation_binding(monkeypatch):
    from pam.market.quote_diagnostic_runtime import install
    import pam.market
    prior=ModuleType('old_navigation');calls=[]
    def load(digest):
        calls.append(digest);sys.modules['pam.market.quote_navigation']=prior
        return SimpleNamespace(),prior
    delegate=SimpleNamespace(load_extension=load)
    with monkeypatch.context()as patch:
        patch.setitem(sys.modules,'pam.market.quote_navigation',prior)
        patch.setattr(pam.market,'quote_navigation',prior,raising=False)
        install(delegate);_,module=delegate.load_extension('verified-manifest')
        assert calls==['verified-manifest'] and module is not prior
        assert Path(module.__file__).resolve()==Path(__file__).parents[2]/'pam/market/quote_navigation.py'
        assert sys.modules['pam.market.quote_navigation']is module
