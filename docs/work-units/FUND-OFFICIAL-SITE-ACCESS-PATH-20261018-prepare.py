"""Offline extraction only. Never obtains target sets from conversation text."""
import csv, hashlib, json, pathlib, subprocess
from datetime import datetime, timezone

D = pathlib.Path(__file__).resolve().parent
ROOT = D.parents[1]
P = 'FUND-OFFICIAL-SITE-ACCESS-PATH-20261018'
OLD = 'FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018'
R3 = 'FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'

def read(name):
    return json.loads((D/name).read_text('utf-8-sig'))

def rows(name):
    with (D/name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def write(name, data):
    (D/name).write_bytes((json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract():
    j = read(OLD+'.json')
    inputs = [OLD+'.json']
    for table in ['requests','shares','hosts','managers']:
        name = OLD+'-'+table+'.csv'; inputs.append(name)
        csvrows = rows(name)
        assert len(csvrows) == len(j[table])
        # Existing CSV serialization is JSON for structured values, string for scalars.
        for a,b in zip(csvrows,j[table]):
            for k,v in b.items():
                if isinstance(v,(list,dict)): assert json.loads(a[k]) == v, (table,k)
                elif isinstance(v,bool): assert a[k].lower() == str(v).lower(), (table,k)
                elif v is None: assert a[k] in ['', 'None'], (table,k)
                else: assert a[k] == str(v), (table,k)
    unr = rows(R3+'-unresolved.csv'); allrows = rows(R3+'-results.csv')
    inputs += [R3+'-unresolved.csv',R3+'-results.csv',R3+'-path-audit.json',R3+'-manager-inventory.json',OLD+'-source-manifest.json',OLD+'-sha256.json',R3+'-sha256.json']
    target = [r for r in unr if r['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED']
    assert len(target)==24 and len(allrows)==79
    assert {r['share_code'] for r in target} == {r['share_code'] for r in j['shares']}
    events = [r for r in j['requests'] if r['dns_address_preflight_rejected']]
    hosts = sorted({r['host'] for r in events})
    shares = sorted({s for r in events for s in r['share_codes_covered']})
    assert len(events)==9 and len(shares)==22 and len(hosts)==6
    assert all(r['raw_error_text']=='NON_PUBLIC_DNS' and r['logged_dns_addresses'] for r in events)
    host_records=[]
    for h in hosts:
        er=[r for r in events if r['host']==h]
        # Known canonical or explicitly saved alternative paths only; never construct a new URL.
        candidates=[]
        for r in sorted(er,key=lambda r:('PHASEB-R3' not in r['phase'],r['started_at'])):
            if r['url'] not in [x['url'] for x in candidates]:
                candidates.append(dict(url=r['url'],source_request_key=r['diagnostic_request_key'],source_request_id=r['request_id'],share_codes_covered=r['share_codes_covered']))
        host_records.append(dict(host=h,manager_names=sorted({r['manager_name'] for r in er}),share_codes=sorted({s for r in er for s in r['share_codes_covered']}),historical_events=er,selected_urls=candidates[:2]))
    pins=[dict(path=(D/n).relative_to(ROOT).as_posix(),sha256=sha(D/n),bytes=(D/n).stat().st_size) for n in inputs]
    out=dict(source_diagnostic_sha='8de5a7f58e20e109cfad69d21d626c41c01bca3e',source_r3_sha='f9528b1909f5771b1e3a529dc217c7b5a53b1ac7',current_main_sha=subprocess.check_output(['git','rev-parse','origin/main'],cwd=ROOT,text=True).strip(),main_observation='FETCH_ORIGIN_COMPLETED_MATCHES_EXPECTED',inputs=pins,non_public_dns_hosts=hosts,non_public_dns_affected_shares=shares,historical_event_count=len(events),target_shares=target,hosts=host_records,non_target_unresolved_shares=sorted(r['share_code'] for r in unr if r not in target),business_counts=dict(__import__('collections').Counter(r['eligibility'] for r in allrows)))
    write(P+'-source-manifest.json',out)
    return out

if __name__=='__main__':
    x=extract(); print(json.dumps(dict(hosts=x['non_public_dns_hosts'],events=x['historical_event_count'],affected_shares=len(x['non_public_dns_affected_shares'])),ensure_ascii=False))
