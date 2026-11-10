"""Forward SOURCE05 navigation after, never instead of, the sealed legacy checks."""
from pathlib import Path
import importlib.util
import sys


def install(delegate):
    original=delegate.load_extension
    def load(expected):
        provider,previous=original(expected)
        name='pam.market.quote_navigation'
        if sys.modules.get(name)is not previous:raise ValueError('SOURCE05_PRIOR_MODULE_BINDING')
        here=Path(__file__).resolve().parent
        spec=importlib.util.spec_from_file_location(name,here/'quote_navigation.py')
        current=importlib.util.module_from_spec(spec)
        sys.modules[name]=current
        try:spec.loader.exec_module(current)
        except BaseException:
            sys.modules[name]=previous
            raise
        import pam.market
        pam.market.quote_navigation=current
        return provider,current
    delegate.load_extension=load
