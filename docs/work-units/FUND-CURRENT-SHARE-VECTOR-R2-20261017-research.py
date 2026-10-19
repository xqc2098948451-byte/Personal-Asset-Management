"""Read-only research helpers. R1 raw material is reference evidence, not an accepted vector."""
import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

D = Path(__file__).resolve().parent
P = 'FUND-CURRENT-SHARE-VECTOR-R2-20261017'
REF = D / 'evidence' / P / 'r1-reference'
BASE = '569150f908a87ea5266ef6c55e5691ea762ee65c'
REJECTED = '8ee8f98f0aa847d1a1f426b996a8b20b5ae57453'

def read(name):
    return json.loads((D / name).read_text('utf-8'))

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def rows(name):
    return list(csv.DictReader((D / name).open(encoding='utf-8-sig', newline='')))

def records():
    old = [json.loads(s) for s in (REF / 'request-manifest.jsonl').read_text('utf-8').splitlines()]
    result = {}
    for original in old:
        r = dict(original, provenance='REUSED_REJECTED_R1_RAW_ONLY', source_commit=REJECTED)
        for key in ['raw_path', 'text_path']:
            if r.get(key):
                r[key] = (REF / Path(r[key]).name).relative_to(D).as_posix()
        result[r['request_id']] = r
    log = D / (P + '-request-manifest.jsonl')
    if log.exists():
        for line in log.read_text('utf-8').splitlines():
            r = dict(json.loads(line), provenance='R2_NEW_REQUEST')
            assert r['request_id'] not in result
            result[r['request_id']] = r
    return result

def text(record):
    return (D / record['text_path']).read_text('utf-8') if record.get('text_path') else ''

def compact(record):
    return re.sub(r'\s+', '', text(record))

def data(record):
    try:
        return json.loads((D / record['raw_path']).read_text('utf-8'))
    except (KeyError, ValueError, UnicodeError):
        return {}

def proof(record, locator, claim, quote=''):
    assert record['HTTP_status'] == 200 and record.get('bytes', 0) > 0, record['request_id']
    if quote:
        assert re.sub(r'\s+', '', quote) in compact(record), (record['request_id'], quote)
    return dict(request_id=record['request_id'], provenance=record['provenance'],
                source_url=record['url'], retrieved_at=record['request_start'],
                HTTP_status=record['HTTP_status'], body_sha256=record['body_sha256'],
                raw_path=record['raw_path'], text_path=record['text_path'],
                locator=locator, claim=claim, quote=quote)

def document_index(source_records):
    result = {}
    for r in source_records.values():
        for entry in data(r).get('aaData', []):
            if entry.get('uploadInfoId'):
                result[str(entry['uploadInfoId'])] = dict(entry, directory_request=r['request_id'])
        if r.get('role') in ['EID_PUBLIC_DISCOVERY', 'EID_CURRENT_DETAIL_AND_LAW_NAVIGATION']:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup((D / r['raw_path']).read_bytes(), 'html.parser')
            for a in soup.select('a[href]'):
                ident = parse_qs(urlsplit(a['href']).query).get('instanceid', [''])[0]
                tr = a.find_parent('tr')
                if not ident or not tr:
                    continue
                label = tr.get_text(' ', strip=True)
                date = re.search(r'20\d{2}-\d{2}-\d{2}', label)
                if date:
                    result.setdefault(ident, dict(reportName=label, reportSendDate=date[0],
                                                 directory_request=r['request_id']))
    return result

def document_date(record, index):
    ident = parse_qs(urlsplit(record['url']).query).get('instanceid', [''])[0]
    entry = index.get(ident, {})
    if entry.get('reportSendDate'):
        return entry['reportSendDate']
    # Manager/CDN files expose publication folders; these are publication dates, not inception dates.
    m = re.search(r'/(20\d{6})/', record['url'])
    if m:
        return f'{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}'
    m = re.search(r'送出日期[：:]?\s*(20\d{2})[年-](\d{1,2})[月-](\d{1,2})', text(record))
    if m:
        return f'{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}'
    return 'UNKNOWN'

def quote_at(record, expression, before=0, after=350, occurrence=0):
    t = compact(record)
    matches = list(re.finditer(expression, t))
    assert len(matches) > occurrence, (record['request_id'], expression)
    m = matches[occurrence]
    return t[max(0, m.start()-before):m.end()+after]

def csv_write(path, values, fields=None):
    if fields is None:
        fields = list(values[0]) if values else []
    with path.open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.DictWriter(out, fields, lineterminator='\n')
        writer.writeheader()
        for item in values:
            writer.writerow({k: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
                             if isinstance(v, (dict, list)) else v for k, v in item.items()})
