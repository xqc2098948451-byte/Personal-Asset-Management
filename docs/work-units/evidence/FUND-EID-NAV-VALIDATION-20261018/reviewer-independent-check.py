"""Fresh review: offline reconstruction, no author module imports and no network."""
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit
import csv, hashlib, json, re, subprocess, xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import xlrd

ROOT = Path(__file__).resolve().parents[4]
DOCS = ROOT / 'docs/work-units'
P = 'FUND-EID-NAV-VALIDATION-20261018'
E = DOCS / 'evidence' / P
BASE = '50a77fb7d42ba7a32cf25a04785de28b6cdc26d8'
MAIN = 'f8755c497314995171a86ea1c009ebcef819b83c'
results = []

def ck(label, condition, evidence=None):
    results.append({'assertion': label, 'pass': bool(condition), 'evidence': evidence})
    if not condition: print('FAIL', label, evidence)
def load(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def rows(name): return list(csv.DictReader((DOCS/name).open(encoding='utf-8-sig', newline='')))
def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(url):
    p = urlsplit(url)
    return urlunsplit((p.scheme,p.netloc.lower(),p.path,urlencode(sorted(parse_qsl(p.query,keep_blank_values=True))),''))
def txt(node): return node.get_text(' ',strip=True)
def canon_name(s): return re.sub(r'\s+','',s).translate(str.maketrans({'（':'(', '）':')'}))

inp = rows('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv')
nxt = rows('FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv')
coverage = rows(P+'-coverage.csv'); identities=rows(P+'-identity-map.csv')
samples=rows(P+'-nav-samples.csv'); cross=rows(P+'-source01-crosscheck.csv')
summary=load(DOCS/(P+'.json')); semantics=load(DOCS/(P+'-source-semantics.json'))
contract=load(DOCS/'FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json')
manifest=[json.loads(s) for s in (DOCS/(P+'-request-manifest.jsonl')).read_text(encoding='utf-8').splitlines()]
byrid={x['request_id']:x for x in manifest}
original={x['share_code']:x for x in inp}
cov={x['share_code']:x for x in coverage}; ident={x['share_code']:x for x in identities}
ck('lineage_head',git('rev-parse','HEAD')==BASE)
ck('lineage_main',git('rev-parse','origin/main')==MAIN)
ck('branch',git('branch','--show-current')=='fund-eid-nav-source-validation-20261018')
ck('freeze_object',git('cat-file','-t',BASE)=='commit')
ck('eligible_exact29',len(inp)==len(original)==29)
ck('all_currently_available',all(x['eligibility']=='CURRENTLY_AVAILABLE' for x in inp))
ck('input_required_fields',all(all(x.get(k) for k in ['parent_code','share_code','official_share_name','share_class','currency','target_index','manager_name','eligibility','purchase_status']) for x in inp))
for n in ['FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv','FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv']:
    path='docs/work-units/'+n
    ck('frozen_input_blob:'+n,git('hash-object','--path='+path,path)==git('rev-parse',BASE+':'+path))
for label,rs in [('next_input',nxt),('coverage',coverage),('identity',identities)]:
    ck('code_conservation:'+label,len(rs)==29 and {x['share_code'] for x in rs}==set(original))

rawbytes={}
for r in manifest:
    b=(ROOT/r['raw_path']).read_bytes(); rawbytes[r['request_id']]=b
    ck('raw_sha:'+r['request_id'],hashlib.sha256(b).hexdigest()==r['body_sha256'])
    ck('same_host:'+r['request_id'],urlsplit(r['url']).hostname=='eid.csrc.gov.cn')
    ck('normalization:'+r['request_id'],norm(r['url'])==r['normalized_url'])
    ck('receipt_fields:'+r['request_id'],all(k in r for k in ['started_at','finished_at','method','http_status','redirect_count','retry_count','content_type','purpose']))
    if not r['network_request']:
        receipt=Path(r['inherited_receipt_file'])
        ck('reuse_receipt_sha:'+r['request_id'],digest(receipt)==r['inherited_receipt_file_sha256'])
        old=r['inherited_receipt']
        ck('reuse_body_sha:'+r['request_id'],old.get('sha256',old.get('body_sha256'))==r['body_sha256'])
        oldpath=old.get('path',old.get('raw_path',old.get('body_path')))
        if oldpath: ck('reuse_original_bytes:'+r['request_id'],Path(oldpath).read_bytes()==b)

new=[x for x in manifest if x['network_request']]
intervals=[(datetime.fromisoformat(b['started_at'])-datetime.fromisoformat(a['started_at'])).total_seconds() for a,b in zip(new,new[1:])]
ck('request_start_interval',min(intervals)>=5.1,min(intervals))
ck('serial_requests',all(datetime.fromisoformat(b['started_at'])>=datetime.fromisoformat(a['finished_at']) for a,b in zip(new,new[1:])))
ck('network_counts',len(new)==44 and len(manifest)-len(new)==4)
ck('no_retry_or_redirect',all(x['retry_count']==0 and x['redirect_count']==0 for x in manifest))
waf=[r for r in new if '<title>WAF' in rawbytes[r['request_id']].decode('utf-8',errors='replace')]
ck('waf_last_no_followup',len(waf)==1 and waf[0]['request_id']==new[-1]['request_id']=='N0044')
ck('http200_vs_semantic_success',all(r['http_status']==200 for r in new) and summary['EID_HTTP_2XX']==44 and summary['EID_SUCCESS']==43 and summary['EID_FAILURES']==1)
logical=[(r['method'],norm(r['url']),json.dumps(r['form'],sort_keys=True),r['body_sha256']) for r in new]
ck('duplicate_logical_request_body_zero',len(logical)==len(set(logical)))
neg=[byrid['N0042'],byrid['N0043']]
ck('distinct_negative_post_forms',neg[0]['form']=={'cFundCode':'017642'} and neg[1]['form']=={'cFundCode':'017643'} and neg[0]['body_sha256']==neg[1]['body_sha256'] and json.loads(rawbytes['N0042'])=={'isSuccess':False})

nav=defaultdict(list); queries=defaultdict(list)
for r in manifest:
    if urlsplit(r['url']).path.endswith('/getPublicFundJZInfoMore.do'):
        ps=dict(parse_qsl(urlsplit(r['url']).query)); ao={x['name']:x['value'] for x in json.loads(ps['aoData'])}
        code=ao['fundCode']; data=json.loads(rawbytes[r['request_id']]); queries[code].append((r,ao,data))
        ck('exact_frozen_query:'+r['request_id'],code in original and ao['startDate']=='2026-09-18' and ao['endDate']=='2026-10-18')
        for i,x in enumerate(data['aaData']):
            if x.get('shareNetValue') not in (None,''):
                ck('raw_row_exact_code:'+r['request_id']+':'+str(i),x['code']==code)
                nav[code].append((r,i,x))
ck('all29_nav_queries',set(queries)==set(original))
ck('validated27_gaps2',len(nav)==27 and set(original)-set(nav)=={'017642','017643'})

detail={}
for r in new:
    if urlsplit(r['url']).path.endswith('/fund_detail.do'):
        fundid=dict(parse_qsl(urlsplit(r['url']).query))['fundId']
        soup=BeautifulSoup(rawbytes[r['request_id']].decode('utf-8'),'html.parser')
        sections={}
        for s in soup.find_all('div',id=re.compile(r'^isShowClassification\d+$')):
            title=s.find('td',style=lambda v:bool(v and 'padding-left:15px' in v))
            if title is None: continue
            title=txt(title); m=re.search(r'\((\d{6})\)',title)
            if not m: continue
            table=s.find('table',class_='m-table3')
            vals=[[txt(c) for c in tr.find_all('td',recursive=False)] for tr in table.find_all('tr')]
            sections[m[1]]={'title':title,'id':s['id'],'link':s.find('a',href=re.compile('list_net_classification'))['href'],'headers':vals[0],'values':vals[1:]}
        detail[fundid]={'request_id':r['request_id'],'sections':sections}

per_share=[]; labelled_count=0; structural_rows=0
for code in sorted(original):
    c=cov[code]; im=ident[code]; o=original[code]
    ck('frozen_attributes:'+code,all(c[k]==o[k] for k in ['parent_code','official_share_name','share_class','currency','target_index','eligibility','purchase_status']) and c['manager']==o['manager_name'])
    if code not in nav:
        ck('bounded_gap_query_empty:'+code,all(not q[2]['aaData'] and q[2]['iTotalRecords']==0 for q in queries[code]))
        ck('gap_classification:'+code,c['EID_NAV_STATUS']=='EID_EXACT_SHARE_NOT_FOUND' and im['mapping_status']=='PARENT_LEVEL_ONLY' and not c['latest_unit_nav'])
        continue
    vals=nav[code]; actual_bydate={}
    for r,i,x in vals:
        d=x['valuationDate']; un=Decimal(x['shareNetValue']); cn=Decimal(x['totalNetValue'])
        ck('date_type_positive:'+code+':'+d,date.fromisoformat(d)<=datetime.fromisoformat(r['finished_at']).astimezone(timezone(timedelta(hours=8))).date() and un.is_finite() and un>0 and cn.is_finite())
        tup=(x['shareNetValue'],x['totalNetValue'],str(x['fund']['idStr']),x['classification']['code'])
        ck('no_conflicting_date:'+code+':'+d,d not in actual_bydate or actual_bydate[d]==tup)
        actual_bydate[d]=tup; structural_rows+=1
    dates=sorted(actual_bydate,reverse=True); fundids={str(x['fund']['idStr']) for _,_,x in vals}; classes={x['classification']['code'] for _,_,x in vals}
    ck('one_scoped_identity:'+code,len(fundids)==len(classes)==1 and c['eid_fund_id']==im['eid_fund_id']==next(iter(fundids)))
    fid=next(iter(fundids)); sec=detail[fid]['sections'].get(code)
    ck('exact_labelled_detail:'+code,sec is not None and '('+code+')' in sec['title'] and sec['id']==im['eid_section_locator'].lstrip('#'))
    ck('name_class_binding:'+code,all(canon_name(x['shortName'])==canon_name(sec['title'].replace('净值日报','').replace('('+code+')','')) for _,_,x in vals))
    params=dict(parse_qsl(urlsplit(sec['link']).query))
    ck('scoped_history_link:'+code,params['fundCode']==o['parent_code'] and params['classification']==next(iter(classes)) and im['eid_classification']==next(iter(classes)))
    ck('detail_field_labels:'+code,sec['headers'][:3]==['估值日期','单位净值','累计净值'])
    for vr in sec['values']:
        ck('detail_vs_raw_values:'+code+':'+vr[0],actual_bydate.get(vr[0],())[:2]==tuple(vr[1:3])); labelled_count+=1
    ss=[s for s in samples if s['share_code']==code]
    ck('recent10_samples:'+code,len(ss)==10 and [s['nav_date'] for s in ss]==dates[:10])
    for s in ss:
        r=byrid[s['request_id']]; raw=json.loads(rawbytes[s['request_id']])['aaData'][int(s['row_ordinal_0'])]
        ck('sample_exact_raw:'+code+':'+s['nav_date'],all([s['raw_code']==raw['code']==code,s['nav_date']==raw['valuationDate'],s['unit_nav']==raw['shareNetValue'],s['cumulative_nav']==raw['totalNetValue'],s['body_sha256']==r['body_sha256'],s['retrieved_at']==r['finished_at'],s['source_url']==r['url'],s['currency']==o['currency']]))
        ck('separate_semantics:'+code+':'+s['nav_date'],s['unit_nav_source_field']=='shareNetValue' and s['cumulative_nav_source_field']=='totalNetValue' and s['nav_date_source_field']=='valuationDate' and not s['disclosure_date'] and not raw['reportSendDate'])
    explicit='USD' if '美元' in vals[0][2]['shortName'] else 'CNY' if '人民币' in vals[0][2]['shortName'] else None
    sem=next(x for x in semantics['share_semantics'] if x['share_code']==code)
    if explicit:
        ck('explicit_currency:'+code,explicit==o['currency'] and c['currency_binding']=='EXPLICIT_EID_SHARE_NAME')
    else:
        ck('frozen_exact_currency_inheritance:'+code,c['currency_binding']=='FROZEN_EXACT_CODE_OFFICIAL_IDENTITY_INHERITANCE' and sem['currency_expected']==o['currency'] and sem['frozen_identity_locator'].endswith('share_code='+code) and sem['frozen_currency_evidence_refs']['identity_evidence_ref']==o['identity_evidence_ref'] and bool(o['evidence_refs']))
    lag=(datetime.fromisoformat(c['retrieved_at']).astimezone(timezone(timedelta(hours=8))).date()-date.fromisoformat(dates[0])).days
    ck('coverage_recomputed:'+code,c['latest_nav_date']==dates[0] and c['latest_unit_nav']==actual_bydate[dates[0]][0] and c['latest_cumulative_nav']==actual_bydate[dates[0]][1] and int(c['observed_lag_days'])==int(c['days_between_nav_and_retrieval'])==lag and c['earliest_nav_date_observed']==min(dates) and c['latest_nav_date_observed']==max(dates) and int(c['records_returned'])==sum(len(q[2]['aaData']) for q in queries[code]) and int(c['records_available_in_query'])==max(q[2]['iTotalRecords'] for q in queries[code]) and int(c['usable_records_observed'])==len(vals) and c['freshness_status']=='NOT_ASSESSED_NO_ADMITTED_NAV_CALENDAR')
    ck('validated_status:'+code,c['EID_NAV_STATUS']=='VALIDATED_EXACT_SHARE_NAV' and im['mapping_status']=='EXACT_SHARE_MATCH')
    per_share.append({'share_code':code,'currency':o['currency'],'class':o['share_class'],'fund_id':fid,'classification':next(iter(classes)),'detail_request_id':detail[fid]['request_id'],'labelled_values_checked':len(sec['values']),'valid_raw_rows':len(vals),'sample_rows':len(ss),'latest_nav_date':dates[0]})

parent=detail[cov['017641']['eid_fund_id']]['sections']
ck('gap_parent_has_cny_only',set(parent)=={'017641','019305'} and all('人民币' in x['title'] for x in parent.values()))
ck('no_gap_substitution',not ({x['share_code'] for x in samples}&{'017642','017643'}))
js=rawbytes['R0004'].decode('utf-8')
ck('official_js_semantics',all(s in js for s in ['当日净值','累计净值','估值日期','return row.shareNetValue','row.totalNetValue','"mData": "valuationDate"','/fund/disclose/getPublicFundJZInfoMore.do','fund_detail.do?fundId=']))

sourcepath='backend/pam/market/data/source01-v1.json'
source=load(ROOT/sourcepath)['funds']; source_bycode={x['code']:x for x in source}
overlap=sorted(set(original)&set(source_bycode))
ck('source01_count_and_join',len(source)==6 and overlap==['016452','017641','019172'])
se=load(E/'source01-local-evidence.json'); manager=defaultdict(dict)
for r in se['raw_evidence']:
    p=ROOT/r['raw_path']; b=p.read_bytes()
    ck('manager_original_and_copy_sha:'+r['body_sha256'],digest(p)==r['body_sha256'] and (ROOT/r['original_raw_path']).read_bytes()==b)
    ck('manager_literal_approved_url:'+r['body_sha256'],r['source_url'] in {source_bycode[c]['source_url'] for c in overlap})
    if b.startswith(b'\xd0\xcf\x11\xe0'):
        sheet=xlrd.open_workbook(file_contents=b).sheet_by_index(0)
        ck('xls_headers',sheet.row_values(0)[:3]==['截止时间','份额净值(元)','份额累计净值(元)'])
        for i in range(1,sheet.nrows):
            d,u,cu=sheet.row_values(i)[:3]; dt=datetime.strptime(str(d),'%Y%m%d').date().isoformat()
            ck('xls_decimal_source_string:'+str(i),isinstance(u,str) and isinstance(cu,str))
            manager['016452'][dt]=(u,cu,'CNY',r['body_sha256'])
    else:
        for f in ET.fromstring(b).iter('Fund'):
            c=f.get('FundCode')
            if c in overlap: manager[c][f.get('FundDate')]=(f.get('NetValue'),f.get('TotalNetValue'),source_bycode[c]['currency'],r['body_sha256'])
recompared=[]
for c in overlap:
    ed={x['valuationDate']:x for _,_,x in nav[c]}
    common=sorted(set(ed)&set(manager[c]),reverse=True)[:5]
    ck('latest5_common_dates:'+c,len(common)==5)
    for d in common:
        eu=ed[d]['shareNetValue']; mu,mc,cc,msha=manager[c][d]
        absolute=abs(Decimal(eu)-Decimal(mu)); relative=absolute/abs(Decimal(mu))
        status='CURRENCY_MISMATCH' if original[c]['currency']!=cc else 'EXACT_MATCH' if absolute==0 else 'MISMATCH'
        row=next((r for r in cross if r['share_code']==c and r['nav_date']==d),None)
        ck('independent_source01_pair:'+c+':'+d,row is not None and row['eid_unit_nav']==eu and row['source01_unit_nav']==mu and Decimal(row['absolute_difference'])==absolute and Decimal(row['relative_difference'])==relative and row['status']==status and row['source01_body_sha256']==msha and row['eid_currency']==original[c]['currency']==row['source01_currency']==cc and row['rounding_precision_proof'].startswith('NOT_USED'))
        recompared.append({'share_code':c,'nav_date':d,'eid_unit_nav':eu,'source01_unit_nav':mu,'absolute_difference':str(absolute),'relative_difference':str(relative),'status':status})
ck('crosscheck_complete_no_hidden_mismatch',len(cross)==len(recompared)==15 and all(x['status']=='EXACT_MATCH' for x in recompared) and summary['MISMATCH_DETAILS']==[] and all(summary[k]==0 for k in ['ROUNDING_COMPATIBLE_ROWS','MISMATCH_ROWS','DATE_MISMATCH_ROWS','CURRENCY_MISMATCH_ROWS']))
ck('source01_unchanged',git('hash-object','--path='+sourcepath,sourcepath)==git('rev-parse',BASE+':'+sourcepath))
changed_tracked=git('diff','--name-only',BASE).splitlines()
ck('tracked_production_unchanged',all(x=='docs/work-units/.gitattributes' for x in changed_tracked),changed_tracked)
attr_path='docs/work-units/.gitattributes'
frozen_attr=subprocess.check_output(['git','show',BASE+':'+attr_path],cwd=ROOT).decode('utf-8').replace('\r\n','\n')
current_attr=(ROOT/attr_path).read_text(encoding='utf-8').replace('\r\n','\n')
ck('attributes_preserve_freeze',current_attr.startswith(frozen_attr) and all((not line.strip() or line.startswith('#') or line.startswith('FUND-EID-NAV-VALIDATION-20261018') or line.startswith('FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018') or line.startswith('FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018')) for line in current_attr[len(frozen_attr):].splitlines()))
tracked_scope=subprocess.check_output(['git','status','--short','--untracked-files=all'],cwd=ROOT).decode('utf-8').splitlines()
ck('only_research_paths',all(line[3:]=='docs/work-units/.gitattributes' or line[3:].startswith('docs/work-units/FUND-EID-NAV-') or line[3:].startswith('docs/work-units/evidence/'+P+'/') for line in tracked_scope),tracked_scope)
byindex={k:{'ELIGIBLE':sum(x['target_index']==k for x in inp),'EID_VALIDATED':sum(original[c]['target_index']==k for c in nav),'EID_GAPS':sum(original[c]['target_index']==k for c in set(original)-set(nav))} for k in {x['target_index'] for x in inp}}
ck('index_totals',byindex==summary['BY_INDEX'],byindex)
ck('report_coverage',summary['EID_NAV_COVERAGE']=='27/29' and summary['EID_EXACT_IDENTITY_FOUND']==summary['EID_EXACT_SHARE_NAV_VALIDATED']==27 and summary['EID_IDENTITY_NOT_FOUND']==2)
ck('research_only_contract',contract['research_only'] is True and contract['production_admitted'] is False and summary['PRODUCTION_ADMITTED']=='NO' and contract['source02_status']==summary['SOURCE02_STATUS']=='NOT_PASS')
ck('no_calendar_sla',contract['admitted_nav_calendars']==summary['ADMITTED_NAV_CALENDARS']==[] and contract['freshness_sla'] is None)
ck('terms_remain_unresolved',contract['source_use_terms_status']==summary['SOURCE_USE_TERMS_STATUS']==semantics['terms']['status']=='UNRESOLVED')
ck('recommended_crosscheck_role',contract['recommended_source_role']==summary['RECOMMENDED_SOURCE_ROLE']=='EID_AND_MANAGER_CROSS_CHECK_REQUIRED')
ck('no_manager_new_network',summary['SOURCE01_VALIDATION_REQUESTS']==summary['MANAGER_NEW_NETWORK_REQUESTS']==summary['MANAGER_NEW_NAV_DISCOVERY_REQUESTS']==0)
ck('no_login_or_cookie',all(not x.get('financial_login_used',False) and not x.get('cookie_used',False) for x in new))
ck('raw_storage_has_no_unmanifested_bodies',{p.stem for p in (E/'raw').glob('*.body')}=={x['body_sha256'] for x in manifest}|{x['body_sha256'] for x in se['raw_evidence']})

result={'reviewer':'/root/fresh_eid_accuracy_review','scope':'Local independent review; no network; no author build/verify imports or execution','assertions':len(results),'failed_assertions':sum(not x['pass'] for x in results),'results':results,'recomputed':{'eligible_rows':len(inp),'validated_codes':sorted(nav),'gap_codes':sorted(set(original)-set(nav)),'sample_rows':len(samples),'detail_labelled_comparisons':labelled_count,'structural_raw_rows':structural_rows,'by_index':byindex,'source01_overlap':overlap,'source01_pairs':recompared,'new_eid_requests':len(new),'reused_eid_responses':len(manifest)-len(new),'minimum_request_interval_seconds':min(intervals),'logical_duplicate_raw_downloads':len(logical)-len(set(logical)),'identical_body_distinct_query_groups':[{'body_sha256':h,'request_ids':[r['request_id'] for r in new if r['body_sha256']==h]} for h,c in Counter(r['body_sha256'] for r in new).items() if c>1],'per_share':per_share}}
(E/'reviewer-independent-check-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'assertions':len(results),'failed':result['failed_assertions'],'recomputed':{k:v for k,v in result['recomputed'].items() if k not in ['per_share','source01_pairs','validated_codes']}},ensure_ascii=False))
raise SystemExit(1 if result['failed_assertions'] else 0)
