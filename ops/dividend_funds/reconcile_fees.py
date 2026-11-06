"""Conservatively reconcile extracted fees with exact-share archived PDF text."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from collect import DEFAULT_EVIDENCE, SCOPE, SNAPSHOT, scope_rows, summary_catalog
from pam.market.eid_product_summaries import comprehensive_fee, summary_identities
from pam.market.fund_announcements import extract_pdf


def reconcile(scope_path: Path, snapshot_path: Path, evidence_dir: Path) -> dict:
    scope_rows(scope_path)
    snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
    if snapshot['scope_sha256'] != sha256(scope_path.read_bytes()).hexdigest():
        raise ValueError('DIVIDEND_RECONCILE_SCOPE_MISMATCH')
    cache = {}
    corrected, withheld = [], []
    for record in snapshot['records']:
        catalog = {}
        for item in record['evidence']:
            if item['kind'] == 'summary_catalog':
                _, rows = summary_catalog((evidence_dir/item['sha256']).read_bytes(),
                                          record['parent_code'], date.fromisoformat(snapshot['observed_on']))
                catalog.update({str(row['uploadInfoId']): row for row in rows})
        unknown_dates = []
        for item in record['evidence']:
            if item['kind'] != 'summary_document':
                continue
            identity = item['sha256']
            if identity not in cache:
                cache[identity] = extract_pdf((evidence_dir/identity).read_bytes())
            instance = parse_qs(urlsplit(item['url']).query).get('instanceid', [None])[0]
            if instance not in catalog:
                raise ValueError('DIVIDEND_RECONCILE_DOCUMENT_CATALOG')
            try:
                summary_identities(cache[identity])
            except (ValueError, UnicodeError):
                unknown_dates.append(catalog[instance]['reportSendDate'])
        for share in record['shares']:
            fee = share.get('fee')
            if fee is None:
                continue
            if any(day > fee['publication_date'] for day in unknown_dates):
                del share['fee']
                record['issue'] = 'DIVIDEND_SUMMARY_NEWER_UNREADABLE'
                withheld.append(share['code'])
                continue
            parsed = comprehensive_fee(cache[fee['document_sha256']], code=share['code'])
            expected = (parsed['comprehensive_rate'], parsed['comprehensive_rate_reason'])
            if (fee['comprehensive_rate'], fee['reason']) != expected:
                fee['comprehensive_rate'], fee['reason'] = expected
                corrected.append(share['code'])
    temporary = snapshot_path.with_suffix(snapshot_path.suffix+'.tmp')
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')
    temporary.replace(snapshot_path)
    return dict(corrected=corrected, withheld=withheld)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', type=Path, default=SCOPE)
    parser.add_argument('--snapshot', type=Path, default=SNAPSHOT)
    parser.add_argument('--evidence-dir', type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()
    print(json.dumps(reconcile(args.scope, args.snapshot, args.evidence_dir), ensure_ascii=True))
