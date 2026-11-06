"""Collect a reviewable A-share dividend research snapshot from public EID.

This is an independent research collector. It never changes the sealed live
fund universe, scheduler, account facts, or the accepted 58-share fee scope.
Run from the repository root with ``python ops/dividend_funds/collect.py``.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from pam.market.eid_transport import _HTML, detail_signature  # noqa: E402
from pam.market.eid_product_summaries import comprehensive_fee, summary_identities  # noqa: E402
from pam.market.fund_announcements import extract_pdf  # noqa: E402

HOST = 'eid.csrc.gov.cn'
BASE = f'http://{HOST}/fund/disclose/'
SCOPE = ROOT / 'backend/pam/market/data/dividend-research-scope-v1.json'
SNAPSHOT = ROOT / 'backend/pam/market/data/dividend-research-snapshot-v1.json'
DEFAULT_EVIDENCE = ROOT / '.dividend-eid-evidence'
MAX_BYTES = 16 * 1024 * 1024
SHANGHAI = ZoneInfo('Asia/Shanghai')


class EIDBackoff(ValueError):
    """Stop the whole batch when the public host refuses further requests."""


def scope_rows(path: Path) -> tuple[dict, list[dict]]:
    scope = json.loads(path.read_text(encoding='utf-8'))
    methods, leads = scope['methods'], scope['leads']
    if (scope['schema_version'] != 1 or scope['scope'] != 'A_SHARE_OTC_PASSIVE_DIVIDEND_LEADS'
            or len(methods) != 24 or len(leads) != 74
            or len({r['parent_code'] for r in leads}) != 74
            or len({r['index_code'] for r in methods}) != 24
            or any(r['index_code'] not in {m['index_code'] for m in methods} for r in leads)
            or any(not re.fullmatch(r'[0-9]{6}', r['parent_code'])
                   or not re.fullmatch(r'[1-9][0-9]{0,8}', r['eid_fund_id']) for r in leads)):
        raise ValueError('DIVIDEND_SCOPE_UNREVIEWED')
    return scope, leads


class EIDReader:
    def __init__(self, evidence_dir: Path, *, interval: float = 5.1):
        self.evidence_dir = evidence_dir
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.interval = interval
        self.next_at = 0.0
        self.client = httpx.Client(trust_env=False, follow_redirects=False,
                                   timeout=httpx.Timeout(30, connect=10))

    def close(self):
        self.client.close()

    def get(self, url: str, *, kind: str) -> tuple[bytes, dict]:
        parsed = urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname != HOST or parsed.fragment:
            raise ValueError('DIVIDEND_EID_URL_BOUND')
        delay = self.next_at - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self.next_at = time.monotonic() + self.interval
        response = self.client.get(url, headers={'Accept': 'text/html, application/json, application/pdf'})
        if (response.status_code in (301, 302, 303, 307, 308, 401, 403, 405, 412, 429)
                or response.status_code >= 500):
            raise EIDBackoff(f'DIVIDEND_EID_BACKOFF_{response.status_code}')
        if response.status_code != 200 or not 0 < len(response.content) <= MAX_BYTES:
            raise ValueError(f'DIVIDEND_EID_HTTP_{response.status_code}')
        mime = response.headers.get('content-type', '').partition(';')[0].lower().strip()
        if mime not in ('text/html', 'text/plain', 'application/json', 'application/pdf'):
            raise ValueError('DIVIDEND_EID_MIME')
        body = response.content
        digest = sha256(body).hexdigest()
        target = self.evidence_dir / digest
        if not target.exists():
            target.write_bytes(body)
        if target.read_bytes() != body:
            raise ValueError('DIVIDEND_EVIDENCE_READBACK')
        return body, dict(kind=kind, url=url, sha256=digest, mime=mime,
                          captured_at=datetime.now(timezone.utc).isoformat())


def parse_detail(body: bytes, *, parent: str, fund_id: str, observed_on: date) -> dict:
    signature = detail_signature(body)
    if signature['fields'].get('sp_fundCode') != parent:
        raise ValueError('DIVIDEND_DETAIL_PARENT_MISMATCH')
    name = signature['fields'].get('sp_fundName')
    if not name or not any(word in name for word in ('红利', '股息', '分红')):
        raise ValueError('DIVIDEND_DETAIL_NAME_MISMATCH')
    rows = {}
    for section in _HTML(body).root.walk():
        if re.fullmatch(r'isShowClassification[0-9]+', section.attrs.get('id', '')) is None:
            continue
        links = [node for node in section.walk() if node.tag == 'a'
                 and 'list_net_classification.do' in node.attrs.get('href', '')]
        if len(links) != 1:
            continue
        title = links[0].parent.parent.text()
        matches = re.findall(r'[（(]([0-9]{6})[)）]', title)
        if len(matches) != 1:
            continue
        code = matches[0]
        if code in rows:
            raise ValueError('DIVIDEND_DETAIL_DUPLICATE_SHARE')
        query = parse_qs(urlsplit(links[0].attrs['href']).query)
        if query.get('fundCode') != [parent] or len(query.get('classification', [])) != 1:
            raise ValueError('DIVIDEND_DETAIL_CLASSIFICATION_MISMATCH')
        share_name = title.rsplit('(', 1)[0].rsplit('（', 1)[0].removeprefix('净值日报').strip()
        if not share_name:
            raise ValueError('DIVIDEND_DETAIL_SHARE_NAME_MISSING')
        navs, headers = [], None
        for node in section.walk():
            if node.tag != 'tr':
                continue
            cells = [child.text() for child in node.children
                     if not isinstance(child, str) and child.tag in ('td', 'th')]
            if cells and cells[0] == '估值日期':
                if cells.count('单位净值') != 1 or cells.count('累计净值') != 1:
                    raise ValueError('DIVIDEND_DETAIL_NAV_LABELS')
                headers = cells
            elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
                if headers is None or len(headers) != len(cells):
                    raise ValueError('DIVIDEND_DETAIL_NAV_COLUMNS')
                try:
                    day = date.fromisoformat(cells[0])
                    unit = Decimal(cells[headers.index('单位净值')])
                    cumulative_text = cells[headers.index('累计净值')]
                    cumulative = Decimal(cumulative_text) if cumulative_text else None
                except (ValueError, InvalidOperation):
                    raise ValueError('DIVIDEND_DETAIL_NAV_VALUE') from None
                if day > observed_on or unit <= 0 or cumulative is not None and cumulative < 0:
                    raise ValueError('DIVIDEND_DETAIL_NAV_RANGE')
                navs.append(dict(as_of_date=day.isoformat(), unit_nav=str(unit),
                                 cumulative_nav=str(cumulative) if cumulative is not None else None))
        rows[code] = dict(code=code, share_name=share_name, classification=query['classification'][0],
                          nav=max(navs, key=lambda value: value['as_of_date']) if navs else None)
    return dict(parent_code=parent, eid_fund_id=fund_id, fund_name=name,
                shares=[rows[code] for code in sorted(rows)])


def summary_url(parent: str, start: date, end: date, offset: int = 0) -> str:
    columns = ('fundCode', 'fundId', 'reportName', 'organName', 'reportDesp', 'reportSendDate')
    values = [('sEcho', 1), ('iColumns', 6), ('sColumns', ''),
              ('iDisplayStart', offset), ('iDisplayLength', 20)]
    values += [(f'mDataProp_{i}', value) for i, value in enumerate(columns)]
    values += [('fundType', ''), ('reportType', 'FA010080'), ('reportYear', ''),
               ('fundCompanyShortName', ''), ('fundCode', parent), ('fundShortName', ''),
               ('startUploadDate', start.isoformat()), ('endUploadDate', end.isoformat())]
    return BASE + 'advanced_search_report.do?' + urlencode({'aoData': json.dumps(
        [{'name': key, 'value': value} for key, value in values],
        ensure_ascii=False, separators=(',', ':'))})


def summary_catalog(body: bytes, parent: str, observed_on: date) -> tuple[int, list[dict]]:
    data = json.loads(body)
    total, rows = data.get('iTotalRecords'), data.get('aaData')
    if type(total) is not int or not 0 <= total <= 400 or type(rows) is not list or len(rows) > 20:
        raise ValueError('DIVIDEND_SUMMARY_CATALOG_SHAPE')
    for row in rows:
        if (row.get('fundCode') != parent or row.get('reportCode') != 'FA010080'
                or row.get('tableName') != 'PDF' or '产品资料概要' not in row.get('reportName', '')
                or type(row.get('uploadInfoId')) is not int
                or date.fromisoformat(row['reportSendDate']) > observed_on):
            raise ValueError('DIVIDEND_SUMMARY_CATALOG_IDENTITY')
    return total, rows


def collect_lead(reader: EIDReader, lead: dict, observed_on: date, *, fee_documents: int = 6) -> dict:
    parent, fund_id = lead['parent_code'], lead['eid_fund_id']
    result = dict(parent_code=parent, index_code=lead['index_code'], eid_fund_id=fund_id,
                  review_flag=lead['review_flag'], status='UNVERIFIED', evidence=[],
                  fund_name=None, shares=[], issue=None)
    detail_url = BASE + 'fund_detail.do?' + urlencode({'fundId': fund_id})
    try:
        body, evidence = reader.get(detail_url, kind='detail')
        result['evidence'].append(evidence)
        detail = parse_detail(body, parent=parent, fund_id=fund_id, observed_on=observed_on)
        result.update(fund_name=detail['fund_name'], shares=detail['shares'], status='DETAIL_VERIFIED')
        if not result['shares']:
            result['issue'] = 'DIVIDEND_DETAIL_NO_SHARES'
            return result
    except EIDBackoff:
        raise
    except (ValueError, httpx.HTTPError, UnicodeError, KeyError) as exc:
        result['issue'] = str(exc)
        return result
    # The product summary is a separate evidence layer. An absent or ambiguous
    # fee never becomes zero and never invalidates an exact EID NAV/name.
    try:
        body, evidence = reader.get(summary_url(parent, observed_on-timedelta(days=366), observed_on),
                                    kind='summary_catalog')
        result['evidence'].append(evidence)
        total, rows = summary_catalog(body, parent, observed_on)
        if total > len(rows):
            result['issue'] = 'DIVIDEND_SUMMARY_CATALOG_PAGINATION_PENDING'
        for row in sorted(rows, key=lambda item: (item['reportSendDate'], item['uploadInfoId']), reverse=True)[:fee_documents]:
            url = BASE + 'instance_show_pdf_id.do?' + urlencode({'instanceid': row['uploadInfoId']})
            document, evidence = reader.get(url, kind='summary_document')
            result['evidence'].append(evidence)
            try:
                text = extract_pdf(document)
                identities = summary_identities(text)
            except (ValueError, UnicodeError):
                result['issue'] = 'DIVIDEND_SUMMARY_NEWER_UNREADABLE'
                break
            for share in result['shares']:
                if share['code'] not in {code for code, currency in identities if currency == 'CNY'}:
                    continue
                if share.get('fee') and share['fee']['publication_date'] >= row['reportSendDate']:
                    continue
                fee = comprehensive_fee(text, code=share['code'])
                share['fee'] = dict(comprehensive_rate=fee['comprehensive_rate'],
                                    reason=fee['comprehensive_rate_reason'],
                                    publication_date=row['reportSendDate'],
                                    document_url=url, document_sha256=evidence['sha256'])
        result['status'] = 'COLLECTED'
    except EIDBackoff:
        raise
    except (ValueError, httpx.HTTPError, UnicodeError, KeyError) as exc:
        result['issue'] = str(exc)
    return result


def collect(scope_path: Path, output: Path, evidence_dir: Path, *, limit: int | None = None,
            interval: float = 5.1, fee_documents: int = 6) -> dict:
    scope, leads = scope_rows(scope_path)
    snapshot = (json.loads(output.read_text(encoding='utf-8')) if output.exists() else
                dict(schema_version=1, scope_sha256=sha256(scope_path.read_bytes()).hexdigest(),
                     observed_on=datetime.now(SHANGHAI).date().isoformat(), records=[]))
    if snapshot['scope_sha256'] != sha256(scope_path.read_bytes()).hexdigest():
        raise ValueError('DIVIDEND_SNAPSHOT_SCOPE_MISMATCH')
    observed_on = datetime.now(SHANGHAI).date()
    if snapshot['observed_on'] != observed_on.isoformat():
        raise ValueError('DIVIDEND_SNAPSHOT_DATE_MISMATCH')
    done = {row['parent_code'] for row in snapshot['records']}
    pending = [row for row in leads if row['parent_code'] not in done]
    if limit is not None:
        pending = pending[:limit]
    reader = EIDReader(evidence_dir, interval=interval)
    try:
        for lead in pending:
            record = collect_lead(reader, lead, observed_on, fee_documents=fee_documents)
            snapshot['records'].append(record)
            temporary = output.with_suffix(output.suffix + '.tmp')
            temporary.write_text(json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')
            temporary.replace(output)
            print(f"{len(snapshot['records'])}/{len(leads)} {lead['parent_code']} {record['status']} "
                  f"shares={len(record['shares'])} fee={sum(bool(s.get('fee')) for s in record['shares'])}", flush=True)
    finally:
        reader.close()
    return snapshot


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', type=Path, default=SCOPE)
    parser.add_argument('--output', type=Path, default=SNAPSHOT)
    parser.add_argument('--evidence-dir', type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--interval', type=float, default=5.1)
    parser.add_argument('--fee-documents', type=int, default=6)
    args = parser.parse_args()
    if args.interval < 5.1 or args.fee_documents < 0 or args.fee_documents > 16:
        parser.error('EID interval must be >=5.1s and document budget 0..16')
    result = collect(args.scope, args.output, args.evidence_dir, limit=args.limit,
                     interval=args.interval, fee_documents=args.fee_documents)
    print(f"saved {len(result['records'])}/74 records to {args.output}")
