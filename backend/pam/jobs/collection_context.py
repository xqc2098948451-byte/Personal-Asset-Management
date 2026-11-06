"""Per-worker capability, independent of each collector's mutable batch fields."""
from contextlib import contextmanager
from contextvars import ContextVar
from pam.core.values import require_utc,utc_now

_current=ContextVar('collection_context',default=None)


@contextmanager
def worker_context(lane,slot,until,guard):
    from .collection_schedule import LANES
    if lane not in LANES or _current.get()is not None or not callable(guard):raise ValueError('COLLECTION_CONTEXT')
    require_utc(slot);require_utc(until)
    token=_current.set((lane,slot,until,guard))
    try:yield
    finally:_current.reset(token)


def current():return _current.get()


def check():
    value=current()
    if value is None:return
    _,slot,until,guard=value
    if not slot<=utc_now()<until:raise ValueError('COLLECTION_WORKER_EXPIRED')
    guard()


def wait_for_host(host,guard):
    value=current()
    if value is None:return
    from pam.market.host_admission import wait_for_turn
    check();wait_for_turn(host,value[2],lambda:(check(),guard()))
