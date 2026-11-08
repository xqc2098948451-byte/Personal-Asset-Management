"""Cooperative wall-clock/cancellation bound; inactive for legacy calculators."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from functools import wraps

_budget=ContextVar('bond_calculation_budget',default=None)


def check_budget():
    value=_budget.get()
    if value is not None and (monotonic()>=value[0] or value[1] is not None and value[1]()):
        raise ValueError('TRIAL_DEADLINE')


@contextmanager
def calculation_budget(seconds=5,cancelled=None):
    deadline=monotonic()+min(5,max(0,seconds));current=_budget.get()
    if current is not None:deadline=min(deadline,current[0]);cancelled=cancelled or current[1]
    token=_budget.set((deadline,cancelled))
    try:
        check_budget()
        yield
    finally:_budget.reset(token)


def budgeted(function):
    @wraps(function)
    def run(*args,**kwargs):
        with calculation_budget():return function(*args,**kwargs)
    return run
