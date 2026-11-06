"""Resume missing exact-share EID summary documents without refetching NAV."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode

from collect import (BASE, DEFAULT_EVIDENCE, EIDReader, SCOPE, SNAPSHOT,
                     scope_rows, summary_catalog, summary_url, SHANGHAI)
from pam.market.eid_product_summaries import comprehensive_fee, summary_identities
from pam.market.fund_announcements import extract_pdf


def save(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')
    temporary.replace(path)


def enrich(scope_path: Path, snapshot_path: Path, evidence_dir: Path, *, max_documents: int = 8) -> dict:
    scope_rows(scope_path)
    snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
    if snapshot['scope_sha256'] != sha256(scope_path.read_bytes()).hexdigest():
        raise ValueError('DIVIDEND_FEE_SCOPE_MISMATCH')
    observed_on = date.fromisoformat(snapshot['observed_on'])
    if observed_on != datetime.now(SHANGHAI).date():
        raise ValueError('DIVIDEND_FEE_ENRICH_DATE_CHANGED')
    reader = EIDReader(evidence_dir)
    try:
        for record in snapshot['records']:
            parent = record['parent_code']
            missing = {share['code'] for share in record['shares'] if 'fee' not in share}
            catalogs = [item for item in record['evidence'] if item['kind'] == 'summary_catalog']
            if not missing or not catalogs:
                continue
            total, rows = summary_catalog((evidence_dir / catalogs[0]['sha256']).read_bytes(), parent, observed_on)
            for offset in range(20, total, 20):
                url = summary_url(parent, observed_on-timedelta(days=366), observed_on, offset)
                body, evidence = reader.get(url, kind='summary_catalog')
                count, page = summary_catalog(body, parent, observed_on)
                if count != total:
                    raise ValueError('DIVIDEND_FEE_CATALOG_CHANGED')
                rows.extend(page)
                record['evidence'].append(evidence)
            if len(rows) != total or len({row['uploadInfoId'] for row in rows}) != total:
                raise ValueError('DIVIDEND_FEE_CATALOG_INCOMPLETE')
            fetched = {item['url'] for item in record['evidence'] if item['kind'] == 'summary_document'}
            # A newer unreadable PDF may belong to a missing share. Do not
            # substitute an older fee unless every inspected newer identity is known.
            unreadable = False
            for item in record['evidence']:
                if item['kind'] != 'summary_document':
                    continue
                try:
                    summary_identities(extract_pdf((evidence_dir / item['sha256']).read_bytes()))
                except (ValueError, UnicodeError):
                    unreadable = True
                    break
            if unreadable:
                record['issue'] = 'DIVIDEND_SUMMARY_NEWER_UNREADABLE'
                save(snapshot_path, snapshot)
                print(f'{parent} stopped_on_unreadable_document', flush=True)
                continue
            attempted = 0
            for row in sorted(rows, key=lambda item: (item['reportSendDate'], item['uploadInfoId']), reverse=True):
                if not missing or attempted >= max_documents:
                    break
                url = BASE + 'instance_show_pdf_id.do?' + urlencode({'instanceid': row['uploadInfoId']})
                if url in fetched:
                    continue
                document, evidence = reader.get(url, kind='summary_document')
                record['evidence'].append(evidence)
                fetched.add(url)
                attempted += 1
                try:
                    text = extract_pdf(document)
                    identities = {code for code, currency in summary_identities(text) if currency == 'CNY'}
                except (ValueError, UnicodeError):
                    record['issue'] = 'DIVIDEND_SUMMARY_NEWER_UNREADABLE'
                    break
                for share in record['shares']:
                    if share['code'] not in missing or share['code'] not in identities:
                        continue
                    fee = comprehensive_fee(text, code=share['code'])
                    share['fee'] = dict(comprehensive_rate=fee['comprehensive_rate'],
                                        reason=fee['comprehensive_rate_reason'],
                                        publication_date=row['reportSendDate'], document_url=url,
                                        document_sha256=evidence['sha256'])
                    missing.remove(share['code'])
            save(snapshot_path, snapshot)
            print(f'{parent} additional_documents={attempted} remaining_shares={len(missing)}', flush=True)
    finally:
        reader.close()
    return snapshot


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', type=Path, default=SCOPE)
    parser.add_argument('--snapshot', type=Path, default=SNAPSHOT)
    parser.add_argument('--evidence-dir', type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument('--max-documents', type=int, default=8)
    args = parser.parse_args()
    if not 0 <= args.max_documents <= 16:
        parser.error('max documents must be 0..16')
    result = enrich(args.scope, args.snapshot, args.evidence_dir, max_documents=args.max_documents)
    print(f"saved {len(result['records'])} research leads")
