"""Offline research acceptance checks. No network and no production mutation."""
from pathlib import Path
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from collections import Counter
from urllib.parse import urlsplit
import csv, hashlib, importlib.util, json, subprocess, sys

DOCS=Path(__file__).resolve().parent;ROOT=DOCS.parents[1]
P='FUND-EID-NAV-VALIDATION-20261018';EVID=DOCS/'evidence'/P
BASE='50a77fb7d42ba7a32cf25a04785de28b6cdc26d8'
def readcsv(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def load(p):return json.loads(p.read_text('utf-8-sig'))
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()
def run():
    checks={}
    def check(name,condition):
        assert condition,name;checks[name]='PASS'
    inputs=readcsv(DOCS/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv')
    nxt=readcsv(DOCS/'FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv')
    codes={x['share_code'] for x in inputs}
    check('29_unique_final_eligible',len(inputs)==len(codes)==29 and all(x['eligibility']=='CURRENTLY_AVAILABLE' for x in inputs))
    check('next_input_exact_set',len(nxt)==29 and {x['share_code'] for x in nxt}==codes)
    for path in ('docs/work-units/FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv','docs/work-units/FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv','backend/pam/market/data/source01-v1.json'):
        check('unchanged_frozen_blob:'+path,git('hash-object','--path='+path,path)==git('rev-parse',BASE+':'+path))
    cov=readcsv(DOCS/(P+'-coverage.csv'));ids=readcsv(DOCS/(P+'-identity-map.csv'));nav=readcsv(DOCS/(P+'-nav-samples.csv'));cross=readcsv(DOCS/(P+'-source01-crosscheck.csv'))
    summary=load(DOCS/(P+'.json'));sem=load(DOCS/(P+'-source-semantics.json'));candidate=load(DOCS/'FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json')
    check('coverage_identity_conservation',len(cov)==len(ids)==29 and {r['share_code'] for r in cov}=={r['share_code'] for r in ids}==codes)
    validated={r['share_code'] for r in cov if r['EID_NAV_STATUS']=='VALIDATED_EXACT_SHARE_NAV'}
    check('coverage_summary_recomputes',summary['EID_NAV_COVERAGE']==f'{len(validated)}/29' and summary['EID_EXACT_SHARE_NAV_VALIDATED']==len(validated))
    check('ten_samples_each_validated',Counter(r['share_code'] for r in nav)==Counter({k:10 for k in validated}))
    check('no_duplicate_share_dates',len({(r['share_code'],r['nav_date']) for r in nav})==len(nav))
    expected={r['share_code']:r for r in inputs}
    for r in nav:
        local=datetime.fromisoformat(r['retrieved_at']).astimezone(timezone(timedelta(hours=8))).date()
        check('sample:'+r['share_code']+':'+r['nav_date'],r['raw_code']==r['share_code'] and r['currency']==expected[r['share_code']]['currency'] and Decimal(r['unit_nav']).is_finite() and Decimal(r['unit_nav'])>0 and date.fromisoformat(r['nav_date'])<=local and r['unit_nav_source_field']=='shareNetValue' and r['cumulative_nav_source_field']=='totalNetValue' and r['nav_date_source_field']=='valuationDate')
    for r in cov:
        if r['share_code'] in validated:
            latest=max((n for n in nav if n['share_code']==r['share_code']),key=lambda n:n['nav_date'])
            check('latest:'+r['share_code'],r['latest_nav_date']==latest['nav_date'] and r['latest_unit_nav']==latest['unit_nav'] and r['latest_cumulative_nav']==latest['cumulative_nav'])
    for r in sem['share_semantics']:
        if r['share_code'] in validated:check('detail_labels_values:'+r['share_code'],len(r['labeled_detail_comparisons'])==5 and all(x['match'] for x in r['labeled_detail_comparisons']) and all(x in r['detail_headers'] for x in ['估值日期','单位净值','累计净值']))
    gaps=readcsv(DOCS/'FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv')
    check('gap_only_next_input',{r['share_code'] for r in gaps}==codes-validated==set(summary['FALLBACK_REQUIRED_CODES']))
    for index,stats in summary['BY_INDEX'].items():
        part={r['share_code'] for r in inputs if r['target_index']==index}
        check('index:'+index,stats==dict(ELIGIBLE=len(part),EID_VALIDATED=len(part&validated),EID_GAPS=len(part-validated)))
    source=load(ROOT/'backend/pam/market/data/source01-v1.json')['funds']
    overlap=codes&{r['code'] for r in source}
    check('source01_exact_join',len(source)==6 and len(overlap)==summary['ELIGIBLE_SOURCE01_OVERLAP'] and sorted(overlap)==summary['SOURCE01_OVERLAP_CODES'])
    check('source01_five_dates_each',Counter(r['share_code'] for r in cross)==Counter({k:5 for k in overlap}))
    for r in cross:
        a,b=Decimal(r['eid_unit_nav']),Decimal(r['source01_unit_nav'])
        check('cross:'+r['share_code']+':'+r['nav_date'],r['eid_currency']==r['source01_currency'] and a==b and r['status']=='EXACT_MATCH' and Decimal(r['absolute_difference'])==abs(a-b) and Decimal(r['relative_difference'])==abs(a-b)/abs(b))
    check('cross_count_summary',summary['EXACT_MATCH_ROWS']==len(cross) and sum(summary[k] for k in ['MISMATCH_ROWS','ROUNDING_COMPATIBLE_ROWS','DATE_MISMATCH_ROWS','CURRENCY_MISMATCH_ROWS'])==0)
    # Meaningful negative controls: arbitrary tolerance must not hide different decimals.
    sp=importlib.util.spec_from_file_location('s01',DOCS/(P+'-source01.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
    check('no_float_precision_loss',m.compare('1.0000000000000000001','1.0000000000000000002','CNY','CNY')[0]=='MISMATCH')
    check('precision_difference_not_automatic_rounding',m.compare('1.234','1.23','CNY','CNY')[0]=='MISMATCH')
    check('rounding_only_with_explicit_proof',m.compare('1.234','1.23','CNY','CNY',True)[0]=='ROUNDING_COMPATIBLE')
    check('currency_mismatch_not_hidden_by_equal_value',m.compare('1.0000','1.0000','USD','CNY')[0]=='CURRENCY_MISMATCH')
    receipts=[json.loads(x) for x in (DOCS/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines() if x.strip()]
    net=[r for r in receipts if r['network_request']]
    check('eid_only_host',all(urlsplit(r['url']).hostname=='eid.csrc.gov.cn' for r in receipts))
    intervals=[(datetime.fromisoformat(b['started_at'])-datetime.fromisoformat(a['started_at'])).total_seconds() for a,b in zip(net,net[1:])]
    check('serial_start_interval',min(intervals)>=5.1 and all(datetime.fromisoformat(a['finished_at'])<=datetime.fromisoformat(b['started_at']) for a,b in zip(net,net[1:])))
    check('retry_redirect_limits',all(r['retry_count']<=1 and r['redirect_count']==0 for r in net))
    check('network_count_balance',summary['EID_REQUESTS']==len(net)==summary['EID_SUCCESS']+summary['EID_FAILURES'])
    fingerprints=[(r['method'],r['normalized_url'],json.dumps(r.get('form'),sort_keys=True),r['body_sha256']) for r in net]
    check('no_duplicate_logical_downloads',len(fingerprints)==len(set(fingerprints)) and summary['DUPLICATE_RAW_DOWNLOADS']==0)
    for r in receipts:
        if r['raw_path']:check('raw_hash:'+r['request_id'],sha((ROOT/r['raw_path']).read_bytes())==r['body_sha256'])
    for r in load(EVID/'source01-local-evidence.json')['raw_evidence']:
        check('source01_raw_hash:'+r['body_sha256'],sha((ROOT/r['raw_path']).read_bytes())==r['body_sha256'])
    blocked=[r for r in net if r['raw_path'] and b'<title>waf' in (ROOT/r['raw_path']).read_bytes().lower()]
    check('waf_stop_no_followup',len(blocked)==1 and blocked[0]==net[-1] and blocked[0]['url']=='http://eid.csrc.gov.cn/robots.txt')
    check('candidate_not_admitted',candidate['research_only'] is True and candidate['production_admitted'] is False and candidate['source02_status']=='NOT_PASS' and summary['SOURCE02_STATUS']=='NOT_PASS' and summary['PRODUCTION_ADMITTED']=='NO')
    check('no_freshness_fx_admission',candidate['admitted_nav_calendars']==[] and candidate['freshness_sla'] is None and summary['ADMITTED_NAV_CALENDARS']==[])
    check('no_manager_or_third_party_network',all(summary[k]==0 for k in ['SOURCE01_VALIDATION_REQUESTS','MANAGER_NEW_NETWORK_REQUESTS','MANAGER_NEW_NAV_DISCOVERY_REQUESTS','THIRD_PARTY_BUSINESS_SOURCES_USED']) and summary['FINANCIAL_LOGIN_USED']=='NO')
    if '--final' in sys.argv:
        review=load(DOCS/(P+'-accuracy-review.json'))
        check('fresh_review_pass',review['status']==summary['INDEPENDENT_ACCURACY_REVIEW']=='PASS')
        check('decision_gate',summary['EID_NAV_PRIMARY_SOURCE_CANDIDATE']=='YES_WITH_GAPS' if len(validated)<29 else summary['EID_NAV_PRIMARY_SOURCE_CANDIDATE']=='YES')
    changed=set(git('diff','--name-only',BASE).splitlines())|set(git('ls-files','--others','--exclude-standard').splitlines())
    check('research_only_git_scope',all(p.startswith('docs/work-units/'+P) or p.startswith('docs/work-units/evidence/'+P+'/') or p in ('docs/work-units/FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json','docs/work-units/FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv','docs/work-units/.gitattributes') for p in changed))
    attrs=(DOCS/'.gitattributes').read_bytes()
    oldattrs=subprocess.check_output(['git','show',BASE+':docs/work-units/.gitattributes'],cwd=ROOT)
    check('existing_hash_attributes_preserved',attrs.startswith(oldattrs))
    addition=attrs[len(oldattrs):].decode('utf-8')
    check('hash_attributes_scoped_only_to_this_package',all(not line.strip() or line.startswith('#') or line.startswith(('FUND-EID-NAV-VALIDATION-20261018','FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json','FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv')) for line in addition.splitlines()))
    result=dict(status='PASS',checks_passed=len(checks),mode='FINAL' if '--final' in sys.argv else 'PRE_REVIEW',checks=checks,network_requests_from_verifier=0)
    (EVID/'author-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:result[k] for k in ('status','checks_passed','mode','network_requests_from_verifier')}))

if __name__=='__main__':run()
