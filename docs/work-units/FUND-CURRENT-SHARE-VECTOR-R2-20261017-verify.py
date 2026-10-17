"""Offline structural/provenance verification. It does not approve completeness."""
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r2_research',HERE/'FUND-CURRENT-SHARE-VECTOR-R2-20261017-research.py')
U=importlib.util.module_from_spec(spec);spec.loader.exec_module(U)
ROOT=HERE.parent.parent

def check(write=True):
    baseline=U.read(U.P+'-baseline.json');j=U.read(U.P+'.json');R=U.records()
    for name,h in baseline['input_sha256'].items():
        assert U.sha(HERE/name)==h
        blob=subprocess.check_output(['git','show',U.BASE+':docs/work-units/'+name],cwd=ROOT)
        assert hashlib.sha256(blob).hexdigest()==h,name
    # Reused bodies must be the actual immutable R1 Git blobs, not an unverified checkout.
    tree={}
    for line in subprocess.check_output(['git','ls-tree','-r',U.REJECTED],cwd=ROOT).decode().splitlines():
        meta,path=line.split('\t',1);tree[path]=meta.split()[2]
    reused=U.read(U.P+'-reused-evidence.json')
    for r in reused:
        b=(HERE/r['path']).read_bytes()
        assert hashlib.sha256(b).hexdigest()==r['sha256']
        assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==tree[r['source_git_path']]
    families=U.read('FUND-OFFICIAL-SOURCE-CHANNEL-MANAGER-FAMILIES-20261017.json')
    domains={f['official_domain'].removeprefix('www.') for f in families}|{'eid.csrc.gov.cn'}
    new=[r for r in R.values() if r['provenance']=='R2_NEW_REQUEST']
    for r in R.values():
        host=urlsplit(r['url']).hostname
        assert any(host==d or host.endswith('.'+d) for d in domains),r['url']
        assert r['retry']==0 and not r['financial_login'] and not r['cookies_reused']
        if r.get('raw_path'):assert U.sha(HERE/r['raw_path'])==r['body_sha256']
        if r.get('text_path'):assert U.sha(HERE/r['text_path'])==r['text_sha256']
    intervals=[]
    for a,b in zip(new,new[1:]):
        start=datetime.fromisoformat(b['request_start']);previous=datetime.fromisoformat(a['request_start'])
        assert start>=datetime.fromisoformat(a['request_end'])
        intervals.append((start-previous).total_seconds())
    assert min(intervals)>=5.1 and len(new)<=180
    stopped=set()
    for r in new:
        assert r['source_host'] not in stopped
        if r['host_stop']:stopped.add(r['source_host'])
    source01=ROOT/'backend/pam/market/data/source01-v1.json'
    assert U.sha(source01)==baseline['source01_sha256']
    assert len(json.loads(source01.read_text('utf-8'))['funds'])==6
    assert not subprocess.check_output(['git','diff',U.BASE,'--','backend','frontend','.gpt-codex'],cwd=ROOT).strip()
    universe=U.rows('FUND-FINAL-UNIVERSE-20260630-R2.csv');prior=U.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv')
    fixed={r['primary_code'] for r in universe if r['is_otc_target'].lower()=='true'}
    assert len(universe)==14170 and fixed==set(j['parents']) and len(fixed)==23
    assert {s['share_code'] for s in j['shares'] if s['prior_known_share']}=={s['share_code'] for s in prior}
    assert len({s['share_code'] for s in j['shares']})==len(j['shares'])
    for s in j['shares']:
        if s['prior_known_share']:
            assert s['historical_identity_at_2026_06_30']['prior_share_record']==next(x for x in prior if x['share_code']==s['share_code'])
        assert s['current_active'] and s['share_existence_status']=='SHARE_EXISTENCE_PROVEN' and s['share_code_status']=='SHARE_CODE_PROVEN'
        assert s['share_class'] and s['currency'] in ['CNY','USD'] and s['currency_form'] in ['RMB','CASH','SPOT']
        assert s['date_searches'],s['share_code']
        if s['effective_date_status']=='EXACT':
            date=s['effective_from_exact'];assert date!='UNKNOWN'
            yy,mm,dd=date.split('-')
            pattern=yy+r'年0?'+str(int(mm))+r'月0?'+str(int(dd))+r'日'
            assert any(date in U.text(R[e['request_id']]) or re.search(pattern,U.compact(R[e['request_id']])) for e in s['date_evidence']),s['share_code']
        else:
            assert s['effective_from_exact']=='UNKNOWN'
            if s['effective_date_status']=='UPPER_BOUND_ONLY':assert s['effective_from_upper_bound']!='UNKNOWN'
        for e in s['identity_evidence']+s['date_evidence']:
            r=R[e['request_id']]
            assert r['HTTP_status']==200 and r['body_sha256']==e['body_sha256'] and e['locator']
    allowed_basis={'CURRENT_LEGAL_DOCUMENT_EXPLICIT_COMPLETE_SHARE_TABLE','CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION',
      'CURRENT_PRODUCT_SUMMARIES_PLUS_SHARE_CHANGE_CHAIN','MANAGER_CURRENT_PRODUCT_PAGE_PLUS_COMPLETE_CHANGE_CHAIN','MULTI_DOCUMENT_COMPLETE_ENUMERATION','UNRESOLVED'}
    for p,x in j['parents'].items():
        assert x['completeness_basis'] in allowed_basis
        assert x['enumeration_source_url'] and x['enumeration_hash'] and x['proof']
        assert x['change_chain']['pagination_complete'] and x['change_chain']['total_records']==x['change_chain']['records_verified']
        for e in x['proof']+[x['target_index_evidence']]:
            assert R[e['request_id']]['body_sha256']==e['body_sha256']
            if e['quote']:assert re.sub(r'\s+','',e['quote']) in U.compact(R[e['request_id']])
        if x['PARENT_SHARE_VECTOR_STATUS']!='UNRESOLVED':
            assert x['current_share_code_list_is_exhaustive'] and not x['unresolved_legal_share_signals'] and not x['unresolved_gaps']
            if x['PARENT_SHARE_VECTOR_STATUS']=='CLOSED_EXACT':assert all(s['effective_date_status']=='EXACT' for s in j['shares'] if s['parent_code']==p)
    extras=j['additional_legal_share_records']
    assert {s['share_code'] for s in extras if s['parent_code']=='019736'}=={'019738','019739'}
    assert all(s['current_active']=='UNKNOWN' and s['current_status']=='CURRENT_STATUS_UNRESOLVED' for s in extras)
    assert sum(not s['share_code'] for s in extras)==2
    assert j['sentinels']['015518_REVIEW']['USD_SPOT_SHARE']=='PROVEN'
    assert next(s for s in j['shares'] if s['share_code']=='015518')['currency_form']=='SPOT'
    csv_rows=U.rows(U.P+'.csv');assert len(csv_rows)==len(j['shares'])+len(extras)
    assert sum(x['record_kind']=='CONFIRMED_CURRENT_EXACT_SHARE' for x in csv_rows)==len(j['shares'])
    for s in j['shares']:
        row=next(x for x in csv_rows if x['share_code']==s['share_code'])
        for key in ['parent_code','official_share_name','share_class','currency','currency_form','effective_from_exact','effective_from_upper_bound','effective_date_status']:
            assert row[key]==s[key],(s['share_code'],key)
    assert len(U.rows(U.P+'-effective-dates.csv'))==len(csv_rows)
    assert len(U.rows(U.P+'-parent-closure.csv'))==len(fixed)
    delta=U.rows(U.P+'-delta.csv')
    assert sum(d['event']=='UNCHANGED_CURRENT_SHARE' for d in delta)==len(prior)
    assert sum(d['event']=='NEWLY_DISCOVERED_CURRENT_SHARE' for d in delta)==sum(not s['prior_known_share'] for s in j['shares'])
    assert j['summary']['PHASE_B_STATUS']=='NOT_PERFORMED' and j['summary']['PHASE_B_READINESS']=='NOT_READY'
    assert j['source02_status']=='NOT_PASS'
    for name in ['FUND-CURRENT-DIRECT-SALES-20261017.csv','FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017.csv','FUND-NAV-SOURCE-NEXT-INPUT-20261017.csv','FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017-R2.csv']:
        assert not (HERE/name).exists()
    result=dict(status='STRUCTURAL_AND_PROVENANCE_CHECKS_PASS',business_completeness='UNRESOLVED_NOT_APPROVED',
       parent_count=len(fixed),prior_records_conserved=len(prior),current_exact_records=len(j['shares']),additional_unresolved_legal_records=len(extras),
       reused_git_files_verified=len(reused),reused_request_receipts=j['summary']['REUSED_R1_REQUEST_RECEIPTS'],new_requests=len(new),
       minimum_new_request_interval_seconds=min(intervals),raw_and_text_hashes_verified=True,
       runtime_unchanged=True,source01_contracts_unchanged=6,phase_b='NOT_PERFORMED',summary=j['summary'])
    if write:(HERE/(U.P+'-validation.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(result,ensure_ascii=False))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--no-write',action='store_true');args=p.parse_args();check(not args.no_write)
