"""Read-only diagnosis of immutable handoff and existing EID evidence."""
from pathlib import Path
import collections, csv, hashlib, html, importlib.util, json, re

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs/work-units'
PREFIX = 'FUND-MANAGER-SITE-CLOSURE-20261017'
spec = importlib.util.spec_from_file_location('immutable_eid', DOCS / 'FUND-EID-FINAL-PASS-20261016-eid-final-pass.py')
eid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eid)

def read_csv(name):
    with (DOCS / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))

def main():
    source = DOCS / 'FUND-EID-FINAL-PASS-20261016-manager-site-required.csv'
    rows = read_csv(source.name)
    assert len(rows) == len({r['primary_code'] for r in rows}) == 283
    codes = {r['primary_code'] for r in rows}
    evidence = collections.defaultdict(list)
    for row in read_csv('FUND-EID-FINAL-PASS-20261016-evidence.csv'):
        if row['primary_code'] in codes:
            evidence[row['primary_code']].append(row)
    metadata = collections.defaultdict(set)
    for row in read_csv('FUND-EID-METADATA-20261016-normalized-metadata.csv'):
        metadata[row['fundCode']].add(row['organName'])
    master = {r['primary_code']: r for r in read_csv('FUND-FINAL-RECONCILIATION-20261016-master.csv')}
    diagnosed = []
    for row in rows:
        code = row['primary_code']
        managers, domains, refs = set(), set(), []
        full_manager = ''
        short_manager = ''
        for ev in evidence[code]:
            path = Path(ev['raw_path'])
            if not path.exists():
                continue
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == ev['sha256']
            text = raw.decode('utf-8-sig', errors='replace')
            if ev['evidence_role'] == 'FRESH_FUND':
                try:
                    data = json.loads(text)
                    for fund in data.get('aaData', []):
                        if isinstance(fund, dict) and str(fund.get('code', '')).zfill(6) == code:
                            managers.add(fund.get('fundCompany', ''))
                            short_manager = fund.get('fundCompany', '')
                            refs.append({'role': ev['evidence_role'], 'path': str(path), 'sha256': ev['sha256']})
                except (ValueError, TypeError):
                    pass
            if ev['sha256'] == row['evidence_hash']:
                clean = html.unescape(re.sub('<[^>]+>', ' ', text))
                clean = re.sub(r'\s+', ' ', clean)
                # Homepage strings are navigation candidates, not accepted domain evidence.
                domains.update(re.findall(r'(?:https?://)?(?:www\.)[a-zA-Z0-9.-]+\.(?:com\.cn|com|cn|net)', clean))
                refs.append({'role': ev['evidence_role'], 'path': str(path), 'sha256': ev['sha256']})
                parsed = eid.Tables()
                parsed.feed(text)
                own_manager = next((x for x in parsed.rows if x['anchor']=='tabItem1_fundIntro' and x['occurrence_0']==0 and x['label']=='基金管理人'), None)
                if own_manager:
                    full_manager = own_manager['value']
                    managers.add(full_manager)
        diagnosed.append(dict(primary_code=code, official_name=row['official_name'],
            manager_short_name=short_manager, fund_manager_name=full_manager,
            eid_reason=row['decision_reason'], manager_candidates=sorted(x for x in managers if x),
            metadata_manager_candidates=sorted(metadata[code]), official_domain_candidates=sorted(domains),
            previous_names=json.loads(master[code]['all_official_names']),
            conflict_details=json.loads(master[code]['conflict_details']), mapping_refs=refs))
    manager_groups = collections.defaultdict(list)
    for fund in diagnosed:
        manager_groups[fund['manager_short_name']].append(fund)
    grouped = []
    for short, funds in manager_groups.items():
        grouped.append(dict(manager_short_name=short, fund_count=len(funds),
            manager_legal_names=sorted({f['fund_manager_name'] for f in funds if f['fund_manager_name']}),
            domain_candidates=sorted({re.sub(r'^https?://','',d).lower() for f in funds for d in f['official_domain_candidates']}),
            primary_codes=[f['primary_code'] for f in funds]))
    out = dict(input_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), input_rows=len(rows),
               unique_codes=len(codes), reason_counts=dict(collections.Counter(r['decision_reason'] for r in rows)),
               unique_managers=len(grouped), managers=grouped, funds=diagnosed)
    (DOCS / (PREFIX + '-diagnostic.json')).write_text(json.dumps(out, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in out.items() if k not in ('funds','managers')}, ensure_ascii=False))
    for group in sorted(grouped,key=lambda x:-x['fund_count']):
        print(group['fund_count'],group['manager_short_name'],' / '.join(group['manager_legal_names']), ' '.join(group['domain_candidates']))
    print('FOF', [(r['primary_code'], r['official_name']) for r in diagnosed if r['eid_reason']=='FOF_RELATION_NOT_RESOLVED'])
    print('MISSING', [(r['primary_code'], r['official_name']) for r in diagnosed if r['eid_reason']=='REPORT_BODY_NOT_AVAILABLE'])

if __name__ == '__main__':
    main()
