"""One reviewed, real-UTC initial activity. No scheduler registration or retries."""
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import re

from pam.core.values import require_utc, utc_now
from pam.core.transactions import run_short_write
from pam.jobs.collection_scope import encoded
from . import gold_scope
from .gold_catalog import catalog

KEY='gold-initial-v1'
_current=ContextVar('gold_initial_activity',default=None)
_validation=ContextVar('gold_initial_validation',default=None)


@dataclass(frozen=True)
class InitialActivity:
    start: datetime
    deadline: datetime
    codes: tuple[str,...]
    eid_requests: int
    benchmark_requests: int
    max_bytes: int
    max_pdfs: int
    authority_sha256: str

    def __post_init__(self):
        from pam.jobs.calendar_collection_policy import TRIAL_END
        require_utc(self.start);require_utc(self.deadline)
        if not 0<(self.deadline-self.start).total_seconds()<=3000 or self.deadline>TRIAL_END:
            raise ValueError('GOLD_INITIAL_WINDOW')
        if (type(self.codes)is not tuple or not self.codes or self.codes!=tuple(sorted(set(self.codes)))
                or not set(self.codes)<=set(catalog()['shares'])):
            raise ValueError('GOLD_INITIAL_CODES')
        for value,maximum in ((self.eid_requests,133),(self.benchmark_requests,4),
                (self.max_bytes,256*1024*1024),(self.max_pdfs,79)):
            if type(value)is not int or not 0<=value<=maximum:raise ValueError('GOLD_INITIAL_BUDGET')
        if not self.eid_requests or not self.max_bytes or re.fullmatch('[a-f0-9]{64}',self.authority_sha256)is None:
            raise ValueError('GOLD_INITIAL_AUTHORITY')

    @property
    def parents(self):
        return tuple(sorted({catalog()['shares'][c]['parent_code']for c in self.codes}))

    def manifest(self):
        return dict(kind='PAMGoldInitialV1',schema_version=1,start_utc=self.start.isoformat(),
            deadline_utc=self.deadline.isoformat(),codes=list(self.codes),parents=list(self.parents),
            eid_requests=self.eid_requests,benchmark_requests=self.benchmark_requests,
            max_bytes=self.max_bytes,max_pdfs=self.max_pdfs,authority_sha256=self.authority_sha256,
            scope_sha256=catalog()['scope_sha256'],source_hosts=['eid.csrc.gov.cn','www.sge.com.cn'])


class BudgetStop(RuntimeError):pass


class Budget:
    def __init__(self,activity):
        self.activity=activity;self.requests=0;self.benchmark_requests=0;self.bytes=0;self.pdfs=0
        self.seen=set()
    def request(self,benchmark=False):
        field='benchmark_requests' if benchmark else 'requests'
        limit=self.activity.benchmark_requests if benchmark else self.activity.eid_requests
        if getattr(self,field)>=limit:raise BudgetStop('GOLD_INITIAL_REQUEST_BUDGET')
        setattr(self,field,getattr(self,field)+1)
    def body(self,body):
        self.bytes+=len(body)
        if self.bytes>self.activity.max_bytes:raise BudgetStop('GOLD_INITIAL_BYTES_BUDGET')
    def cached(self,body):
        identity=sha256(body).hexdigest()
        if identity not in self.seen:
            self.body(body);self.seen.add(identity)
    def response(self,body,before):
        if self.bytes==before:self.body(body)
        self.seen.add(sha256(body).hexdigest())
    def pdf(self):
        if self.pdfs>=self.activity.max_pdfs:raise BudgetStop('GOLD_INITIAL_PDF_BUDGET')
        self.pdfs+=1


def current():return _current.get()


class BudgetStore:
    def __init__(self,store,budget):self.store=store;self.budget=budget
    def __getattr__(self,name):return getattr(self.store,name)
    def read(self,identity):
        body=self.store.read(identity)
        self.budget.cached(body)
        return body


def from_manifest(value):
    activity=InitialActivity(datetime.fromisoformat(value['start_utc']),datetime.fromisoformat(value['deadline_utc']),
        tuple(value['codes']),value['eid_requests'],value['benchmark_requests'],value['max_bytes'],
        value['max_pdfs'],value['authority_sha256'])
    if encoded(value)!=encoded(activity.manifest()):raise ValueError('GOLD_INITIAL_MANIFEST')
    return activity


@contextmanager
def validation_activity(value):
    activity=from_manifest(value) if value is not None else None
    token=_validation.set(activity)
    try:yield
    finally:_validation.reset(token)


def attempt_deadline(slot):
    activity=current().activity if current() else _validation.get()
    return activity.deadline if activity is not None and slot==activity.start else None


def require_live_setting(activity):
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(pk=KEY).first()
    if row is None or row.version!=1 or encoded(row.value)!=encoded(activity.manifest()):
        raise ValueError('GOLD_INITIAL_SETTING')


def run_initial(activity,*,store,owners,guard,write_guard,transport=None):
    """Caller supplies reviewed stop/fence/authority guards; all three collectors share one budget."""
    from pam.jobs.models import SystemSetting
    from pam.jobs.collection_context import worker_context
    from .fund_return_models import FundReturnAttempt,FundReturnResult
    from . import gold_collectors
    if type(activity)is not InitialActivity or current()is not None or not callable(guard)or not callable(write_guard):
        raise ValueError('GOLD_INITIAL_CONTEXT')
    activity.__post_init__()
    def check_window():
        if not gold_scope.active_at(activity.start) or not activity.start<=utc_now()<activity.deadline:
            raise ValueError('GOLD_INITIAL_EXPIRED')
    def check():
        guard();gold_scope.recheck_config();gold_scope.require_live_setting()
        require_live_setting(activity);check_window()
    def claim():
        write_guard();gold_scope.require_live_setting();require_live_setting(activity);check_window()
        if FundReturnAttempt.objects.filter(request_key='gold-initial/once').exists():
            raise ValueError('GOLD_INITIAL_SPENT')
        return FundReturnAttempt.objects.create(request_key='gold-initial/once',slot_at=activity.start,claimed_at=utc_now())
    # Check spent first even after expiry; a changed reviewed manifest cannot create a second attempt.
    if FundReturnAttempt.objects.filter(request_key='gold-initial/once').exists():raise ValueError('GOLD_INITIAL_SPENT')
    check()
    attempt=run_short_write(claim)
    budget=Budget(activity);token=_current.set(budget)
    results={};reason=None
    try:
        with worker_context('gold-returns',activity.start,activity.deadline,check):
            args=dict(slot=activity.start,store=BudgetStore(store,budget),guard=check,write_guard=write_guard,transport=transport)
            results['fees']=gold_collectors.run_fees(**args)
            results['returns']=gold_collectors.run_returns(**args)
            results['nav']=gold_collectors.run_nav(**args,owners=owners)
    except BudgetStop as exc:
        reason=str(exc)
    finally:
        _current.reset(token)
        failed=reason is not None or len(results)!=3 or any(r['failed']for r in results.values())
        def finish():
            write_guard()
            FundReturnResult.objects.create(attempt=attempt,status='FAILED' if failed else 'SUCCEEDED',
                reason='FUND_RETURN_GOLD_INITIAL_FAILED' if failed else 'FUND_RETURN_GOLD_INITIAL_CHECKED',completed_at=utc_now())
            SystemSetting.objects.create(key=KEY+'/receipt',version=1,value=dict(
                manifest_sha256=sha256(encoded(activity.manifest())).hexdigest(),
                requests=budget.requests,benchmark_requests=budget.benchmark_requests,bytes=budget.bytes,
                pdfs=budget.pdfs,failed=failed,reason=reason,results=results))
        run_short_write(finish)
    return dict(requests=budget.requests,benchmark_requests=budget.benchmark_requests,
        bytes=budget.bytes,pdfs=budget.pdfs,reason=reason,results=results)
