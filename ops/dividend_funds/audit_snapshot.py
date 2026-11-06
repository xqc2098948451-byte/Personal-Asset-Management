"""Revalidate the research snapshot against locally archived EID originals."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from collect import SCOPE, SNAPSHOT, DEFAULT_EVIDENCE, parse_detail, scope_rows, summary_catalog
from pam.market.eid_product_summaries import comprehensive_fee, summary_identities
from pam.market.fund_announcements import extract_pdf


def audit(scope_path: Path, snapshot_path: Path, evidence_dir: Path) -> dict:
    _, leads = scope_rows(scope_path)
    snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
    if snapshot['scope_sha256'] != sha256(scope_path.read_bytes()).hexdigest():
        raise ValueError('DIVIDEND_AUDIT_SCOPE_HASH')
    known = {row['parent_code']: row for row in leads}
    observed_on = date.fromisoformat(snapshot['observed_on'])
    errors = []
    for record in snapshot['records']:
        parent = record['parent_code']
        if parent not in known or record['eid_fund_id'] != known[parent]['eid_fund_id']:
            errors.append((parent, 'PARENT_SCOPE'))
            continue
        evidence = record['evidence']
        originals = {}
        for item in evidence:
            body = (evidence_dir / item['sha256']).read_bytes()
            if sha256(body).hexdigest() != item['sha256']:
                errors.append((parent, 'ORIGINAL_HASH'))
            originals[item['sha256']] = body
        details = [item for item in evidence if item['kind'] == 'detail']
        if len(details) != 1:
            errors.append((parent, 'DETAIL_COUNT'))
            continue
        if record['status'] != 'UNVERIFIED':
            parsed = parse_detail(originals[details[0]['sha256']], parent=parent,
                                  fund_id=record['eid_fund_id'], observed_on=observed_on)
            if (parsed['fund_name'], parsed['shares']) != (record['fund_name'],
                    [{key: share[key] for key in ('code', 'share_name', 'classification', 'nav')}
                     for share in record['shares']]):
                errors.append((parent, 'DETAIL_PROJECTION'))
        catalog_rows = {}
        for item in evidence:
            if item['kind'] == 'summary_catalog':
                _, rows = summary_catalog(originals[item['sha256']], parent, observed_on)
                catalog_rows.update({str(row['uploadInfoId']): row for row in rows})
        unreadable_dates = []
        for item in evidence:
            if item['kind'] != 'summary_document':
                continue
            instance = parse_qs(urlsplit(item['url']).query).get('instanceid', [None])[0]
            row = catalog_rows.get(instance)
            if row is None:
                errors.append((parent, 'DOCUMENT_NOT_IN_CATALOG'))
                continue
            try:
                summary_identities(extract_pdf(originals[item['sha256']]))
            except (ValueError, UnicodeError):
                unreadable_dates.append(row['reportSendDate'])
        for share in record['shares']:
            fee = share.get('fee')
            if not fee:
                continue
            if any(published > fee['publication_date'] for published in unreadable_dates):
                errors.append((share['code'], 'FEE_OLDER_THAN_UNREADABLE_DOCUMENT'))
            if fee['document_sha256'] not in originals:
                errors.append((share['code'], 'FEE_ORIGINAL_MISSING'))
                continue
            body = originals[fee['document_sha256']]
            text = extract_pdf(body)
            if (share['code'], 'CNY') not in summary_identities(text):
                errors.append((share['code'], 'FEE_SHARE_IDENTITY'))
                continue
            expected = comprehensive_fee(text, code=share['code'])
            if ((fee['comprehensive_rate'], fee['reason']) !=
                    (expected['comprehensive_rate'], expected['comprehensive_rate_reason'])):
                errors.append((share['code'], 'FEE_VALUE_OR_AMBIGUITY'))
    return dict(leads=len(snapshot['records']), shares=sum(len(r['shares']) for r in snapshot['records']),
                navs=sum(s['nav'] is not None for r in snapshot['records'] for s in r['shares']),
                fees=sum(s.get('fee', {}).get('comprehensive_rate') is not None
                         for r in snapshot['records'] for s in r['shares']),
                statuses=dict(Counter(r['status'] for r in snapshot['records'])), errors=errors)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', type=Path, default=SCOPE)
    parser.add_argument('--snapshot', type=Path, default=SNAPSHOT)
    parser.add_argument('--evidence-dir', type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()
    result = audit(args.scope, args.snapshot, args.evidence_dir)
    print(json.dumps(result, ensure_ascii=True))
    if result['errors']:
        raise SystemExit(1)
