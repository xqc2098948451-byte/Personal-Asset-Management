"""Connection functions default deny. Only a bounded service transaction sets a capability."""
from contextlib import contextmanager
from contextvars import ContextVar

_capability = ContextVar("market_capability", default=frozenset())


def allowed(operation, identity):
    return int((operation, identity) in _capability.get())


@contextmanager
def _permit(*operations):
    token = _capability.set(frozenset(operations))
    try:
        yield
    finally:
        _capability.reset(token)
