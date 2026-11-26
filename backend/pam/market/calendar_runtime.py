"""Read published calendar revisions; network and persistence stay in the collector."""
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from time import monotonic
from threading import RLock
from contextlib import contextmanager
from contextvars import ContextVar

CACHE_SECONDS=30
_lock=RLock()
_cache=None
_loaded_at=None
_last_error=None
_archive=ContextVar('official_calendar_archive',default=None)
_snapshot_at=ContextVar('official_calendar_snapshot_at',default=None)
_snapshot_calendars=ContextVar('official_calendar_snapshot_calendars',default=None)


class Snapshot(list):pass


@contextmanager
def snapshot_context(at):
    """Bind nested fund/calendar reads to one immutable valuation cutoff."""
    if at is not None:
        from pam.core.values import require_utc
        require_utc(at)
    token=_snapshot_at.set(at)
    cache_token=_snapshot_calendars.set({})
    try:yield
    finally:
        _snapshot_calendars.reset(cache_token)
        _snapshot_at.reset(token)


@contextmanager
def archive_context(objects):
    """History replay uses only objects carried in this archive, never live ORM."""
    rows=Snapshot(objects['market_calendarrevision'].values())
    rows.checks=list(objects['market_calendarcheck'].values())
    for row in rows:
        row._source_documents=[doc for doc in objects['market_calendardocument'].values()
            if str(doc.pk)in row.payload['document_ids']]
    token=_archive.set(rows)
    try:yield
    finally:_archive.reset(token)


def enabled():
    if _archive.get()is not None:return True
    from django.conf import settings
    if settings.ENVIRONMENT == 'formal':
        from pam.jobs.formal_collection_scope import formal_policy_active
        from .calendar_models import CalendarRevision
        from .formal_reference_schedule import deployment_binding

        if formal_policy_active():
            return True
        cache = _snapshot_calendars.get()
        if cache is not None and 'formal-admission' in cache:
            return cache['formal-admission']
        try:
            deployment_binding()
        except (OSError, ValueError, KeyError, TypeError):
            published = False
        else:
            published = CalendarRevision.objects.exists()
        if cache is not None:
            cache['formal-admission'] = published
        return published
    from . import calendar_scope
    return calendar_scope.enabled()


def invalidate():
    global _cache,_loaded_at
    with _lock:_cache=None;_loaded_at=None


def read_revisions(at):
    from .calendar_models import CalendarRevision,CalendarDocument,CalendarCheck
    rows=Snapshot(CalendarRevision.objects.filter(observed_at__lte=at).order_by(
            'calendar_id','year','-observed_at','-id'))
    for row in rows:
        row._source_documents=list(CalendarDocument.objects.filter(pk__in=row.payload['document_ids']))
    rows.checks=list(CalendarCheck.objects.filter(checked_at__lte=at).exclude(status='ATTEMPT').order_by('-checked_at','-id'))
    return rows


def _select(rows,at):
    from .calendar_contracts import CALENDAR_SPECS
    from zoneinfo import ZoneInfo
    selected={}
    for row in sorted(rows,key=lambda r:(r.observed_at,str(r.pk)if hasattr(r,'pk')else''),reverse=True):
        if row.observed_at<=at:selected.setdefault((row.calendar_id,row.year),row)
    result=Snapshot(selected.values());result.unresolved=dict(getattr(rows,'unresolved',{}));seen=set()
    checks=[c for c in getattr(rows,'checks',())if c.checked_at<=at and c.status!='ATTEMPT']
    result.checks=checks
    for check in sorted(checks,key=lambda c:(c.checked_at,str(c.pk)),reverse=True):
        key=(check.source_key,check.request_url,check.request_key)
        if key in seen:continue
        seen.add(key)
        if check.status=='FAILED'and check.reason.startswith('CALENDAR_REVISION_UNRESOLVED:'):
            for target in check.reason.split(':',1)[1].split(','):
                identifier,year=target.split('@')
                if identifier not in CALENDAR_SPECS or CALENDAR_SPECS[identifier][0]!=check.source_key:
                    raise ValueError('CALENDAR_UNRESOLVED_REVISION_IDENTITY')
                day=max(date(int(year),1,1),check.checked_at.astimezone(ZoneInfo(CALENDAR_SPECS[identifier][1])).date())
                result.unresolved[identifier]=min(day,result.unresolved.get(identifier,day))
        if check.status=='FAILED'and check.reason=='CALENDAR_NOTICE_UNRESOLVED':
            for identifier,(source,zone)in CALENDAR_SPECS.items():
                if source==check.source_key:
                    day=check.checked_at.astimezone(ZoneInfo(zone)).date()
                    result.unresolved[identifier]=min(day,result.unresolved.get(identifier,day))
    return result


def _rows():
    global _cache,_loaded_at,_last_error
    now=monotonic()
    if _archive.get()is not None:return _archive.get()
    with _lock:
        if _cache is not None and _loaded_at is not None and 0<=now-_loaded_at<CACHE_SECONDS:
            return _cache
        try:
            rows=read_revisions(datetime.now(timezone.utc))
        except Exception as exc:
            # Serving the last accepted version is distinct from a successful
            # refresh. Never extrapolate coverage after an unavailable read.
            _last_error=type(exc).__name__
            _loaded_at=now
            if _cache is None:_cache=[]
            return _cache
        _cache=rows;_loaded_at=now;_last_error=None
        return rows


def epoch():
    if not enabled():return 'OFFLINE_2026'
    rows=_select(_rows(),datetime.now(timezone.utc))
    identity=sorted(str(row.payload_hash)for row in rows)+sorted(
        f'{key}:{day}'for key,day in getattr(rows,'unresolved',{}).items())
    return sha256('|'.join(identity).encode()).hexdigest()


def _base(identifier, rows):
    from .trading_calendars import CALENDARS,FUND_COMPONENTS,TradingCalendar,CalendarSource
    legacy=CALENDARS.get(identifier)or FUND_COMPONENTS.get(identifier)
    if legacy is None:return None
    selected=[r for r in rows if r.calendar_id==identifier]
    uncertain=getattr(rows,'unresolved',{}).get(identifier)
    if not selected:
        from dataclasses import replace
        return replace(legacy,uncertain_from=uncertain)if uncertain else legacy
    dates=set(legacy.trading_dates);periods=[(legacy.coverage_start,legacy.coverage_end)]
    early=dict(legacy.early_closes);sources=[];versions=[]
    for row in sorted(selected,key=lambda r:r.year):
        value=row.payload
        start=date.fromisoformat(value['coverage_start']);end=date.fromisoformat(value['coverage_end'])
        if value['timezone']!=legacy.timezone or (start,end)!=(date(row.year,1,1),date(row.year,12,31)):
            raise ValueError('CALENDAR_RUNTIME_REVISION_IDENTITY')
        closed=set(map(date.fromisoformat,value['closed_dates']))
        opens=set(map(date.fromisoformat,value['open_dates']))
        if closed&opens:raise ValueError('CALENDAR_RUNTIME_CONFLICT')
        dates={d for d in dates if d.year!=row.year}
        dates.update(start+timedelta(days=i)for i in range((end-start).days+1)
            if ((start+timedelta(days=i)).weekday()<5 or start+timedelta(days=i)in opens)
            and start+timedelta(days=i)not in closed)
        early={d:t for d,t in early.items()if d.year!=row.year}
        early.update({date.fromisoformat(d):time.fromisoformat(t)for d,t in value['early_closes'].items()})
        periods.append((start,end));versions.append(str(row.payload_hash))
        for document in getattr(row,'_source_documents',()):
            meta=next((m for m in document.metadata if m['calendar_id']==identifier and m['year']==row.year),{})
            publication=meta.get('published_on')
            sources.append(CalendarSource(document.request_url,
                date.fromisoformat(publication)if publication else None,document.captured_at.date(),
                'Official published calendar revision '+str(row.year)))
    if not sources:sources=list(legacy.sources)
    return TradingCalendar(identifier,'LIVE-'+sha256('|'.join(versions).encode()).hexdigest()[:24],
        legacy.group,legacy.market,legacy.timezone,frozenset(dates),min(p[0]for p in periods),
        max(p[1]for p in periods),tuple(dict.fromkeys(sources)),fund_code=legacy.fund_code,
        early_closes=tuple(sorted(early.items())),coverage_periods=tuple(sorted(set(periods))),uncertain_from=uncertain)


def resolve(identifier,*,at=None,fresh=False):
    if at is None:at=_snapshot_at.get()
    cache=_snapshot_calendars.get()
    if cache is None or fresh:return _resolve(identifier,at=at,fresh=fresh)
    key=(identifier,at)
    if key not in cache:cache[key]=_resolve(identifier,at=at,fresh=False)
    return cache[key]


def _resolve(identifier,*,at=None,fresh=False):
    from .trading_calendars import CALENDARS,intersect_calendars
    if not enabled():return CALENDARS.get(identifier)
    if at is not None:
        if at.tzinfo is None:raise ValueError('CALENDAR_EXPLICIT_INSTANT')
        raw=(_archive.get()if _archive.get()is not None else read_revisions(at))if fresh else _rows()
        rows=_select(raw,at)
    else:rows=_select(_rows(),datetime.now(timezone.utc))
    aliases={'cn_fund_subscription':'cn_sse','cn_sse_fund_subscription':'cn_sse'}
    if identifier in aliases:
        from dataclasses import replace
        legacy=CALENDARS[identifier];base=_base(aliases[identifier],rows)
        return replace(base,identifier=identifier,group=legacy.group,market=legacy.market)
    if identifier=='cn_sge_fund_subscription':
        parts=(_base('cn_sse',rows),_base('cn_sge',rows))
    elif identifier in ('fund_017641_subscription','fund_019172_subscription'):
        code=identifier.split('_')[1]
        parts=(_base('cn_sse',rows),_base('us_nyse'if code=='017641'else'us_nasdaq',rows),
            _base('fund_'+code+'_extra_closures',rows))
    else:return _base(identifier,rows)
    legacy=CALENDARS[identifier]
    # An unpublished component year remains outside the intersection's coverage.
    return intersect_calendars(identifier,'LIVE-'+sha256('|'.join(p.version for p in parts).encode()).hexdigest()[:24],
        parts,group=legacy.group,market=legacy.market,timezone=legacy.timezone,fund_code=legacy.fund_code)


def status():
    return dict(enabled=enabled(),epoch=epoch(),cache_max_age_seconds=CACHE_SECONDS,
        read_error=_last_error,last_read_succeeded=_last_error is None)
