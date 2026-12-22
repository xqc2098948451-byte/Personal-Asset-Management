"""Closed immutable source receipts; business success is checked against SQLite."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from pam.core.transactions import run_short_write
from .contracts import canonical
from .official_profiles import QUOTE_SOURCE_PROFILES, QUOTE_SOURCE_VERSION

SOURCES = frozenset(('SOURCE01', 'SOURCE02', 'SOURCE04', 'SOURCE06', *QUOTE_SOURCE_PROFILES))
STATUSES = frozenset(('ARCHIVED_ACCEPTED', 'UNCHANGED_RECONFIRMED', 'PUBLISHED', 'PARTIAL', 'FAILED', 'SKIPPED'))
FIELDS = frozenset('schema_version source_id run_id attempt status attempted_at checked_at captured_at business_dates counts evidence_refs publication_refs reason items'.split())
REQUEST_FIELDS = frozenset('evidence_id request_sha256 kind code start end offset scheme'.split())
ITEM_FIELDS = frozenset('code status business_date evidence_refs publication_refs reason'.split())
MAX_REPORT = 512 * 1024


class BudgetUnavailable(ValueError):
    """A valid lower daily/hourly/backoff/window limit has no opportunity now."""


def make_collection_report(context, source_id, status, *, attempted_at, checked_at=None, captured_at=None,
                           business_dates=(), counts=None, evidence_refs=(), publication_refs=(), reason='', items=(), requests=(),
                           quote_capture=None):
    def stamp(value):
        if value is None: return None
        require_utc(value); return value.isoformat()
    return dict(schema_version=2, source_id=source_id, run_id=str(context.ref.run_id), attempt=context.ref.attempt,
        status=status, attempted_at=stamp(attempted_at), checked_at=stamp(checked_at), captured_at=stamp(captured_at),
        business_dates=sorted(set(d.isoformat() if type(d) is date else d for d in business_dates)),
        counts=counts or dict(requested=0, received=0, published=0, failed=0), evidence_refs=list(map(str, evidence_refs)),
        publication_refs=list(publication_refs), reason=reason, items=list(items), requests=list(requests), quote_capture=quote_capture)


def _directory(profile):
    root = Path(getattr(profile, 'data_root', profile)).absolute() / 'source-collection'
    if any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError('Source report symlink rejected.')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _write_new(path, raw):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())


def _bounded(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_REPORT:
        raise ValueError('Bounded regular source receipt required.')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise ValueError('Duplicate receipt key.')
            result[key] = value
        return result
    return json.loads(path.read_bytes(), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite receipt.')))


def claim_collection_batch(profile, source_id, run_id, now, *, max_per_day=12):
    """Spend one whole-source hourly opportunity before any of its requests.

    A retry cannot escape the spent slot after a partial wire batch. The sole
    scheduler admits the canonical slot with its existing 900-second grace.
    """
    require_utc(now)
    if (source_id not in SOURCES or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', str(run_id))
        or type(max_per_day) is not int or not 1 <= max_per_day <= 12):
        raise ValueError('SOURCE_BUDGET')
    local = now.astimezone(ZoneInfo('Asia/Shanghai'))
    from pam.jobs.collection_context import current
    from pam.jobs.collection_schedule import (ANNOUNCEMENT_EXPANSION_DATE, ANNOUNCEMENT_GROUP_LANES,
                                               ANNOUNCEMENT_LANES, ROLLING_ANNOUNCEMENT_TIMES,
                                               WEEKDAY_NAV_CATCHUP, WEEKDAY_NAV_TIMES, eligible, slots)
    from pam.jobs.weekly_fund_policy import staggered_active_at
    worker=current()
    scheduled=worker is not None
    if scheduled:
        expected = {'SOURCE01': ('fund-nav',), 'SOURCE02': ('fund-metadata',),
                    'SOURCE04': ANNOUNCEMENT_LANES}
        if worker[0] not in expected.get(source_id, ()) or not eligible(worker[0],worker[1],now):
            raise BudgetUnavailable('SOURCE_BUDGET')
    elif not 8 <= local.hour <= 19: raise BudgetUnavailable('SOURCE_BUDGET')
    # The profile argument preserves the shared runtime interface. SQLite alone
    # owns opportunities; receipt files never authorize a subsequent wire call.
    from pam.jobs.models import SystemSetting
    key = 'source-collection-budget:' + source_id
    scheduled_max = (len(WEEKDAY_NAV_TIMES['fund-nav']) + len(WEEKDAY_NAV_CATCHUP)
                     if scheduled and source_id == 'SOURCE01' and staggered_active_at(worker[1]) else 5)
    maximum = min(max_per_day, scheduled_max if scheduled else 1 if source_id == 'SOURCE06' else 12)
    if scheduled and source_id == 'SOURCE04':
        lane = worker[0]
        expanded = local.date() >= ANNOUNCEMENT_EXPANSION_DATE
        if lane in ROLLING_ANNOUNCEMENT_TIMES or expanded and lane in ANNOUNCEMENT_GROUP_LANES.values():
            key += ':' + lane
            windows = slots(lane, local.date()) if expanded else ROLLING_ANNOUNCEMENT_TIMES[lane]
            maximum = min(max_per_day, len(windows))
    def claim():
        row = SystemSetting.objects.filter(pk=key).first()
        value = _budget_value(row.value if row else None)
        highest = _stamp(value['highest_utc'])
        last = _stamp(value['last_claimed_at'])
        if highest and now < highest: raise ValueError('SOURCE_BUDGET_CLOCK')
        if _stamp(value['backoff_until']) and now < _stamp(value['backoff_until']): raise BudgetUnavailable('SOURCE_BUDGET_BACKOFF')
        if not scheduled and last and now-last < timedelta(hours=1): raise BudgetUnavailable('SOURCE_BUDGET_INTERVAL')
        day = local.date().isoformat()
        if value['day'] != day:
            value.update(day=day, hours=[], run_ids=[])
        if (len(value['hours']) >= maximum or local.hour in value['hours'] or str(run_id) in value['run_ids']):
            raise BudgetUnavailable('SOURCE_BUDGET')
        value.update(highest_utc=now.isoformat(), last_claimed_at=now.isoformat())
        value['hours'].append(local.hour); value['run_ids'].append(str(run_id))
        if row:
            if SystemSetting.objects.filter(pk=key, version=row.version).update(value=value, version=row.version+1) != 1:
                raise ValueError('SOURCE_BUDGET_CAS')
        else: SystemSetting.objects.create(key=key, version=1, value=value)
        return dict(source_id=source_id, day=day, hour=local.hour, run_id=str(run_id))
    return run_short_write(claim, idempotent=True, max_attempts=3)


def _stamp(value):
    if value is None: return None
    parsed = datetime.fromisoformat(value); require_utc(parsed); return parsed


def _budget_value(value):
    if value is None:
        return dict(schema_version=1, day=None, hours=[], run_ids=[], highest_utc=None,
                    last_claimed_at=None, backoff_until=None)
    from pam.jobs.collection_schedule import SHANGHAI
    from pam.jobs.weekly_fund_policy import STAGGERED_EFFECTIVE_FROM

    first_staggered_day = STAGGERED_EFFECTIVE_FROM.astimezone(SHANGHAI).date().isoformat()
    max_hour = 23 if isinstance(value, dict) and isinstance(value.get('day'), str) and value['day'] >= first_staggered_day else 22
    if (type(value) is not dict or set(value) != {'schema_version', 'day', 'hours', 'run_ids', 'highest_utc', 'last_claimed_at', 'backoff_until'}
        or type(value['schema_version']) is not int or value['schema_version'] != 1 or type(value['hours']) is not list or type(value['run_ids']) is not list
        or len(value['hours']) != len(value['run_ids']) or len(value['hours']) > 12
        or any(type(hour) is not int or not 8 <= hour <= max_hour for hour in value['hours'])
        or len(set(value['hours'])) != len(value['hours']) or len(set(value['run_ids'])) != len(value['run_ids'])
        or any(type(run) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', run) for run in value['run_ids'])):
        raise ValueError('SOURCE_BUDGET_STATE')
    if value['day'] is not None: date.fromisoformat(value['day'])
    for key in ('highest_utc', 'last_claimed_at', 'backoff_until'): _stamp(value[key])
    if value['hours']:
        last = _stamp(value['last_claimed_at'])
        if (value['day'] is None or last is None or _stamp(value['highest_utc']) != last
            or last.astimezone(ZoneInfo('Asia/Shanghai')).date().isoformat() != value['day']
            or last.astimezone(ZoneInfo('Asia/Shanghai')).hour != value['hours'][-1]
            or value['hours'] != sorted(value['hours'])):
            raise ValueError('SOURCE_BUDGET_STATE')
    elif value['day'] is not None or value['highest_utc'] is not None or value['last_claimed_at'] is not None:
        raise ValueError('SOURCE_BUDGET_STATE')
    return json.loads(canonical(value))


def defer_collection_source(profile, source_id, until):
    require_utc(until)
    if source_id not in SOURCES: raise ValueError('SOURCE_BUDGET')
    from pam.jobs.models import SystemSetting
    key = 'source-collection-budget:' + source_id
    def defer():
        row = SystemSetting.objects.filter(pk=key).first()
        value = _budget_value(row.value if row else None)
        previous = _stamp(value['backoff_until'])
        value['backoff_until'] = max(until, previous or until).isoformat()
        if row:
            if SystemSetting.objects.filter(pk=key, version=row.version).update(value=value, version=row.version+1) != 1:
                raise ValueError('SOURCE_BUDGET_CAS')
        else: SystemSetting.objects.create(key=key, version=1, value=value)
    return run_short_write(defer, idempotent=True, max_attempts=3)


EID_HOST_BUDGET_KEY = 'source-collection-host:eid.csrc.gov.cn'


def _host_state(value):
    if (type(value) is not dict or set(value) != {'schema_version', 'highest_utc', 'until'}
        or type(value['schema_version']) is not int or value['schema_version'] != 1
        or _stamp(value['highest_utc']) is None or _stamp(value['until']) is None
        or _stamp(value['until']) < _stamp(value['highest_utc'])):
        raise ValueError('SOURCE_BUDGET_HOST_STATE')
    return value


def assert_eid_host_available(now):
    """Check shared EID cooldowns, including security and Retry-After debt."""
    from pam.jobs.models import SystemSetting
    require_utc(now)
    row = SystemSetting.objects.filter(pk=EID_HOST_BUDGET_KEY).first()
    if row is None: return
    value = _host_state(row.value)
    if now < _stamp(value['highest_utc']): raise ValueError('SOURCE_BUDGET_HOST_CLOCK')
    if now < _stamp(value['until']): raise BudgetUnavailable('SOURCE_BUDGET_HOST_BACKOFF')


def cool_down_eid_host(now, until=None):
    # The same atomic max preserves any longer concurrent security refusal.
    return defer_eid_host(now, max(now + timedelta(seconds=240), until or now))


def defer_eid_host(now, until):
    from pam.jobs.models import SystemSetting
    require_utc(now); require_utc(until)
    if until < now: raise ValueError('SOURCE_BUDGET_HOST_STATE')
    def defer():
        row = SystemSetting.objects.filter(pk=EID_HOST_BUDGET_KEY).first()
        value = _host_state(row.value) if row else None
        if value and now < _stamp(value['highest_utc']): raise ValueError('SOURCE_BUDGET_HOST_CLOCK')
        payload = dict(schema_version=1, highest_utc=now.isoformat(),
            until=max(until, _stamp(value['until']) if value else until).isoformat())
        if row:
            if SystemSetting.objects.filter(pk=row.pk, version=row.version).update(value=payload, version=row.version+1) != 1:
                raise ValueError('SOURCE_BUDGET_HOST_CAS')
        else: SystemSetting.objects.create(key=EID_HOST_BUDGET_KEY, version=1, value=payload)
    return run_short_write(defer, idempotent=True, max_attempts=3)


def _refs(evidence_refs, publication_refs, source_id):
    from .models import (RawMarketEvidence, Observation, FundUniverseSnapshot, PurchaseConstraintObservation,
                         BondInstrumentRevision, BondQuoteSnapshot, BondReferenceSnapshot, FundDisclosure)
    models = dict(nav=Observation, universe=FundUniverseSnapshot, constraint=PurchaseConstraintObservation,
                  bond_contract=BondInstrumentRevision, bond_quote=BondQuoteSnapshot,bond_reference=BondReferenceSnapshot,
                  fund_disclosure=FundDisclosure)
    if type(evidence_refs) is not list or len(evidence_refs) > 1024 or len(set(evidence_refs)) != len(evidence_refs):
        raise ValueError('Invalid source evidence references.')
    for identity in evidence_refs:
        UUID(identity)
        evidence = RawMarketEvidence.objects.select_related('body', 'source').get(pk=identity)
        evidence.clean()
        if evidence.body.availability != 'PRESENT': raise ValueError('Source receipt lost evidence body.')
        if evidence.source.identifier in QUOTE_SOURCE_PROFILES and evidence.source.identifier != source_id:
            raise ValueError('Quote evidence source mismatch.')
    if type(publication_refs) is not list or len(publication_refs) > 1024:
        raise ValueError('Invalid source publication references.')
    business_dates = set()
    for ref in publication_refs:
        if type(ref) is not dict or set(ref) != {'kind', 'id'} or ref['kind'] not in models:
            raise ValueError('Unknown publication reference.')
        UUID(ref['id'])
        row = models[ref['kind']].objects.get(pk=ref['id']); row.clean()
        if ref['kind'] == 'bond_quote' and row.source.identifier != source_id:
            raise ValueError('Quote publication source mismatch.')
        if ref['kind']=='bond_reference':continue  # Observed time is not a source business date.
        field = dict(nav='as_of_date', universe='publication_version_date', constraint='source_date',
                     bond_contract='document_date', bond_quote='quote_date', fund_disclosure='source_date')[ref['kind']]
        day = getattr(row, field)
        if day is not None: business_dates.add(day.isoformat())
    return business_dates


def _requests(report):
    from .eid_transport import EIDRequest, LiveEIDRequest
    from .confirmed_funds import _eid_spec, PARSER_VERSION, CONTRACT_VERSION
    from .models import RawMarketEvidence
    requests = report.get('requests', [])
    if type(requests) is not list or len(requests) > 1024:
        raise ValueError('Bounded typed source requests required.')
    witnessed = set()
    for value in requests:
        if type(value) is not dict or set(value) != REQUEST_FIELDS or value['scheme'] not in ('http', 'https'):
            raise ValueError('Closed EID request context required.')
        evidence = RawMarketEvidence.objects.select_related('source').get(pk=value['evidence_id'])
        live = evidence.source.identifier.startswith(('eid-live-','official-live-nav-'))
        request_type = LiveEIDRequest if live else EIDRequest
        request = request_type(value['kind'], value['code'], date.fromisoformat(value['start']) if value['start'] else None,
            date.fromisoformat(value['end']) if value['end'] else None, value['offset'])
        if live and request.kind == 'fc' and request.digest != value['request_sha256']:
            request = LiveEIDRequest.umbrella(request.code, request.start, request.end, request.offset)
        if (request.digest != value['request_sha256'] or value['evidence_id'] not in report['evidence_refs']
            or request.kind not in {'SOURCE01': ('nav', 'detail'), 'SOURCE02': ('detail',), 'SOURCE04': ('fc','document')}.get(report['source_id'], ())):
            raise ValueError('EID request hash/source boundary mismatch.')
        if live:
            from .fund_live_collectors import validate_live_request_binding
            validate_live_request_binding(evidence, request, report['source_id'])
            witnessed.add(value['evidence_id']); continue
        identifier = {'nav': 'eid-nav-', 'detail': 'eid-detail-', 'fc': 'eid-fc-'}[request.kind] + request.code
        from dataclasses import asdict
        spec = asdict(_eid_spec(identifier, request.path)); spec['paths'] = list(spec['paths']); spec['mime_types'] = list(spec['mime_types'])
        if (evidence.source.spec != spec or evidence.request_path != request.path
            or evidence.parser_version != (PARSER_VERSION if request.kind == 'nav' else CONTRACT_VERSION)):
            raise ValueError('EID request/raw source identity mismatch.')
        witnessed.add(value['evidence_id'])
    if report['schema_version'] == 2:
        from django.db.models import Q
        eid = set(RawMarketEvidence.objects.filter(Q(source__identifier__startswith='eid-') |
                  Q(source__identifier__startswith='official-live-nav-'),pk__in=report['evidence_refs'])
                  .values_list('pk', flat=True))
        if {str(identity) for identity in eid} != witnessed:
            raise ValueError('EID source requests are incomplete.')


def _quote_capture(report):
    value = report.get('quote_capture')
    if value is None: return
    from .quote_capture import OFFICIAL_UI_URL, quote_title_pattern
    from .models import RawMarketEvidence, BondQuoteSnapshot
    fields = {'schema_version', 'query_identity', 'response_identity', 'network_request_id', 'fetch_request_id',
              'page_url', 'title', 'selected_date', 'trader_code', 'raw_sha256', 'captured_at', 'row_count', 'sha256'}
    profile = QUOTE_SOURCE_PROFILES.get(report['source_id'])
    if (profile is None or type(value) is not dict or set(value) != fields
        or type(value['schema_version']) is not int or value['schema_version'] != 1
        or value['page_url'] != OFFICIAL_UI_URL or value['trader_code'] != profile.trader_code
        or type(value['row_count']) is not int or not 0 <= value['row_count'] <= 10000
        or type(value['query_identity']) is not str or not 0 < len(value['query_identity']) <= 128
        or value['response_identity'] != value['query_identity']
        or not re.fullmatch('[0-9a-f]{64}', value['raw_sha256'])
        or value['sha256'] != sha256(canonical({k: v for k, v in value.items() if k != 'sha256'}).encode()).hexdigest()):
        raise ValueError('Closed same-query quote capture required.')
    for field in ('network_request_id', 'fetch_request_id'):
        if type(value[field]) is not str or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value[field]):
            raise ValueError('Actual bounded quote wire identities required.')
    title = re.fullmatch(quote_title_pattern(profile), value['title'])
    if title is None or date(*map(int, title.groups())).isoformat() != value['selected_date']:
        raise ValueError('Quote UI title day mismatch.')
    captured = _stamp(value['captured_at'])
    if captured is None or captured != _stamp(report['captured_at']): raise ValueError('Quote capture time mismatch.')
    evidence = list(RawMarketEvidence.objects.filter(pk__in=report['evidence_refs'], content_hash=value['raw_sha256'],
        source__identifier=profile.source_id, source__version=QUOTE_SOURCE_VERSION, fetched_at=captured))
    if not evidence: raise ValueError('Quote capture raw identity missing.')
    snapshots = [r['id'] for r in report['publication_refs'] if r['kind'] == 'bond_quote']
    for snapshot in BondQuoteSnapshot.objects.filter(pk__in=snapshots).select_related('source'):
        if (snapshot.source.identifier, snapshot.source.version) != (profile.source_id, QUOTE_SOURCE_VERSION):
            raise ValueError('Quote capture publication source mismatch.')
        if report['status']=='UNCHANGED_RECONFIRMED' and report['counts']['published']==0:
            from .bond_quote_store import validate_complete
            validate_complete(snapshot)
            if snapshot.quote_date.isoformat()!=value['selected_date'] or snapshot.raw_evidence.content_hash!=value['raw_sha256']:
                raise ValueError('Unchanged quote check differs from current raw/date.')
            continue
        if (snapshot.raw_evidence_id not in {e.pk for e in evidence} or snapshot.quote_date.isoformat() != value['selected_date']
            or snapshot.date_binding['query_identity'] != value['query_identity']
            or snapshot.date_binding['raw_sha256'] != value['raw_sha256']):
            raise ValueError('Quote capture publication/query mismatch.')


def _validate(report, *, context=None):
    if (type(report) is not dict or type(report.get('schema_version')) is not int
        or report['schema_version'] not in (1, 2)
        or (report['schema_version'] == 1 and set(report) != FIELDS)
        or (report['schema_version'] == 2 and set(report) not in (FIELDS | {'requests'}, FIELDS | {'requests', 'quote_capture'}))):
        raise ValueError('Closed source report required.')
    if report['source_id'] not in SOURCES or report['status'] not in STATUSES:
        raise ValueError('Unknown source report status.')
    UUID(report['run_id'])
    if type(report['attempt']) is not int or not 1 <= report['attempt'] <= 3:
        raise ValueError('Invalid source attempt.')
    if context and (report['run_id'], report['attempt']) != (str(context.ref.run_id), context.ref.attempt):
        raise ValueError('Source report run fence mismatch.')
    stamps = {}
    for field in ('attempted_at', 'checked_at', 'captured_at'):
        value = report[field]
        if value is not None:
            value = datetime.fromisoformat(value); require_utc(value)
            if value > datetime.now(timezone.utc): raise ValueError('Future collection timestamp.')
        stamps[field] = value
    if stamps['attempted_at'] is None or (stamps['checked_at'] and stamps['checked_at'] < stamps['attempted_at']):
        raise ValueError('Actual collection chronology required.')
    if type(report['business_dates']) is not list or len(report['business_dates']) > 1024:
        raise ValueError('Bounded business dates required.')
    for day in report['business_dates']: date.fromisoformat(day)
    counts = report['counts']
    if (type(counts) is not dict or set(counts) != {'requested', 'received', 'published', 'failed'}
        or any(type(x) is not int or not 0 <= x <= 10000 for x in counts.values())
        or counts['received'] > counts['requested']):
        raise ValueError('Actual bounded collection counts required.')
    if not re.fullmatch('[A-Z0-9_]{0,100}', report['reason']): raise ValueError('Closed report reason required.')
    if type(report['items']) is not list or len(report['items']) > 1024:
        raise ValueError('Bounded source result items required.')
    for item in report['items']:
        if (type(item) is not dict or set(item) != ITEM_FIELDS or not re.fullmatch(r'[0-9]{6,10}', item['code'])
            or item['status'] not in STATUSES or not re.fullmatch('[A-Z0-9_]{0,100}', item['reason'])):
            raise ValueError('Closed source result item required.')
        if item['business_date'] is not None: date.fromisoformat(item['business_date'])
        dates = _refs(item['evidence_refs'], item['publication_refs'], report['source_id'])
        if item['business_date'] is not None and item['publication_refs'] and item['business_date'] not in dates:
            raise ValueError('Source item business date does not match publication.')
    dates = _refs(report['evidence_refs'], report['publication_refs'], report['source_id'])
    if not set(report['business_dates']) <= dates:
        raise ValueError('Source business dates do not match database facts.')
    _requests(report)
    _quote_capture(report)
    if report['status'] in ('PUBLISHED', 'UNCHANGED_RECONFIRMED', 'ARCHIVED_ACCEPTED', 'PARTIAL'):
        from pam.jobs.models import JobBatch
        batches = list(JobBatch.objects.filter(run_id=report['run_id']))
        refs = {(r['kind'], r['id']) for r in report['publication_refs']}
        matched = [b for b in batches if b.checkpoint.get('source_id') == report['source_id']]
        witnessed = {(r['kind'], r['id']) for b in matched for r in b.checkpoint.get('publication_refs', [])}
        if not matched or not refs or not refs <= witnessed:
            raise ValueError('Success report lacks this run publication witness.')
        if report['status'] != 'ARCHIVED_ACCEPTED' and (not report['evidence_refs'] or stamps['checked_at'] is None):
            raise ValueError('Live success needs actual captured evidence.')
    return report


def write_collection_report(profile, context, report):
    _validate(report, context=context)
    directory = _directory(profile) / report['source_id']
    if directory.is_symlink(): raise ValueError('Source directory symlink rejected.')
    directory.mkdir(mode=0o700, exist_ok=True)
    raw = canonical(report).encode()
    if len(raw) > MAX_REPORT: raise ValueError('Source report exceeds bound.')
    name = report['run_id'] + '-' + str(report['attempt']) + '.json'
    path = directory / name
    try: _write_new(path, raw)
    except FileExistsError:
        if path.is_symlink() or path.read_bytes() != raw: raise ValueError('Source report is immutable.')
    latest = canonical(dict(file=name, sha256=sha256(raw).hexdigest())).encode()
    temporary = directory / ('.latest-' + uuid4().hex)
    _write_new(temporary, latest)
    label = 'latest.json'
    if report['source_id'] == 'SOURCE04':
        from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ROLLING_ANNOUNCEMENT_JOBS
        from pam.jobs.models import JobRun

        job = JobRun.objects.values_list('definition__job_key', flat=True).get(pk=context.ref.run_id)
        group = (ANNOUNCEMENT_GROUP_JOBS | ROLLING_ANNOUNCEMENT_JOBS).get(job)
        if group:
            label = f'latest-{group}.json'
    os.replace(temporary, directory / label)
    from pam.jobs.collection_diagnostics import source_result
    state = {'ARCHIVED_ACCEPTED':'OK', 'UNCHANGED_RECONFIRMED':'UNCHANGED'}.get(report['status'], report['status'])
    source_result(None, 'publish', state, report['reason'] or None, count=report['counts']['published'],
                  business_date=date.fromisoformat(report['business_dates'][-1]) if report['business_dates'] else None)
    for item in report['items']:
        if item['status'] in ('FAILED', 'PARTIAL'):
            source_result(item['code'], 'update', item['status'], item['reason'] or 'VALIDATION')
    return report


def _read_latest(pointer, source):
    if pointer.parent.is_symlink():
        raise ValueError('Source directory symlink rejected.')
    try:
        pointer.lstat()
    except FileNotFoundError:
        return None
    try:
        latest = _bounded(pointer)
        if (type(latest) is not dict or set(latest) != {'file', 'sha256'}
                or not re.fullmatch(r'[0-9a-f-]{36}-[1-3]\.json', latest['file'])):
            raise ValueError('Invalid source latest pointer.')
        path = pointer.parent / latest['file']
        report = _bounded(path)
        if sha256(path.read_bytes()).hexdigest() != latest['sha256'] or report['source_id'] != source:
            raise ValueError('Source latest hash/identity mismatch.')
        return _validate(report)
    except (KeyError, TypeError, AttributeError, FileNotFoundError) as exc:
        raise ValueError('Invalid source latest receipt.') from exc


def read_collection_reports(profile, *, sources=None):
    root = _directory(profile)
    selected = SOURCES if sources is None else sources
    if not set(selected) <= SOURCES:
        raise ValueError('Unknown collection source.')
    return {source: report for source in sorted(selected)
            if (report := _read_latest(root / source / 'latest.json', source)) is not None}


def collection_report_dependencies(profile):
    """Only validated latest receipts may extend a current-market backup closure."""
    from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ROLLING_ANNOUNCEMENT_JOBS
    from pam.jobs.models import JobRun

    reports = list(read_collection_reports(profile).values())
    source = _directory(profile) / 'SOURCE04'
    for job, group in (ANNOUNCEMENT_GROUP_JOBS | ROLLING_ANNOUNCEMENT_JOBS).items():
        report = _read_latest(source / f'latest-{group}.json', 'SOURCE04')
        if report is None:
            continue
        if not JobRun.objects.filter(pk=report['run_id'], definition__job_key=job).exists():
            raise ValueError('Announcement receipt group binding differs.')
        reports.append(report)
    return dict(evidence_ids=sorted({identity for report in reports for identity in report['evidence_refs']}),
        publication_refs=sorted({(ref['kind'], ref['id']) for report in reports
                                 for ref in report['publication_refs']}))
