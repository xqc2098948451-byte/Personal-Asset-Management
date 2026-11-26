"""Optional fee month/debt bookkeeping and read-only archived version signals.

Only a collector which has validated and published a share may mark success.
All writes use its existing fenced write guard and a short transaction. A
metadata observation, an old snapshot or a downloaded PDF is never success.
"""
from datetime import date
from hashlib import sha256
from html import unescape
import json
import re
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write, require_short_write_transaction
from pam.jobs import calendar_collection_policy as calendar, weekly_fund_policy as weekly

SHANGHAI = ZoneInfo('Asia/Shanghai')


def active(slot):
    return calendar.enabled() and calendar.active_at(slot)


def regular_fee_slot(slot, lane='fund-fees'):
    if weekly.weekend_active_at(slot) or weekly.staggered_active_at(slot):
        return weekly.weekend_fee_slot(slot, lane)
    local = slot.astimezone(SHANGHAI)
    return local.hour == 18 and local.minute == 0 and calendar.domestic_state(local.date()) == 'OPEN'


class Progress:
    def __init__(self, lane, slot, write_guard):
        if lane not in ('fund-fees', 'dividend-fees'):
            raise ValueError('FEE_MONTHLY_LANE')
        self.lane = lane
        self.key = 'fee-monthly-v2/' + lane
        self.slot, self.write_guard = slot, write_guard
        self.local = slot.astimezone(SHANGHAI)
        self.day = self.local.date().isoformat()
        self.month = self.day[:7]

    def read(self):
        from pam.jobs.models import SystemSetting
        row = SystemSetting.objects.filter(pk=self.key).first()
        if row is None:
            return dict(schema=1, items={})
        if row.value.get('schema') != 1 or type(row.value.get('items')) is not dict:
            raise ValueError('FEE_MONTHLY_PROGRESS_SHAPE')
        return row.value

    def _write(self, operation):
        from pam.jobs.models import SystemSetting
        def save():
            self.write_guard()
            calendar.require_live_setting()
            value = self.read()
            result = operation(value['items'])
            row, created = SystemSetting.objects.get_or_create(key=self.key,
                defaults=dict(version=1, value=value))
            if not created:
                row.value = value
                row.version += 1
                row.save(update_fields=('value', 'version', 'updated_at'))
            return result
        from django.db import connection
        if connection.in_atomic_block:
            require_short_write_transaction()
            return save()
        return run_short_write(save)

    def complete(self, code, *, success_at=None, require_refresh=False):
        if require_refresh:return False
        row = self.read()['items'].get(code, {})
        existing = success_at is not None and success_at.astimezone(SHANGHAI).strftime('%Y-%m') == self.month
        return not row.get('debt', False) and (row.get('month') == self.month or existing)

    def due(self, code, *, success_at=None, last_attempt_at=None, changed=None, require_refresh=False):
        if (weekly.weekend_active_at(self.slot) or weekly.staggered_active_at(self.slot)) and not weekly.weekend_fee_slot(
                self.slot, self.lane):
            return False
        row = self.read()['items'].get(code, {})
        if row.get('deferred_day') == self.day:
            return True
        if row.get('debt') and row.get('attempt_day') == self.day:
            return False
        if changed and row.get('signal') != changed:
            return True
        if self.complete(code, success_at=success_at,require_refresh=require_refresh):
            return False
        last_day = last_attempt_at.astimezone(SHANGHAI).date().isoformat() if last_attempt_at else None
        return (regular_fee_slot(self.slot, self.lane)
                and row.get('attempt_day') != self.day and last_day != self.day)

    def claim(self, codes, *, changed=None, recheck=()):
        def update(items):
            for code in codes:
                row = items.setdefault(code, {})
                # Re-read inside the claim transaction; concurrent workers
                # cannot consume the same daily/version opportunity twice.
                if (row.get('attempt_day') == self.day and row.get('deferred_day') != self.day
                        and code not in recheck and (not changed or row.get('signal') == changed)):
                    return False
            for code in codes:
                row = items.setdefault(code, {})
                row.update(attempt_day=self.day, debt=True)
                row.pop('deferred_day', None)
                if changed:
                    row['signal'] = changed
            return True
        return self._write(update)

    def defer(self, codes):
        def update(items):
            for code in codes:
                items.setdefault(code, {}).update(deferred_day=self.day, debt=True)
        self._write(update)

    def finish_recheck(self, codes, token):
        def update(items):
            for code in codes:
                items.setdefault(code, {})['recheck_token'] = token
        self._write(update)

    def succeed(self, code, *, document_url=None, document_codes=()):
        def update(items):
            row = items.setdefault(code, {})
            row.update(month=self.month, debt=False)
            if document_url:
                row.update(document_url=document_url, document_codes=sorted(document_codes))
        return self._write(update)

    def skip_document(self, url, needed):
        return any(row.get('document_url') == url and row.get('document_codes')
                   and not set(row['document_codes']) & set(needed)
                   for row in self.read()['items'].values())

    def known_urls(self, parent):
        return set(self.known_versions(parent))

    def known_versions(self, parent):
        return self.read()['items'].get('@' + parent, {}).get('versions', {})

    def remember_versions(self, parent, body, *, include_initial=False):
        versions = _versions(body, parent, self.local.date(), include_initial=include_initial)
        if versions:
            def update(items):
                row = items.setdefault('@' + parent, {})
                row['versions'] = dict(row.get('versions', {}), **versions)
            self._write(update)


def _versions(body, parent, observed_on, *, include_initial=False):
    """Positive exact version identities only; absence is not unchanged proof."""
    if not 0 < len(body) <= 2 * 1024 * 1024:
        return {}
    found = {}
    try:
        payload = json.loads(body)
        rows = payload.get('aaData', [])
        for row in rows:
            if (row.get('fundCode') == parent and (row.get('reportCode') == 'FA010080'
                    or include_initial and row.get('reportCode') == 'FA010070')
                    and row.get('tableName') == 'PDF' and '产品资料概要' in row.get('reportName', '')
                    and type(row.get('uploadInfoId')) is int
                    and date.fromisoformat(row['reportSendDate']) <= observed_on):
                from .eid_product_summaries import document_url
                found[document_url(str(row['uploadInfoId']))] = row['reportSendDate']
        return found
    except (ValueError, TypeError, AttributeError, KeyError):
        pass
    text = body.decode('utf-8', errors='replace')
    for match in re.finditer(r'<a\b[^>]*href=[\'"]([^\'"]+)[\'"][^>]*>(.*?)</a>', text, re.S | re.I):
        title = unescape(re.sub('<[^>]+>', '', match[2]))
        url = urljoin('http://eid.csrc.gov.cn/fund/disclose/', unescape(match[1])).replace('https://', 'http://', 1)
        if '产品资料概要' not in title or re.fullmatch(
                r'http://eid\.csrc\.gov\.cn/fund/disclose/instance_show_pdf_id\.do\?instanceid=[1-9][0-9]{0,8}', url) is None:
            continue
        begin, end = text.lower().rfind('<tr', 0, match.start()), text.lower().find('</tr>', match.end())
        days = set(re.findall(r'(?<![0-9])20[0-9]{2}-[0-9]{2}-[0-9]{2}(?![0-9])', text[begin:end])) if begin >= 0 and end >= 0 else set()
        if len(days) == 1:
            day = days.pop()
            try:
                if date.fromisoformat(day) <= observed_on:
                    found[url] = day
            except ValueError:
                pass
    return found


_LOOKUP_DETAIL_FUND_ID = object()


def version_signal(parent, *, at, store, known_urls=(), known_versions=None, publication_floor=None,
                   detail_fund_id=_LOOKUP_DETAIL_FUND_ID, include_initial=False):
    """Reuse source archives. No network call or PDF parse is performed here.

    General metadata may omit fee links, so an empty result is explicitly
    UNKNOWN. An old archive cannot certify a current monthly verification.
    """
    from .models import RawMarketEvidence
    from .fund_return_models import FundReturnEvidence
    from .fund_product_summary_models import FundProductSummaryEvidence
    sources = RawMarketEvidence.objects.filter(source__identifier__in=(
        'eid-live-metadata-' + parent, 'eid-live-catalog-' + parent), fetched_at__lte=at,
        body__availability='PRESENT').order_by('-fetched_at', '-id')[:4]
    archived = [(row.fetched_at, row.body_id) for row in sources]
    # Dividend PROFILE evidence and report-detail evidence already retain the
    # exact fundId URL. No new directory fetch is introduced by this reader.
    if detail_fund_id is _LOOKUP_DETAIL_FUND_ID:
        from .confirmed_funds import catalog as fund_catalog
        from .dividend_live_nav import catalog as dividend_catalog
        from .gold_catalog import catalog as gold_catalog
        identity = (fund_catalog()['parents'].get(parent) or dividend_catalog()['parents'].get(parent)
                    or gold_catalog()['parents'].get(parent))
        detail_fund_id = identity.get('fund_id', identity.get('eid_fund_id')) if identity else None
    details = (['http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + str(detail_fund_id)]
               if detail_fund_id else [])
    for row in FundReturnEvidence.objects.filter(request_url__in=details,
            captured_at__lte=at, body__availability='PRESENT').order_by('-captured_at', '-id')[:2]:
        archived.append((row.captured_at, row.body_id))
    for row in FundProductSummaryEvidence.objects.filter(kind='catalog', attempt__code=parent,
            captured_at__lte=at, body__availability='PRESENT').order_by('-captured_at', '-id')[:2]:
        archived.append((row.captured_at, row.body_id))
    versions = {}
    for captured, body_id in sorted(archived, reverse=True):
        versions = _versions(store.read(body_id), parent, captured.astimezone(SHANGHAI).date(),
                             include_initial=include_initial)
        if versions:
            break
    unseen = {url: day for url, day in versions.items() if (url not in set(known_urls)
              or known_versions is not None and known_versions.get(url) != day)
              and publication_floor is not None and day >= publication_floor}
    # A partial publication changes the known set, not the source notification.
    # Keep its identity stable so a failed sibling is not immediately retried.
    token = sha256(json.dumps(versions, sort_keys=True).encode()).hexdigest() if unseen else None
    return dict(status='VERSION_IDENTITIES' if versions else 'UNKNOWN', changed=token,
                versions=versions)
