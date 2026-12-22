"""SQLite-backed EDF send admission shared by isolated workers; no HTTP here."""
from datetime import datetime,timedelta
import random,re,time,uuid

from pam.core.values import require_utc,utc_now
from pam.core.transactions import run_short_write

FLOOR = 5.1
CEILING = 30.0


def _key(host):
    from .funds import NAV_CONTRACTS
    allowed={'eid.csrc.gov.cn','www.chinamoney.com.cn','www.chinabond.com.cn',
        'push2.eastmoney.com','www.sge.com.cn','hq.sinajs.cn'}|{c.spec.host for c in NAV_CONTRACTS.values()}
    from .fund_return_scope import enabled
    from pam.jobs.collection_context import current
    worker=current()
    if worker and worker[0] == 'fund-portfolio':
        from .fund_portfolio_policy import require_live_setting
        from .fund_portfolio_transport import PROFILE_HOST
        require_live_setting()
        allowed.add(PROFILE_HOST)
    if enabled() and worker is not None and worker[0]=='fund-returns':
        allowed|={'workplace.vanguard.com','personal1.vanguard.com','www.invesco.com','dng-api.invesco.com','www.safe.gov.cn'}
    from . import dividend_return_scope
    if dividend_return_scope.enabled() and worker is not None and worker[0]=='dividend-returns':
        allowed|={'www.csindex.com.cn','idmt.chindices.com'}
    from . import calendar_scope
    if calendar_scope.enabled() and worker is not None and worker[0]=='calendar':
        from pam.jobs import weekly_fund_policy as weekly
        from .calendar_contracts import SOURCE_HOSTS
        if weekly.active_at(worker[1]):
            allowed = {host for source in weekly.CALENDAR_SOURCES for host in SOURCE_HOSTS[source]}
        else:
            allowed |= {'www.sse.com.cn','www.nyse.com','www.nasdaqtrader.com','www.cifm.com'}
    if host not in allowed:raise ValueError('COLLECTION_HOST_UNAPPROVED')
    return 'collection-host:'+host


def _stamp(value):
    at=datetime.fromisoformat(value);require_utc(at);return at


def _state(host):
    from pam.jobs.models import SystemSetting
    row=SystemSetting.objects.filter(pk=_key(host)).first()
    value=row.value if row else dict(schema=1,highest=None,next=None,until=None,queue=[])
    if (type(value)is not dict or set(value)-{'interval'}!={'schema','highest','next','until','queue'}or value['schema']!=1
            or type(value['queue'])is not list or len(value['queue'])>64):raise ValueError('COLLECTION_HOST_STATE')
    interval = value.get('interval', FLOOR)
    if type(interval) not in (float, int) or not FLOOR <= interval <= CEILING:
        raise ValueError('COLLECTION_HOST_STATE')
    for key in('highest','next','until'):
        if value[key]is not None:_stamp(value[key])
    seen=set()
    for item in value['queue']:
        if type(item)is not dict or set(item)!={'id','deadline'}or not _valid(item['id'])or item['id']in seen:
            raise ValueError('COLLECTION_HOST_QUEUE')
        _stamp(item['deadline']);seen.add(item['id'])
    return row,value


def _valid(key):return type(key)is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',key)is not None


def _ordered(queue):
    from pam.jobs.collection_context import current
    from pam.jobs.calendar_collection_policy import active_at, enabled
    worker=current()
    # The long fee/report window must not use up a short NAV/metadata window.
    # Equal deadlines retain FIFO order; cadence and spent tickets do not change.
    # Preserve FIFO when replaying slots before an installed policy took effect.
    if worker and enabled() and not active_at(worker[1]):
        return queue
    return sorted(queue, key=lambda item: _stamp(item['deadline']))


def _save(host,row,value):
    from pam.jobs.models import SystemSetting
    if row:
        row.version+=1;row.value=value;row.save(update_fields=['version','value','updated_at'])
    else:SystemSetting.objects.create(key=_key(host),version=1,value=value)


def acquire(host:str,request_key:str,deadline:datetime,*,at=None)->bool:
    _key(host);now=at or utc_now();require_utc(now);require_utc(deadline)
    if not _valid(request_key):raise ValueError('COLLECTION_REQUEST_ID')
    if now>=deadline:return False
    # A denied existing ticket needs no write/lock while the queue is live.
    _,read=_state(host)
    if at is None:now=utc_now();require_utc(now)
    if now>=deadline:return False
    if read['highest']is not None and now<_stamp(read['highest']):raise ValueError('COLLECTION_HOST_CLOCK')
    live=_ordered(read['queue'])
    if (live and all(_stamp(i['deadline'])>now for i in live)and request_key in{i['id']for i in live}
            and (live[0]['id']!=request_key or any(read[k]is not None and now<_stamp(read[k])for k in('next','until')))):
        return False
    def claim():
        row,value=_state(host)
        now=at if at is not None else utc_now();require_utc(now)
        if now>=deadline:return False
        if value['highest']is not None and now<_stamp(value['highest']):raise ValueError('COLLECTION_HOST_CLOCK')
        value['highest']=now.isoformat()
        queue=[i for i in value['queue']if _stamp(i['deadline'])>now]
        if request_key not in {i['id']for i in queue}:
            if len(queue)>=64:raise ValueError('COLLECTION_HOST_QUEUE_FULL')
            queue.append(dict(id=request_key,deadline=deadline.isoformat()))
        queue=_ordered(queue)
        ready=queue[0]['id']==request_key and all(value[k]is None or now>=_stamp(value[k])for k in('next','until'))
        if ready:
            queue.pop(0);value['next']=(now+timedelta(seconds=value.get('interval', FLOOR))).isoformat()
        value['queue']=queue;_save(host,row,value);return ready
    return run_short_write(claim,idempotent=True,max_attempts=3)


def release(host,request_key):
    def cancel():
        row,value=_state(host)
        if row and any(i['id']==request_key for i in value['queue']):
            value['queue']=[i for i in value['queue']if i['id']!=request_key];_save(host,row,value)
    return run_short_write(cancel,idempotent=True,max_attempts=3)


def defer(host,until,*,at=None):
    now=at or utc_now();require_utc(now);require_utc(until)
    if until<now:raise ValueError('COLLECTION_BACKOFF_PAST')
    def save():
        row,value=_state(host)
        now=at if at is not None else utc_now();require_utc(now)
        if value['highest']and now<_stamp(value['highest']):raise ValueError('COLLECTION_HOST_CLOCK')
        value['highest']=now.isoformat()
        value['until']=max(now,until,_stamp(value['until'])if value['until']else until).isoformat()
        _save(host,row,value)
    return run_short_write(save,idempotent=True,max_attempts=3)


def feedback(host, *, congested):
    """Double spacing on loss, subtract one second per successful request."""
    # Avoid a writer transaction for the normal steady state.
    if not congested and _state(host)[1].get('interval', FLOOR) == FLOOR:
        return

    def update():
        row, value = _state(host)
        if not row or not value['next']:
            return
        previous = value.get('interval', FLOOR)
        interval = min(CEILING, previous * 2) if congested else max(FLOOR, previous - 1)
        if interval == previous:
            return
        # Anchor to the latest admission, even when responses arrive out of order.
        value['next'] = (_stamp(value['next']) + timedelta(seconds=interval - previous)).isoformat()
        value['interval'] = interval
        _save(host, row, value)
    return run_short_write(update, idempotent=True, max_attempts=3)


def wait_for_turn(host,deadline,guard):
    key=uuid.uuid4().hex
    try:
        while utc_now()<deadline:
            guard()
            if acquire(host,key,deadline):guard();return
            remaining = (deadline - utc_now()).total_seconds()
            if remaining > 0:
                time.sleep(min(random.uniform(.15, .35), remaining))
        raise ValueError('COLLECTION_SEND_DEADLINE')
    finally:release(host,key)
