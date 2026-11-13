"""Connection functions default deny. Only a bounded service transaction sets a capability."""
from contextlib import contextmanager
from contextvars import ContextVar
from django.db import connection

_capability = ContextVar("market_capability", default=frozenset())


def allowed(operation, identity):
    return int((operation, identity) in _capability.get())


@contextmanager
def _permit(*operations):
    previous = _capability.get()
    active = frozenset(operations)
    postgresql = connection.vendor == "postgresql"
    if postgresql:
        from .postgresql import put_capabilities
        put_capabilities(connection, active)
    token = _capability.set(active)
    try:
        yield
    finally:
        _capability.reset(token)
        if postgresql:
            from psycopg.pq import TransactionStatus
            # An aborted transaction or savepoint rolls back its SET LOCAL value.
            if connection.connection is not None and connection.connection.info.transaction_status == TransactionStatus.INTRANS:
                put_capabilities(connection, previous)
