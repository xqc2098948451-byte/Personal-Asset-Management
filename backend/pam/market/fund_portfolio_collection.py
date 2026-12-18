"""Pure collection pipeline. The caller owns archival, transactions and scheduling."""
from dataclasses import dataclass
from hashlib import sha256

from .fund_portfolio_parsers import Report, parse_report, period
from .fund_portfolio_resolver import Candidate, discover_reports


@dataclass(frozen=True)
class Disclosure:
    share_code: str
    candidate: Candidate
    sha256: str
    report: Report


def _select(candidates, required_period):
    ranked = []
    for item in candidates:
        if any(s in item.title for s in ('提示性', '摘要')):
            continue
        kind, end = period(item.title)
        if kind != item.report_type or end > item.published:
            raise ValueError('PORTFOLIO_CATALOG_PERIOD')
        if required_period is None or (kind, end) == required_period:
            ranked.append(((end, kind == 'FB010', item.published), item))
    if not ranked:
        raise ValueError('PORTFOLIO_REPORT_MISSING')
    best = max(key for key, _ in ranked)
    selected = [item for key, item in ranked if key == best]
    if len(selected) != 1:
        raise ValueError('PORTFOLIO_AMBIGUOUS_REPORT')
    return selected[0]


def collect_portfolio(share_code, *, observed_on, client, archive, verified_parent=None,
                      follow_target=False, parser=parse_report):
    """Archive verified source bytes via archive(disclosure, body). No recursive FOF."""
    def read(share, parent, required_period=None):
        candidates = discover_reports(client, share, observed_on=observed_on, verified_parent=parent)
        item = _select(candidates, required_period)
        body = client.get(item.document)
        report = parser(body, share_code=share, parent_code=item.parent_code)
        if (report.parent_code != item.parent_code or share not in report.share_codes
                or (report.report_type, report.report_end_date) != period(item.title)):
            raise ValueError('PORTFOLIO_DOCUMENT_MISMATCH')
        return Disclosure(share, item, sha256(body).hexdigest(), report), body

    root, raw = read(share_code, verified_parent)
    archive(root, raw)
    report = root.report
    if not follow_target or not report.target_etf:
        return (root,)
    target = report.target_etf.security_id
    child, raw = read(target, target, (report.report_type, report.report_end_date))
    if child.report.target_etf:
        raise ValueError('PORTFOLIO_TARGET_DEPTH')
    archive(child, raw)
    return root, child


def coverage(owner_ids, at):
    from django.db.models import F, Q
    from . import fund_portfolio_scope as scope
    from .models import FundPortfolioDisclosure, FundShareParentEvidence

    held = scope.held_equity_share_codes(owner_ids=owner_ids, at=at)
    latest, periods = {}, {}
    if not held:
        return held, latest, periods, set(), {}
    # Scan only mapping and period metadata, not every historical holdings array.
    parents = FundShareParentEvidence.objects.filter(share_code__in=held, observed_at__lte=at).values('parent_code')
    roots = FundPortfolioDisclosure.objects.filter(parent_code__in=parents, observed_at__lte=at)
    rows = FundPortfolioDisclosure.objects.filter(
        Q(parent_code__in=parents) | Q(parent_code__in=roots.values('target_etf_code')), observed_at__lte=at)
    for row in rows.only('report_type', 'report_end_date', 'parent_code', 'target_etf_code').annotate(
            shares=F('payload__share_codes')).order_by(
            'report_end_date', '-report_type', 'observed_at').iterator():
        for code in row.shares:
            periods[code, row.report_type, row.report_end_date] = row
            latest[code] = row
    targets = {code: row.target_etf_code for code, row in latest.items() if row.target_etf_code}
    pending = set(scope.pending_portfolio_codes(owner_ids=owner_ids, at=at, targets=targets,
                                                is_current=lambda code, _: code in latest))
    missing = {}
    for code in held:
        if code in targets:
            row = latest[code]
            key = (targets[code], row.report_type, row.report_end_date)
            if key not in periods or periods[key].target_etf_code:
                missing[code] = key
    return held, latest, periods, pending, missing


def telemetry(*, owner_ids, at):
    from collections import Counter
    from django.db.models import Q
    from django.db.models.functions import Substr
    from .models import FundPortfolioResult
    held, latest, _, pending, missing = coverage(owner_ids, at)
    uncovered = set(held).intersection(pending).union(missing)
    target_keys = {f'{code}/{kind}/{end:%Y%m%d}' for code, kind, end in missing.values()}
    outcomes = {}
    rows = FundPortfolioResult.objects.alias(share=Substr('attempt__request_key', 1, 6)).filter(
        Q(share__in=uncovered) | Q(attempt__request_key__in=target_keys), completed_at__lte=at,
    ).order_by('completed_at', 'attempt__slot_at', 'pk').values_list(
        'attempt__request_key', 'status', 'reason', 'retry_at')
    for key, status, reason, retry in rows:
        outcomes[key] = (status, reason, retry)
    failures = [(reason, retry) for status, reason, retry in outcomes.values() if status == 'FAILED']
    earliest = min((retry for _, retry in failures if retry and retry > at), default=None)
    dates = [latest[code].report_end_date for code in held if code in latest]
    return dict(held_equity_count=len(held), pending_count=len(uncovered),
                covered_count=len(held)-len(uncovered),
                latest_report_end_date=max(dates).isoformat() if dates else None,
                earliest_retry_at=earliest.isoformat() if earliest else None,
                failure_reasons=dict(Counter(reason for reason, _ in failures if reason)))


class ArchivingClient:
    def __init__(self, client, store, guard, write_guard):
        from .retention import OwnerRegistry
        self.client, self.store, self.owners = client, store, OwnerRegistry()
        self.guard, self.write_guard = guard, write_guard
        self.catalogs = {}
        self.last = None

    def get(self, request):
        import json
        from django.db import connection
        from pam.core.values import utc_now
        from pam.jobs.collection_context import wait_for_host
        from .fund_portfolio_store import archive_body
        from .fund_portfolio_transport import DocumentRequest, ProfileRequest, PROFILE_HOST, HOST

        if connection.in_atomic_block:
            raise ValueError('PORTFOLIO_TRANSACTION')
        profile = isinstance(request, ProfileRequest)
        kind = request.code if profile else 'document' if isinstance(request, DocumentRequest) else 'catalog'
        self.guard()
        wait_for_host(PROFILE_HOST if profile else HOST, self.guard)
        self.guard()
        body = self.client.get(request)
        self.last = archive_body(self.store, self.owners, kind, body, at=utc_now(), write_guard=self.write_guard)
        if kind == 'catalog':
            data = json.loads(body)
            if isinstance(data, dict) and isinstance(data.get('aaData'), list):
                for entry in data['aaData']:
                    if isinstance(entry, dict):
                        self.catalogs[request.report_type, str(entry.get('uploadInfoId'))] = self.last
        return body


def run_refresh(*, owner_ids, slot, store, guard, write_guard, client=None):
    from datetime import timedelta
    import re
    import httpx
    from django.core.exceptions import ValidationError
    from pam.core.transactions import run_short_write
    from pam.core.values import utc_now
    from pam.jobs.models import SystemSetting
    from pam.jobs.report_collection_schedule import portfolio_periods
    from .fund_portfolio_policy import WAKE
    from .fund_portfolio_store import LOCAL, publish
    from .fund_portfolio_transport import PortfolioHTTP
    from .models import FundPortfolioAttempt, FundPortfolioResult

    def write(operation):
        def save():
            write_guard()
            return operation()
        return run_short_write(save)

    guard()
    wake = SystemSetting.objects.filter(pk=WAKE, value=True, updated_at__lte=slot).first()
    if wake is not None:
        write(lambda: SystemSetting.objects.filter(pk=WAKE, version=wake.version, value=True).update(
            value=False, version=wake.version + 1, updated_at=utc_now()))
    held, latest, periods, pending, missing = coverage(owner_ids, slot)
    queue = [(code, None, False) for code in held if code in pending]
    queue.extend((target, (kind, end), True) for target, kind, end in missing.values())
    for required in portfolio_periods(slot):
        for code in held:
            if code in latest and (code, *required) not in periods:
                queue.append((code, required, False))
    failed = 0
    seen = set()
    for code, required, target in queue:
        if (code, required) in seen or (required and (code, *required) in periods
                                         and not periods[code, *required].target_etf_code):
            continue
        seen.add((code, required))
        guard()
        key = code + '/' + (required[0] + '/' + required[1].strftime('%Y%m%d') if required else 'LATEST')
        attempt, created = write(lambda: FundPortfolioAttempt.objects.get_or_create(
            request_key=key, slot_at=slot, defaults=dict(claimed_at=utc_now())))
        if not created:
            failed += int(not FundPortfolioResult.objects.filter(attempt=attempt, status='SUCCEEDED').exists())
            continue
        wire = ArchivingClient(client or PortfolioHTTP(), store, guard, write_guard)
        try:
            candidates = discover_reports(wire, code, observed_on=slot.astimezone(LOCAL).date(),
                verified_parent=code if target else latest[code].parent_code if code in latest else None)
            item = _select(candidates, required)
            body = wire.get(item.document)
            report = parse_report(body, share_code=code, parent_code=item.parent_code)
            if target and report.target_etf:
                raise ValueError('PORTFOLIO_TARGET_DEPTH')
            fact = Disclosure(code, item, sha256(body).hexdigest(), report)
            guard()
            row = publish(fact, wire.last, catalog_evidence=wire.catalogs[item.report_type, item.document.instance_id],
                          write_guard=write_guard, attempt=attempt)
        except (ValueError, ValidationError, OSError, httpx.HTTPError) as exc:
            guard()
            reason = str(exc)
            if not re.fullmatch('PORTFOLIO_[A-Z_]{1,54}', reason):
                reason = 'PORTFOLIO_SOURCE_FAILED'
            failed += 1
            now = utc_now()
            write(lambda: FundPortfolioResult.objects.create(attempt=attempt, status='FAILED', reason=reason,
                evidence=wire.last, completed_at=now, retry_at=now+timedelta(minutes=30)))
            continue
        for share in row.payload['share_codes']:
            periods[share, row.report_type, row.report_end_date] = row
        if row.target_etf_code:
            dep = (row.target_etf_code, row.report_type, row.report_end_date)
            if dep not in periods:
                queue.append((dep[0], dep[1:], True))
    return dict(failed=failed)
