"""Read the formal market schedule and its own per-source collection evidence."""

from datetime import date, datetime
import logging
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import DatabaseError

from pam.jobs.collection_schedule import ANNOUNCEMENT_GROUP_LANES, JOB_LANES, ROLLING_ANNOUNCEMENT_LANES
from pam.jobs.error_summary import ERROR_SUMMARY_KEY, sanitize_error_summary
from pam.jobs.models import JobBatch, JobRun, SystemSetting
from pam.market.collection_reports import read_collection_reports
from pam.market.fund_product_summary_scope import enabled as summaries_enabled

from .collection_lane_health import read_lanes
from .fund_product_summary_health import product_summary_health

logger = logging.getLogger(__name__)


def _reports(profile):
    reports = {}
    try:
        (profile.data_root / 'source-collection').lstat()
    except FileNotFoundError:
        logger.debug('COLLECTION_RECEIPT_MISSING')
        return reports
    except OSError:
        logger.warning('COLLECTION_RECEIPT_READ_FAILED')
        return reports
    for source in ('SOURCE01', 'SOURCE02', 'SOURCE04', 'SOURCE05', 'SOURCE06'):
        try:
            receipt = read_collection_reports(profile, sources=(source,))
        except DatabaseError:
            logger.warning('COLLECTION_RECEIPT_DB_FAILED %s', source)
        except OSError:
            logger.warning('COLLECTION_RECEIPT_READ_FAILED %s', source)
        except (ValueError, ValidationError):
            logger.warning('COLLECTION_RECEIPT_INVALID %s', source)
        else:
            if not receipt:
                logger.debug('COLLECTION_RECEIPT_MISSING %s', source)
            reports.update(receipt)
    return reports


def _fee_items(at, active_from):
    if not summaries_enabled():
        return ()
    try:
        return tuple(item for item in product_summary_health(at=at)['items']
                     if item['last_attempt_at'] and datetime.fromisoformat(item['last_attempt_at']) >= active_from)
    except (OSError, ValueError, KeyError, TypeError, ValidationError, DatabaseError):
        return ()


def add_lane_error_summaries(rows, *, job_lanes, at):
    lane_jobs = {lane: key for key, lane in job_lanes.items()}
    targets = []
    for row in rows:
        for check in row.get('source_checks') or (row,):
            lane = check['lane']
            slot = check['scheduled_slot']
            today = check.get('today') or {}
            if not slot or not (check['status'] in ('FAILED', 'PARTIAL')
                                or today.get('status') == 'FAILED' and today.get('window_start') == slot):
                continue
            key = (lane_jobs.get(lane) or lane_jobs.get(lane.lower())
                   or lane_jobs.get(lane.rsplit('-', 1)[0]))
            if key:
                targets.append((row, check, key, slot))
    if not targets:
        return
    runs = JobRun.objects.filter(status='FAILED', finished_at__lte=at, checkpoint__has_key=ERROR_SUMMARY_KEY,
        definition__job_key__in={key for _, _, key, _ in targets},
        scheduled_slot__in={slot for _, _, _, slot in targets}).values_list(
            'definition__job_key', 'scheduled_slot', 'checkpoint__' + ERROR_SUMMARY_KEY)
    summaries = {(key, slot): sanitize_error_summary(value) for key, slot, value in runs}
    for row, check, key, slot in targets:
        if summary := summaries.get((key, slot)):
            check['error_summary'] = summary
            if (check['scheduled_slot'], check['status'], check['reason']) == (
                    row['scheduled_slot'], row['status'], row['reason']):
                row.setdefault('error_summary', summary)


def _notice_detail(title, published):
    if isinstance(published, date):
        published = published.isoformat()
    try:
        published = date.fromisoformat(published).isoformat() if isinstance(published, str) else None
    except ValueError:
        published = None
    title = sanitize_error_summary(title, maximum=107 if published else 120)
    return ' · '.join(filter(None, (title, published))) or None


def _rolling_notice_details(items, *, at):
    from pam.market.fund_disclosure_models import FundDisclosure
    from pam.market.purchase_monitor_collection import CHECK_PREFIX
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_store import SOURCE_PREFIX, latest_overrides

    parents = {code: parent for parent, entry in universe().items() for code in entry['shares']}
    checks = dict(SystemSetting.objects.filter(pk__in={CHECK_PREFIX + parents[item['code']] for item in items
        if item['code'] in parents}).values_list('pk', 'value'))
    overrides = latest_overrides((key.removeprefix(CHECK_PREFIX) for key in checks), at=at)
    pending = []
    for item in items:
        parent = parents.get(item['code'])
        check = checks.get(CHECK_PREFIX + parent) if parent else None
        if not check or check.get('attempt_at') != item.get('checked_at') or check.get('status') == 'CHECK_FAILED':
            continue
        for document, fact in check.get('pending_documents', {}).items():
            if document not in overrides.get(parent, {}) and fact.get('reason') == item['reason']:
                pending.append((item, parent, document, fact))
                break
    if not pending:
        return
    docs = FundDisclosure.objects.filter(kind='ANNOUNCEMENT', observed_at__lte=at,
        source__identifier__startswith=SOURCE_PREFIX, parent_code__in={row[1] for row in pending},
        document_id__in={row[2] for row in pending}).order_by('-observed_at', '-id')
    titles = {}
    for parent, doc, evidence, catalogue, title in docs.values_list(
            'parent_code', 'document_id', 'evidence_id', 'catalog_evidence_id', 'payload__title'):
        titles.setdefault((parent, doc, str(evidence), str(catalogue)), title)
    for item, parent, document, fact in pending:
        title = titles.get((parent, document, fact.get('document'), fact.get('catalogue')))
        if detail := _notice_detail(title or fact.get('title'), fact.get('published')):
            item['detail'] = detail


def _us_notice_details(rows, *, at):
    from pam.market.announcement_checks import PREFIX
    from pam.market.fund_disclosure_models import FundDisclosure
    from pam.market.fund_return_contracts import share_scope

    items = [item for row in rows for item in row.get('failed_items', ())
             if item['reason'] == 'RELATED_NOTICE_PARSE_PENDING' and item.get('checked_at')]
    if not items:
        return
    parents = {code: entry['parent_code'] for code, entry in share_scope().items()}
    stamps = {}
    for item in items:
        if parent := parents.get(item['code']):
            stamps.setdefault(item['checked_at'], set()).add(parent)
    if not stamps:
        return
    jobs = {key for key, lane in JOB_LANES.items()
            if lane in ('fund-announcements', *ANNOUNCEMENT_GROUP_LANES.values())}
    receipts = JobBatch.objects.filter(run__definition__job_key__in=jobs, committed_at__lte=at,
        batch_key__in={PREFIX + parent for codes in stamps.values() for parent in codes},
        checkpoint__checked_at__in=stamps.keys()).order_by('-run__scheduled_slot', '-committed_at', '-id')
    run_by_item = {}
    for run_id, parent_key, checkpoint in receipts.values_list('run_id', 'batch_key', 'checkpoint'):
        stamp = checkpoint['checked_at']
        parent = parent_key.removeprefix(PREFIX)
        if parent in stamps[stamp]:
            for code, fact in checkpoint['shares'].items():
                if fact.get('result') == 'FAILED' and fact.get('reason') == 'RELATED_NOTICE_PARSE_PENDING':
                    run_by_item.setdefault((code, stamp), run_id)
    if not run_by_item:
        return
    witnesses = JobBatch.objects.filter(run_id__in=set(run_by_item.values()), committed_at__lte=at,
        batch_key__startswith='witness:SOURCE04:').values_list('run_id', 'checkpoint')
    refs_by_run = {}
    for run_id, checkpoint in witnesses:
        refs = refs_by_run.setdefault(run_id, set())
        for ref in checkpoint.get('publication_refs', ()):
            if ref['kind'] == 'fund_disclosure':
                try:
                    refs.add(UUID(ref['id']))
                except ValueError:
                    continue
    docs = FundDisclosure.objects.filter(pk__in=set().union(*refs_by_run.values()), kind='ANNOUNCEMENT',
        observed_at__lte=at).order_by('-observed_at', '-id')
    notices = list(docs.values_list('id', 'parent_code', 'document_id', 'source_date', 'observed_at',
                                   'payload__parse_status', 'payload__title', 'payload__events'))
    for item in items:
        refs = refs_by_run.get(run_by_item.get((item['code'], item['checked_at'])), ())
        checked_at = datetime.fromisoformat(item['checked_at'])
        latest = {}
        for pk, parent, document, published, observed, status, title, events in notices:
            if pk in refs and parent == parents.get(item['code']) and observed <= checked_at:
                # A run can witness both the old pending notice and its resolved revision.
                latest.setdefault(document, (published, status, title, events))
        candidates = [(published, title) for published, status, title, events in latest.values()
                      if status == 'PENDING' and any(event['share_code'] == item['code'] for event in events)]
        for published, title in sorted(candidates, key=lambda notice: notice[0] or date.min, reverse=True):
            if detail := _notice_detail(title, published):
                item['detail'] = detail
                break


def read_formal_collection_lanes(profile, *, at):
    """Project the admitted public jobs and their source-level rows."""
    with profile.policy_context():
        job_lanes = {key: lane for key, lane in JOB_LANES.items() if key in profile.job_keys}
        rows = read_lanes(profile, at=at, job_lanes=job_lanes, active_from=profile.active_from,
                          reports=_reports(profile), fee_items=_fee_items(at, profile.active_from))
        for row in rows:
            if row['lane'] == 'fund-portfolio':
                from pam.market.fund_portfolio_collection import telemetry
                row.update(telemetry(owner_ids=profile.owner_ids(), at=at))
        add_lane_error_summaries(rows, job_lanes=job_lanes, at=at)
        rolling = [item for row in rows if row['lane'] in ROLLING_ANNOUNCEMENT_LANES.values()
                   for item in row.get('failed_items', ())]
        if rolling:
            _rolling_notice_details(rolling, at=at)
        _us_notice_details(rows, at=at)
        return rows
