"""Offline audit of scope, evidence, safety, derived inputs and conservation."""
import collections, csv, hashlib, importlib.util, ipaddress, json, pathlib, subprocess
D=pathlib.Path(__file__).resolve().parent;ROOT=D.parent.parent;P='FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018'
def rows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);assert len(r.fieldnames)==len(set(r.fieldnames)),n;return list(r)
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).rstrip('\r\n')
def main():
    b=rows('FUND-CURRENT-DIRECT-SALES-PHASEB-GT-WJ-REVISION-20261018-results.csv');r=rows('FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv');before={x['share_code']:x for x in b};after={x['share_code']:x for x in r};target={x['share_code'] for x in b if x['eligibility']=='UNRESOLVED'}
    assert len(r)==len(after)==len(b)==79 and set(before)==set(after)
    rv=rows(P+'-share-revalidation.csv');assert len(rv)==27 and {x['share_code'] for x in rv}==target
    identity=['parent_code','share_code','official_share_name','share_class','currency','currency_form','target_index','manager_name']
    for c in before:
        assert all(before[c][k]==after[c][k] for k in identity),(c,'IDENTITY_CHANGED')
        if c not in target:assert {k:after[c][k] for k in before[c]}==before[c],(c,'TERMINAL_ROW_CHANGED')
    changed=[c for c in before if before[c]['eligibility']!=after[c]['eligibility']]
    assert len(changed)==11 and set(changed)<=target
    for c in ['017028','017030','160213']:
        assert after[c]['direct_sales_eligibility']=='PROVEN'
        for k in ['direct_sales_qualified','direct_sales_provenance','direct_sales_decision_authority','direct_sales_observation_timestamp','prior_qualification_metadata_ref','gt_wj_evidence_provenance']:
            assert before[c][k]==after[c][k],(c,k,'OWNER_PROVENANCE_CHANGED')
        assert after[c]['purchase_status']=='TEMPORARILY_SUSPENDED' and after[c]['purchase_limit_amount']==''
        assert json.loads(after[c]['evidence_refs'])[:len(json.loads(before[c]['evidence_refs']))]==json.loads(before[c]['evidence_refs'])
    phase=read(P+'-phase-a-raw.json');assert phase['complete'] and len(phase['hosts'])==16
    s=importlib.util.spec_from_file_location('capture_verify',D/(P+'-capture.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    for ip,expected in [('8.8.8.8','PUBLIC_GLOBAL'),('198.18.0.65','BENCHMARK_198_18'),('198.19.255.255','BENCHMARK_198_18'),('10.0.0.1','PRIVATE'),('127.0.0.1','LOOPBACK'),('169.254.1.1','LINK_LOCAL'),('100.64.0.1','CGNAT'),('240.0.0.1','RESERVED'),('224.0.0.1','OTHER_NON_GLOBAL'),('::1','LOOPBACK'),('::ffff:198.18.0.1','BENCHMARK_198_18')]:assert m.classify(ip)==expected,(ip,m.classify(ip))
    for h in phase['hosts']:
        assert h['HOST_HTTP_ADMISSION']=='YES' and h['tcp_443_success']
        assert h['resolved_ipv4'] or h['resolved_ipv6']
        assert all(m.classify(x)=='PUBLIC_GLOBAL' for x in h['resolved_ipv4']+h['resolved_ipv6'])
        assert m.classify(h['remote_address'])=='PUBLIC_GLOBAL'
    expected_hosts={x['host'] for x in rows('FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018-hosts.csv')}|{'e.gtfund.com','st.gtfund.com','www.gtfund.com','www.wjasset.com'}
    assert {h['host'] for h in phase['hosts']}==expected_hosts
    assert len(phase['dns'])==48
    log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()];local=[x for x in log if x['transport']=='LOCAL_SYSTEM_STACK'];assert len(log)==39 and len(local)==38
    for x in local:
        assert x['started_at']>max(h['checked_at'] for h in phase['hosts'])
        assert all(m.classify(ip)=='PUBLIC_GLOBAL' for ip in x['resolved_target_ips'])
        if x.get('remote_address'):assert m.classify(x['remote_address'][0])=='PUBLIC_GLOBAL'
        assert not x['financial_login'] and not x['security_guard_bypass'] and not x['proxy_used'] and not x['cookies_reused']
        if x.get('raw_path'):assert sha(D/x['raw_path'])==x['body_sha256']
        if x.get('text_path'):assert sha(D/x['text_path'])==x['text_sha256']
    evidence=rows(P+'-evidence.csv');assert len({x['evidence_id'] for x in evidence})==len(evidence)
    for e in evidence:
        assert e['source_type']=='MANAGER_OFFICIAL_DIRECT_FETCH'
        req=next(x for x in local if x['request_id']==e['request_id']);assert e['official_url']==req['url']
        if e['raw_path']:assert sha(D/e['raw_path'])==e['body_sha256']
    # No parent/sibling response is used as an exact EF class decision.
    for c in [x['share_code'] for x in rv if x['manager'].startswith('易方达')]:
        ev=next(x for x in evidence if x['evidence_id']=='AR-EF-'+c+'-STATUS')
        assert '/tradestatus/'+c+'?date=' in ev['official_url']
        page=next(x for x in local if x['url']==f'https://www.efunds.com.cn/fund/{c}.shtml');raw=(D/page['raw_path']).read_text('utf-8');assert '/tradestatus/'+c+'?date=' in raw
    for stem in ['MATRIX','GAPS']:
        old=rows('FUND-OFFICIAL-SOURCE-CHANNEL-'+stem+'-20261018-GT-WJ-REVISION.csv');new=rows('FUND-OFFICIAL-SOURCE-CHANNEL-'+stem+'-20261018-ACCESS-RECOVERY.csv');assert len(new)==len(old)+27
        for a,z in zip(old,new):
            assert a['field_group']==z['field_group'] and a['share_code']==z['share_code']
            if a['share_code'] not in target or a['field_group'] not in ['DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT']:assert a==z,(stem,a['share_code'],a['field_group'],'PROTECTED_RECORD_CHANGED')
        assert all(x['field_group']=='ACCESS_DIAGNOSTIC_STATUS' for x in new[len(old):])
    eligible=rows('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-ACCESS-RECOVERY.csv');assert eligible==[x for x in r if x['eligibility']=='CURRENTLY_AVAILABLE']
    nav=rows('FUND-NAV-SOURCE-NEXT-INPUT-20261018-ACCESS-RECOVERY.csv');assert {x['share_code'] for x in nav}=={x['share_code'] for x in eligible} and len(nav)==len(eligible)
    source=ROOT/'backend/pam/market/data/source01-v1.json';source_base=subprocess.check_output(['git','show','51e13e9b444df0d28f7f3258eeafa4868f070433:backend/pam/market/data/source01-v1.json'],cwd=ROOT);assert source.read_bytes().replace(b'\r\n',b'\n')==source_base.replace(b'\r\n',b'\n')
    source_codes={x['code'] for x in json.loads(source.read_text('utf-8'))['funds']};assert len(source_codes)==6
    assert sum(x['share_code'] in source_codes for x in eligible)==3
    summary=read(P+'.json')['summary'];assert summary['SOURCE02_STATUS']=='NOT_PASS'
    assert summary['FINAL_79']==dict(collections.Counter(x['eligibility'] for x in r))
    assert summary['NETWORK']['SUCCESS']+summary['NETWORK']['FAILURES']==len(log)
    assert summary['NETWORK']['SUCCESS']==sum(x['access_result']=='ACCESS_RESOLVED' for x in log)
    assert git('rev-parse','origin/main')==summary['CURRENT_MAIN_SHA']
    for x in git('status','--porcelain','--untracked-files=all').splitlines():
        path=x[3:];assert path.startswith('docs/work-units/'),path
    audit=dict(verdict='PASS',checks=dict(rows=79,unique_codes=79,target_set=27,terminal_original_columns_inherited=52,changed_eligibility_rows=11,public_hosts=16,dns_observation_rows=48,guarded_local_requests=38,external_diagnostic_only_requests=1,exact_ef_transaction_bindings=8,gt_owner_provenance_preserved=3,protected_matrix_and_gap_records_identical=True,eligible_exact_rows=len(eligible),source01_exact_covered=3,needs_nav_source=len(eligible)-3,source02_status='NOT_PASS',production_files_changed=0),counts=summary['FINAL_79'],source01_sha256=sha(source),independent_review=summary['INDEPENDENT_ACCURACY_REVIEW'])
    (D/(P+'-validation.json')).write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(audit,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
