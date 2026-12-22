"""Per-worker capability, independent of each collector's mutable batch fields."""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from pam.core.values import require_utc,utc_now

COMMIT_RESERVE = .25
_resources = ContextVar('collection_resources', default=None)


_slot_requests = ContextVar('slot_requests', default=None)


class SlotRequests:
    def __init__(self, limit, totals=None, *, on_send=None):
        self.limit = limit
        self.totals = totals
        self.on_send = on_send
        self.used = 0

    def charge(self):
        if self.used >= self.limit:
            raise ValueError('COLLECTION_REQUEST_BUDGET')
        if self.on_send:
            self.on_send()
        self.used += 1
        if self.totals is not None:
            self.totals['attempted'] += 1

    @contextmanager
    def request(self):
        # Reserve the first attempt here, including for injected transports.
        self.charge()
        token = _slot_requests.set(self)
        try:
            yield
        finally:
            _slot_requests.reset(token)


def retry_available():
    budget = _slot_requests.get()
    return budget is None or budget.used < budget.limit


def charge_retry():
    budget = _slot_requests.get()
    if budget is not None:
        budget.charge()


def worker_client(key, factory):
    resources = _resources.get()
    if resources is None:
        return None
    stack, clients = resources
    if key not in clients:
        clients[key] = stack.enter_context(factory())
    return clients[key]


_current=ContextVar('collection_context',default=None)


@contextmanager
def worker_context(lane,slot,until,guard):
    from .collection_schedule import LANES
    if lane not in LANES or _current.get()is not None or not callable(guard):raise ValueError('COLLECTION_CONTEXT')
    require_utc(slot);require_utc(until)
    token=_current.set((lane,slot,until,guard))
    with ExitStack() as stack:
        resources = _resources.set((stack, {}))
        try:
            yield
        finally:
            _resources.reset(resources)
            _current.reset(token)


def current():return _current.get()


def check():
    value=current()
    if value is None:return
    _,slot,until,guard=value
    if not slot<=utc_now()<until:raise ValueError('COLLECTION_WORKER_EXPIRED')
    guard()


def remaining_seconds(*,reserve=0.0):
    """Remaining existing capability, never a new or extended authority."""
    if type(reserve)not in(int,float) or reserve<0:raise ValueError('COLLECTION_TIME_RESERVE')
    value=current()
    if value is None:return None
    check()
    remaining=(value[2]-utc_now()).total_seconds()-reserve
    if remaining<=0:raise ValueError('COLLECTION_WORKER_EXPIRED')
    return remaining


def wait_for_host(host,guard):
    value=current()
    if value is None:return
    from datetime import timedelta
    from pam.market.host_admission import wait_for_turn, feedback
    from .collection_diagnostics import stage
    with stage('queue'):
        remaining_seconds(reserve=COMMIT_RESERVE)
        wait_for_turn(host,value[2]-timedelta(seconds=COMMIT_RESERVE),lambda:(check(),guard()))
    return lambda congested: feedback(host, congested=congested)
