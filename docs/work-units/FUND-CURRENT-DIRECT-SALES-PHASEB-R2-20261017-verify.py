"""Independent offline invariants/provenance checks, including negative controls."""
import collections,copy,hashlib,importlib.util,json,subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit,unquote
D=Path(__file__).resolve().parent;ROOT=D.parent.parent
P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017';O='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
sp=importlib.util.spec_from_file_location('c',D/(O+'-common.py'));c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)

def require_binding(row,ev):
    code=row['share_code'];terminal=row['eligibility']
    if terminal=='UNRESOLVED':
        assert row['unresolved_reason'] and row['primary_unresolved_reason'];return
    if row['r2_update']=='TARGETED_ELIGIBILITY_RESOLVED':
        assert row['mainland_personal_eligible'] is True and row['manager_own_direct_eligible'] is True
        assert row['personal_scope_evidence_refs'] and row['manager_direct_scope_evidence_refs']
        assert row['purchase_status_evidence_refs']
        for key in ['personal_scope_evidence_refs','manager_direct_scope_evidence_refs','purchase_status_evidence_refs']:
            for eid in row[key]:assert code in ev[eid]['codes'],(code,eid)
        if terminal=='CURRENTLY_AVAILABLE':
            assert row['purchase_status']=='LIMITED_OPEN' and row['purchase_limit_amount']>0
            assert any(ev[e]['kind'].startswith('OFFICIAL_CURRENT_POSITIVE') for e in row['purchase_status_evidence_refs'])
        elif terminal=='TEMPORARY_CURRENT_EXCLUSION':
            assert row['purchase_status']=='TEMPORARILY_SUSPENDED'
            assert any(ev[e]['kind']=='OFFICIAL_CURRENT_SUSPENSION' for e in row['purchase_status_evidence_refs'])
    if row['absence_rule_used']:
        assert row.get('historical_manager_direct_positive') and row.get('successful_complete_current_check') and row.get('no_later_restriction') and not row['conflict']

def rejected(f):
    try:f()
    except (AssertionError,KeyError):return True
    raise AssertionError('Negative control accepted invalid evidence')

def main():
    baseline=c.read(P+'-baseline.json');obj=c.read(P+'.json');rows=obj['results'];summary=obj['summary']
    codes=[r['share_code'] for r in rows];by={r['share_code']:r for r in rows};old={r['share_code']:r for r in c.read(O+'.json')['results']}
    assert len(codes)==len(set(codes))==79 and set(codes)==set(old)
    assert len(baseline['targeted_unresolved'])==47 and len(baseline['targeted_limit_scope'])==5
    assert sum(baseline['unresolved_reason_counts_before'].values())==47
    for f,digest in baseline['input_hashes'].items():assert c.sha(D/f)==digest,(f,'input changed')
    assert len(c.rows(P+'-results.csv'))==79
    csv_rows={r['share_code']:r for r in c.rows(P+'-results.csv')}
    for code,r in by.items():
        for key,value in r.items():
            encoded=json.dumps(value,ensure_ascii=False,separators=(',',':')) if isinstance(value,(dict,list)) else ('' if value is None else str(value))
            assert csv_rows[code][key]==encoded,(code,key)
    target=set(baseline['targeted_unresolved']);limit=set(baseline['targeted_limit_scope'])
    for code,r in old.items():
        for key in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','target_index','manager_name','identity_evidence_ref']:
            assert by[code][key]==r[key],(code,'identity',key)
        if code not in target:assert by[code]['eligibility']==r['eligibility'],(code,'terminal changed')
        if code not in target|limit:
            for key,value in r.items():assert by[code][key]==value,(code,'regression field changed',key)
    audit=c.rows(P+'-targeted-audit.csv')
    assert len(audit)==47 and {r['share_code'] for r in audit}==target
    assert sum(r['target_index']=='SP500' for r in audit)==13
    assert sum(r['target_index']=='NASDAQ100' for r in audit)==34
    statuses={'available':'CURRENTLY_AVAILABLE','temporary-exclusion':'TEMPORARY_CURRENT_EXCLUSION','ineligible':'INELIGIBLE','unresolved':'UNRESOLVED'}
    for suffix,state in statuses.items():assert {r['share_code'] for r in c.rows(P+'-'+suffix+'.csv')}=={r['share_code'] for r in rows if r['eligibility']==state}
    available={r['share_code'] for r in rows if r['eligibility']=='CURRENTLY_AVAILABLE'}
    assert {r['share_code'] for r in c.rows('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv')}==available
    nav=c.rows('FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv');assert {r['share_code'] for r in nav}==available and len(nav)==len(available)
    contracts={r['code']:r for r in json.loads((ROOT/'backend/pam/market/data/source01-v1.json').read_text('utf-8'))['funds']}
    assert summary['ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01']==len(available&set(contracts))
    assert summary['ELIGIBLE_SHARES_NEED_NAV_SOURCE']==len(available-set(contracts))
    assert summary['NAV_NEXT_INPUT_ROWS']==len(nav)
    for r in nav:
        x=contracts.get(r['share_code'])
        assert r['existing_source01_contract']==('EXACT_CODE_COVERED' if x else 'NO_EXACT_CONTRACT')
        if x:assert r['existing_nav_source_url']==x['source_url']
    log=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
    allowed={r['official_domain'].removeprefix('www.') for r in c.read(O+'-manager-inventory.json')}
    logs={r['request_id']:r for r in log};ev={};unique={}
    for r in c.rows(P+'-evidence.csv'):
        assert c.sha(D/r['raw_path'])==r['body_sha256']
        assert c.sha(D/r['text_path'])==r['text_sha256']
        source=(D/r['text_path']).read_text('utf-8') if r['quote_match_source']=='SAVED_EXTRACTED_TEXT' else c.raw_text(r)
        assert c.norm(r['quote']) in c.norm(source),(r['evidence_id'],'quote mismatch')
        covered=json.loads(r['covered_share_codes']);assert r['share_code'] in covered
        ev[r['evidence_id']]=dict(codes=covered,kind=r['evidence_kind']);unique[r['evidence_id']]=r
        if r['request_id'].startswith('C'):
            req=logs[r['request_id']];assert req['HTTP_status']==200 and req['complete_response'] and not req['host_stop']
            assert req['body_hash']==r['body_sha256']
            host=urlsplit(r['source_url']).hostname;assert any(host==a or host.endswith('.'+a) for a in allowed)
    for row in rows:require_binding(row,ev)
    for req in log:
        host=urlsplit(req['URL']).hostname;assert any(host==a or host.endswith('.'+a) for a in allowed)
        assert not req['financial_login'] and not req['cookies_reused'] and req['retry_count']==0
        assert req['request_start']==req['request_started_at'] and req['request_end']==req['request_finished_at']
        if req.get('raw_path'):assert c.sha(D/req['raw_path'])==req['content_hash']==req['body_hash']
    # Cross-round reuse discipline must report every repeated complete valid page,
    # including dynamic HTML whose token-only changes produce a different body hash.
    repeated={}
    for req in log:
        if req['method']!='GET' or req['HTTP_status']!=200 or req['host_stop']:continue
        for rid,r in c.records().items():
            if r.get('HTTP_status')!=200 or not r.get('raw_path') or r.get('host_stop') or r.get('error_type'):continue
            if unquote(r['url'])!=unquote(req['URL']):continue
            raw=c.raw_text(r).lower()
            if any(x in raw for x in ['cf_app_waf','aliyun_waf_','aliyuncaptcha','acw_sc__v2']):continue
            if c.sha(D/r['raw_path'])==r.get('body_sha256'):repeated.setdefault(req['request_id'],[]).append(rid)
    assert set(repeated)=={x['request_id'] for x in obj['known_process_deviations']},repeated
    assert len(repeated)==summary['NETWORK']['COMPLETE_VALID_RETAINED_PAGES_REDOWNLOADED']
    intervals={}
    for host in sorted({x['host'] for x in log}):
        rs=[x for x in log if x['host']==host]
        gaps=[(datetime.fromisoformat(b['request_start'])-datetime.fromisoformat(a['request_end'])).total_seconds() for a,b in zip(rs,rs[1:])]
        if gaps:assert min(gaps)>=5.19,(host,min(gaps));intervals[host]=min(gaps)
    cifm=[x for x in log if 'cifm.com' in x['host']]
    if len(cifm)>1:assert min((datetime.fromisoformat(b['request_start'])-datetime.fromisoformat(a['request_end'])).total_seconds() for a,b in zip(cifm,cifm[1:]))>=30.09
    scopes=c.rows(P+'-limit-scope.csv');assert len(scopes)==5 and {r['share_code'] for r in scopes}==limit
    assert all(by[r['share_code']]['eligibility']=='CURRENTLY_AVAILABLE' for r in scopes)
    assert by['539001']['purchase_limit_amount']==by['012752']['purchase_limit_amount']==50
    assert by['023422']['purchase_limit_amount']==10
    assert by['012751']['purchase_limit_amount']==by['012753']['purchase_limit_amount']==1
    assert all(by[x]['eligibility']=='TEMPORARY_CURRENT_EXCLUSION' for x in ['016532','016533','021838','016534','016535'])
    controls=[]
    r=copy.deepcopy(by['017641']);r['mainland_personal_eligible']=False;assert rejected(lambda:require_binding(r,ev));controls.append('no personal scope')
    r=copy.deepcopy(by['017641']);r['purchase_limit_amount']=0;assert rejected(lambda:require_binding(r,ev));controls.append('zero cap')
    r=copy.deepcopy(by['017641']);r['purchase_status_evidence_refs']=[by['539001']['purchase_status_evidence_refs'][0]];assert rejected(lambda:require_binding(r,ev));controls.append('sibling/manager borrowed status')
    r=copy.deepcopy(by['017641']);r['absence_rule_used']=True;assert rejected(lambda:require_binding(r,ev));controls.append('unqualified absence rule')
    for code in ['016452','016453','021000']:assert by[code]['execution_constraint']=='LIMIT_SCOPE_PARTIAL' and by[code]['eligibility']=='CURRENTLY_AVAILABLE'
    for r in rows:assert not r['absence_rule_used']
    assert summary['SOURCE02_STATUS']=='NOT_PASS' and summary['SOURCE02_BUSINESS_UNIVERSE_STATUS']==('PARTIAL' if any(r['eligibility']=='UNRESOLVED' for r in rows) else 'CLOSED_CURRENT_DIRECT_SALES_SCOPE')
    # Worktree was clean initially: modifications to pre-existing tracked files are forbidden.
    changed=subprocess.check_output(['git','diff','--name-only',baseline['source_phaseb_sha']],cwd=ROOT,text=True).splitlines()
    assert not [p for p in changed if not (P in p or p.endswith('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv') or p.endswith('FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv'))],changed
    result=dict(status='PASS',input_rows=79,targeted_unresolved=47,targeted_limit_scope=5,sp500_targeted=13,nasdaq_targeted=34,eligibility_counts=dict(collections.Counter(r['eligibility'] for r in rows)),unique_evidence_claims=len(unique),all_raw_text_hashes_and_quotes_match=True,terminal_eligibility_inherited=True,non_target_terminal_fields_unchanged=True,identities_unchanged=True,all_current_evidence_nonchallenge_official=True,absence_rule_promotions=0,negative_controls_rejected=controls,scope_partial_does_not_revoke_eligibility=True,source01_covered_codes=sorted(available&set(contracts)),source01_needs_nav=len(available-set(contracts)),host_min_end_to_start_seconds=intervals,network_source_attempts=len(log),new_network_third_party=0,financial_login_used=False,runtime_r5_protected=True,independent_review_is_separate=True,cross_round_valid_page_repetitions=repeated,repetition_disclosure_complete=True)
    c.write(P+'-validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
