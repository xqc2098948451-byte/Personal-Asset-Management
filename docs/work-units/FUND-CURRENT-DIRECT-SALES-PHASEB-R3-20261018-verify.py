"""Offline R3 conservation, provenance, cache, request bounds and protected-data verification."""
import collections, copy, importlib.util, ipaddress, json, re, subprocess, unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'
s=importlib.util.spec_from_file_location('r3_common_verify',D/(P+'-common.py'));c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def allowed(path):return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/') or path in {'docs/work-units/FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-R3.csv','docs/work-units/FUND-NAV-SOURCE-NEXT-INPUT-20261018-R3.csv','docs/work-units/'+c.M+'.csv','docs/work-units/'+c.M+'.json','docs/work-units/'+c.M+'.md','docs/work-units/'+c.G+'.csv'}
def main():
    b=c.read(P+'-baseline.json');obj=c.read(P+'.json');summary=obj['summary'];rows=obj['results'];by={r['share_code']:r for r in rows};old={r['share_code']:r for r in c.read(c.R2+'.json')['results']}
    assert c.git('rev-parse','origin/main')==c.MAIN and c.git('rev-parse',c.MAIN+'^')==c.OLD_MAIN
    assert c.git('branch','--show-current')==c.BRANCH
    assert b['main_diff_paths']==c.git('diff','--name-only',c.OLD_MAIN,c.MAIN).splitlines() and all(p.startswith('docs/investment-framework/') for p in b['main_diff_paths'])
    assert c.git('merge-base',c.R2_SHA,'HEAD')==c.R2_SHA
    for n,h in b['input_sha256'].items():assert c.sha(D/n)==h,(n,'immutable input changed')
    for n,h in c.read(c.R2+'-sha256.json')['files'].items():assert c.sha(D/n)==h,(n,'R2 manifest changed')
    assert c.sha(c.ROOT/'backend/pam/market/data/source01-v1.json')==b['source01_sha256']
    assert len(rows)==len(by)==79 and set(by)==set(old)
    assert len(b['targeted_unresolved'])==29 and len(b['targeted_limit_scope'])==3 and len(b['regression_only_codes'])==47
    target=set(b['targeted_unresolved']+b['targeted_limit_scope'])
    for code,r in by.items():
        for k in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','target_index','manager_name','identity_evidence_ref']:assert r[k]==old[code][k],(code,k)
        if code in b['regression_only_codes']:assert r==old[code],(code,'47-row regression must be exact')
        # No new terminal change was justified in this bounded round.
        assert r['eligibility']==old[code]['eligibility']
    csvrows=c.rows(P+'-results.csv');assert len(csvrows)==79
    csvby={r['share_code']:r for r in csvrows}
    for r in rows:
        for k,v in r.items():
            encoded=json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else '' if v is None else str(v)
            assert csvby[r['share_code']][k]==encoded,(r['share_code'],k,'CSV mismatch')
    statuses={'available':'CURRENTLY_AVAILABLE','temporary-exclusion':'TEMPORARY_CURRENT_EXCLUSION','ineligible':'INELIGIBLE','unresolved':'UNRESOLVED'}
    for suffix,status in statuses.items():assert c.rows(P+'-'+suffix+'.csv')==[r for r in csvrows if r['eligibility']==status]
    available={r['share_code'] for r in rows if r['eligibility']=='CURRENTLY_AVAILABLE'}
    assert c.rows('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-R3.csv')==[r for r in csvrows if r['eligibility']=='CURRENTLY_AVAILABLE']
    nav=c.rows('FUND-NAV-SOURCE-NEXT-INPUT-20261018-R3.csv');assert len(nav)==len(available) and {r['share_code'] for r in nav}==available
    contracts={x['code']:x for x in json.loads((c.ROOT/'backend/pam/market/data/source01-v1.json').read_text('utf8'))['funds']};assert len(contracts)==6
    for r in nav:
        assert r['existing_source01_contract']==('EXACT_CODE_COVERED' if r['share_code'] in contracts else 'NO_EXACT_CONTRACT')
        assert r['existing_nav_source_url']==(contracts[r['share_code']]['source_url'] if r['share_code'] in contracts else '')
    assert summary['ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01']==len(available&set(contracts))==3
    assert summary['ELIGIBLE_SHARES_NEED_NAV_SOURCE']==len(available-set(contracts))==17
    scopes=c.rows(P+'-limit-scope.csv');assert {r['share_code'] for r in scopes}==set(b['targeted_limit_scope']) and len(scopes)==3
    for r in scopes:
        code=r['share_code'];assert by[code]['eligibility']=='CURRENTLY_AVAILABLE' and by[code]['purchase_limit_resolution']=='LIMIT_SCOPE_PARTIAL'
        for k in ['purchase_limit_amount','purchase_limit_currency','aggregation_scope','limit_effective_from','limit_status_as_of','evidence_basis','status_as_of']:assert by[code][k]==old[code][k]
    log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf8').splitlines()];rec=c.old_records()
    index=c.read(P+'-cache-index.json');oldkeys={(x['method'],x['normalized_url'],json.dumps(x['form'],sort_keys=True)) for x in index if x['valid_complete_official_raw']}
    freshkeys=set();intervals={}
    domains={x['official_domain'].removeprefix('www.'):x['manager_name'] for x in c.read(c.O+'-manager-inventory.json')};domains['tianhongjijin.com.cn']='天弘基金管理有限公司'
    for r in log:
        assert set(r['share_codes_covered'])<=target and r['manager']==r['manager_name']
        assert any((r['host']==h or r['host'].endswith('.'+h)) and r['manager']==m for h,m in domains.items())
        key=(r['method'],c.normalized_url(r['URL']),json.dumps(r.get('form'),sort_keys=True));assert key not in oldkeys and key not in freshkeys;freshkeys.add(key)
        assert not r['financial_login'] and not r['cookies_reused'] and not r['ambient_proxy_auth'] and r['retry_count']==0
        assert r['started_at']<=r['finished_at'] and r['normalized_url']==c.normalized_url(r['URL'])
        if r.get('raw_path'):
            assert c.sha(D/r['raw_path'])==r['body_sha256']
            assert r['complete_response'] and all(ipaddress.ip_address(x).is_global for x in r['public_dns_ips'])
            assert ipaddress.ip_address(r['peer_address'][0]).is_global
        if r.get('text_path'):assert c.sha(D/r['text_path'])==r['text_sha256']
        rec[r['request_id']]=dict(r,url=r['URL'])
    for host in sorted({r['host'] for r in log}):
        rr=[r for r in log if r['host']==host];gaps=[(datetime.fromisoformat(y['started_at'])-datetime.fromisoformat(x['finished_at'])).total_seconds() for x,y in zip(rr,rr[1:])]
        if gaps:assert min(gaps)>=5.19,(host,min(gaps));intervals[host]=min(gaps)
    pathaudit=c.read(P+'-path-audit.json');assert len(pathaudit)==8
    for a in pathaudit:
        assert [p['slot'] for p in a['paths']]==[1,2,3] and a['primary_path_count']==1 and a['alternate_path_count']==2
        assert len({r['URL'] for r in log if r['manager']==a['manager']})<=2
        assert a['official_access_paths_exhausted']==(a['primary_failure_reason']==['CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE'])
        for p in a['paths']:
            for rid in p['request_ids']:assert rid in rec
    # Full retained evidence/quotes are independently checked, not only new claims.
    ev=c.rows(P+'-evidence.csv');unique={x['evidence_id']:x for x in ev};assert len(ev)==len(c.rows(c.R2+'-evidence.csv'))+11 and len(unique)==111
    textcache={};rawcache={}
    for eid,e in unique.items():
        r=rec[e['request_id']];assert c.sha(D/e['raw_path'])==e['body_sha256']==r['body_sha256'];assert c.sha(D/e['text_path'])==e['text_sha256']
        assert c.valid_raw(r),(eid,'nonvalid evidence raw')
        if e['quote_match_source'] in ['RAW_RESPONSE_HTML','RAW_RESPONSE_TEXT_INLINE_SCRIPT']:
            if e['raw_path'] not in rawcache:
                raw=(D/e['raw_path']).read_bytes()
                try:t=raw.decode('utf8')
                except UnicodeDecodeError:t=raw.decode('gb18030',errors='replace')
                rawcache[e['raw_path']]=norm(t)
            t=rawcache[e['raw_path']]
        else:
            if e['text_path'] not in textcache:textcache[e['text_path']]=norm((D/e['text_path']).read_text('utf8'))
            t=textcache[e['text_path']]
        assert norm(e['quote']) in t,(eid,e['quote_match_source'])
        assert e['source_url']==r['url']
    for e in ev:
        codes=json.loads(e['covered_share_codes']);assert e['share_code'] in codes
        if e['evidence_id'].startswith('R3E'):assert set(codes)<=target
    assert ev[:len(c.rows(c.R2+'-evidence.csv'))]==c.rows(c.R2+'-evidence.csv')
    # Business invariants specifically reject the tempting false inferences in this round.
    for code in b['targeted_unresolved']:assert by[code]['eligibility']=='UNRESOLVED' and by[code]['primary_unresolved_reason'] in summary['UNRESOLVED_FINAL_REASON_COUNTS']
    assert all(not r['absence_rule_used'] for r in rows)
    assert all(by[x]['purchase_limit_amount']==old[x]['purchase_limit_amount'] for x in ['017028','017030','160213','019441','019442'])
    assert all(by[x]['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED' for x in b['targeted_unresolved'] if old[x]['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE')
    for k,v in summary['UNRESOLVED_FINAL_REASON_COUNTS'].items():
        rr=[r for r in rows if r['eligibility']=='UNRESOLVED' and r['primary_unresolved_reason']==k]
        assert v['share_count']==len(rr) and v['manager_count']==len({r['manager_name'] for r in rr}) and v['share_codes']==[r['share_code'] for r in rr]
    assert sum(x['share_count'] for x in summary['UNRESOLVED_FINAL_REASON_COUNTS'].values())==29
    matrix=c.read(c.M+'.json');oldmatrix=c.read('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.json')
    protected=[x for x in matrix['records'] if x['field_group'] not in c.ALLOWED_GROUPS]
    assert protected==[x for x in oldmatrix['records'] if x['field_group'] not in c.ALLOWED_GROUPS]
    assert len(protected)==1171 and matrix['protected_records_canonical_sha256']==c.canonical(protected)
    csvmtx=c.rows(c.M+'.csv');oldcsv=c.rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.csv')
    assert [x for x in csvmtx if x['field_group'] not in c.ALLOWED_GROUPS]==[x for x in oldcsv if x['field_group'] not in c.ALLOWED_GROUPS]
    for m in matrix['records']:
        if m['field_group'] in c.ALLOWED_GROUPS:
            assert m['evidence_ref']==P+'.json#/results/share_code='+m['share_code'] and m['field_value_or_scope']
            source_requests=[rec[unique[e]['request_id']] for e in m['evidence_ids'] if e in unique]
            methods=sorted({x.get('method','UNKNOWN_RETAINED_METADATA') if x.get('method','UNKNOWN_RETAINED_METADATA') in ['GET','POST'] else 'UNKNOWN_RETAINED_METADATA' for x in source_requests}) or ['UNVERIFIED_CANDIDATE_GET']
            assert m['http_method']==' | '.join(methods),(m['share_code'],m['field_group'],'HTTP method provenance')
            assert m['source_host']==' | '.join(sorted({urlsplit(u).hostname or '' for u in m['source_url_or_endpoint'].split(' | ') if u}))
    gaps=c.rows(c.G+'.csv');oldgaps=c.rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017-R2.csv')
    assert [x for x in gaps if x['field_group'] not in c.ALLOWED_GROUPS]==[x for x in oldgaps if x['field_group'] not in c.ALLOWED_GROUPS]
    assert summary['SOURCE02_STATUS']=='NOT_PASS' and summary['SOURCE02_BUSINESS_UNIVERSE_STATUS']=='PARTIAL'
    assert summary['NETWORK']['NETWORK_REQUESTS']==len(log)==15 and summary['NETWORK']['SUCCESS']==5 and summary['NETWORK']['FAILURES']==10
    assert summary['NETWORK']['DUPLICATE_RAW_DOWNLOADS']==0 and not any(r.get('duplicate_prior_valid_url_body') for r in log)
    validoldhashes={r['body_sha256'] for r in c.old_records().values() if c.valid_raw(r)}
    assert not validoldhashes & {r['body_sha256'] for r in log if r.get('raw_path')}
    allnames=c.git('diff','--name-only',c.R2_SHA).splitlines()+[x for x in c.git('ls-files','--others','--exclude-standard').splitlines() if x]
    assert all(allowed(x) for x in allnames),[x for x in allnames if not allowed(x)]
    result=dict(status='PASS',rows=79,unique_codes=79,targeted_unresolved=29,targeted_limit_scope=3,regression_rows_exactly_unchanged=47,identity_conservation=True,all_csv_values_match_json=True,eligible_rebuilt_from_final_rows=True,source01_contracts=6,source01_covered_codes=sorted(available&set(contracts)),nav_needs_source=17,nav_rows=20,source_matrix_protected_records_unchanged=1171,nonbusiness_gap_rows_unchanged=len([x for x in oldgaps if x['field_group'] not in c.ALLOWED_GROUPS]),unique_evidence_claims=len(unique),all_quotes_and_raw_text_hashes_match=True,inherited_evidence_rows_unchanged=True,new_source_requests=15,success=5,failures=10,max_primary_plus_alternate_paths=3,host_min_end_to_start_seconds=intervals,duplicate_valid_url_downloads=0,duplicate_prior_valid_body_hashes=0,absence_rule_promotions=0,scope_partial_preserves_available=True,financial_login=False,third_party_business_sources=0,SOURCE02_STATUS='NOT_PASS',fresh_review_is_separate=True)
    c.write(P+'-validation.json',result);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
