"""Offline latest exact-share audit and reproducible reviewed package builder."""
import json
import os
from pathlib import Path
import re
import sys
from datetime import date, datetime, timezone
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pam.config.settings')
import django
django.setup()
from pam.market.eid_product_summaries import summary_identities, parse_summary, VERSION
from pam.market.fund_fee_contracts import fee_codes

OUT = Path(__file__).resolve().parent
OBSERVED = '2026-11-06'


def raw_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def review():
    catalogs = json.loads((OUT / 'all-catalogs.json').read_text(encoding='utf-8'))
    legacy = json.loads((OUT / 'receipt.json').read_text(encoding='utf-8'))['records']
    network = [json.loads(line) for line in (OUT / 'all-request-receipts.jsonl').read_text(encoding='utf-8').splitlines()]
    captures = {r['body_sha256']:r['captured_at'] for r in network if 'body_sha256' in r}
    captures.update({r['body_sha256']:r['captured_at'] for r in legacy})
    documents, records, coverage = {}, [], []
    for parent, info in catalogs.items():
        rows = sorted(info['rows'], key=lambda r:(r['reportSendDate'], r['uploadInfoId']), reverse=True)
        for row in rows:
            ident = str(row['uploadInfoId'])
            path = OUT / (ident + '.pdf')
            if not path.exists() or not path.with_suffix('.txt').exists():
                continue
            body_hash = raw_hash(path)
            txt = path.with_suffix('.txt')
            try:
                identities = summary_identities(txt.read_text(encoding='utf-8'))
                identity = dict(shares=[dict(code=code,currency=currency) for code,currency in identities])
            except ValueError as exc:
                identity = dict(error=str(exc))
            documents[ident] = dict(path=path.name, body_sha256=body_hash, bytes=path.stat().st_size,
                                    text_path=txt.name, text_sha256=raw_hash(txt), row=row, identity=identity)
        for code in info['codes']:
            candidates = [r for r in rows if dict(code=code,currency='CNY') in documents.get(str(r['uploadInfoId']), {}).get('identity', {}).get('shares', [])]
            status = dict(code=code, parent_code=parent)
            if not candidates:
                status.update(status='UNKNOWN', reason='EID_SUMMARY_EXACT_SHARE_NOT_IDENTIFIED')
                coverage.append(status)
                continue
            selected = candidates[0]
            latest_date = selected['reportSendDate']
            newer = [r for r in rows if r['reportSendDate'] >= latest_date]
            blockers = [r['uploadInfoId'] for r in newer
                        if str(r['uploadInfoId']) not in documents or 'error' in documents[str(r['uploadInfoId'])]['identity']]
            duplicates = [r['uploadInfoId'] for r in candidates if r['reportSendDate'] == latest_date]
            if blockers or len(duplicates) != 1:
                status.update(status='UNKNOWN', reason='EID_SUMMARY_NEWER_OR_SAME_DATE_UNRESOLVED', blockers=blockers, matches=duplicates)
                coverage.append(status)
                continue
            ident = str(selected['uploadInfoId'])
            doc = documents[ident]
            text = (OUT / doc['text_path']).read_text(encoding='utf-8')
            parsed = parse_summary(code, text, row=selected, body_sha256=doc['body_sha256'])
            capture = captures.get(doc['body_sha256'])
            capture_kind = 'ANONYMOUS_EID_HTTP_RECEIPT' if doc['body_sha256'] in captures else 'REUSED_LOCAL_EID_ORIGINAL'
            if capture is None:
                cache = ROOT / '.superpowers' / 'eid-fee-source' / doc['path']
                capture = datetime.fromtimestamp(cache.stat().st_mtime, timezone.utc).isoformat()
            parsed.update(verified_on=OBSERVED, captured_at=capture, capture_kind=capture_kind,
                          capture_timestamp_source=('EID_HTTP_RECEIPT' if doc['body_sha256'] in captures else 'REUSED_CACHE_FILE_MTIME_UTC'),
                          catalog_sha256=info['catalog_hashes'][0], catalog_sha256s=info['catalog_hashes'],
                          parent_code=parent, exact_share_identity=dict(code=code,currency='CNY'),
                          latest_selection=dict(window_start='2025-11-05', window_end=OBSERVED,
                                                total_catalog_rows=len(rows), examined_same_or_newer= [r['uploadInfoId'] for r in newer]),
                          evidence_path=doc['path'])
            records.append(parsed)
            status.update(status='VERIFIED', publication_date=latest_date, instance_id=ident,
                          comprehensive_rate=parsed['comprehensive_rate'], reason=parsed['comprehensive_rate_reason'])
            coverage.append(status)
    assert set(x['code'] for x in coverage) == set(fee_codes())
    receipt = dict(version=VERSION, observed_on=OBSERVED, source_index='http://eid.csrc.gov.cn/fund/disclose/index.html',
                   scope_codes=list(fee_codes()), parents=len(catalogs), total_metadata_rows=sum(len(x['rows']) for x in catalogs.values()),
                   verified_exact_shares=len(records), known_comprehensive_rates=sum(x['comprehensive_rate'] is not None for x in records),
                   executable_subscription_schedules=sum(bool(x['subscription']) for x in records),
                   unknown_subscription_codes=sorted(x['code'] for x in records if not x['subscription']),
                   catalog_hash_semantics=dict(catalog_sha256='SHA256_OF_FIRST_RAW_CATALOG_PAGE',catalog_sha256s='ORDERED_SHA256_LIST_OF_ALL_RAW_CATALOG_PAGES'),
                   coverage=coverage, documents=list(documents.values()))
    write_json(OUT / 'all-collection-receipt.json', receipt)
    write_json(OUT / 'all-reviewed-records.json', records)
    print(json.dumps({k:receipt[k] for k in ('parents','total_metadata_rows','verified_exact_shares','known_comprehensive_rates')}, ensure_ascii=False))
    print(json.dumps([r for r in coverage if r.get('reason')], ensure_ascii=False, indent=2))
    if '--write' in sys.argv:
        if len(records) != len(fee_codes()):
            raise ValueError('Do not publish an incomplete reviewed exact-share package')
        target = ROOT / 'backend' / 'pam' / 'market' / 'data' / 'eid-product-summaries-v1.json'
        package = dict(version=VERSION, verified_on=OBSERVED, records=legacy + sorted(records, key=lambda r:r['code']),
                       coverage=coverage)
        write_json(target, package)
        digest = sha256(target.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        module = ROOT / 'backend' / 'pam' / 'market' / 'eid_product_summaries.py'
        source = module.read_text(encoding='utf-8')
        source, count = re.subn(r"(if sha256\(raw.replace\(b'\\r\\n',b'\\n'\)\).hexdigest\(\) != ')[0-9a-f]{64}('):", r'\g<1>' + digest + r'\2:', source)
        if count != 1:
            raise ValueError('Expected one reviewed package digest')
        module.write_text(source, encoding='utf-8')
        print('PACKAGE_SHA256', digest)


if __name__ == '__main__':
    review()
