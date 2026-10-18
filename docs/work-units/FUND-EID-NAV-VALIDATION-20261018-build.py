"""Deterministic offline EID research adjudication. Sends no network requests."""
from pathlib import Path
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from urllib.parse import urlsplit, parse_qs, urljoin
from collections import Counter, defaultdict
import csv, hashlib, importlib.util, io, json, re, subprocess
from bs4 import BeautifulSoup

DOCS=Path(__file__).resolve().parent
ROOT=DOCS.parents[1]
P='FUND-EID-NAV-VALIDATION-20261018'
EVID=DOCS/'evidence'/P
FREEZE='50a77fb7d42ba7a32cf25a04785de28b6cdc26d8'
EXPECTED_MAIN='f8755c497314995171a86ea1c009ebcef819b83c'
INPUT=DOCS/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv'
NEXT=DOCS/'FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv'
FINAL_SENTENCE='本Work Unit仅验证CSRC EID是否能够作为29条当前可购精确份额的统一官方NAV来源。即使29/29覆盖和语义验证通过，也只将EID提升为生产来源候选，不直接修改SOURCE01或实现生产adapter。UNIT_NAV、CUMULATIVE_NAV、NAV_DATE和currency始终分别建模；QDII披露日期不使用统一T+n假设。'

def sha(b):return hashlib.sha256(b).hexdigest()
def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')
def load(p):return json.loads(p.read_text('utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n','utf-8')
def table(name,rows,fields=None):
    fields=fields or list(rows[0])
    with (DOCS/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields,extrasaction='raise');w.writeheader();w.writerows(rows)
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()
def readraw(r):
    b=(ROOT/r['raw_path']).read_bytes();assert sha(b)==r['body_sha256'];return b
def normname(s):return re.sub(r'\s+','',s).replace('（','(').replace('）',')')
def localday(ts):return datetime.fromisoformat(ts).astimezone(timezone(timedelta(hours=8))).date()

def build():
    rows=list(csv.DictReader(INPUT.open(encoding='utf-8-sig')))
    nxt=list(csv.DictReader(NEXT.open(encoding='utf-8-sig')))
    assert len(rows)==len({r['share_code'] for r in rows})==29
    assert all(r['eligibility']=='CURRENTLY_AVAILABLE' for r in rows)
    assert len(nxt)==29 and {r['share_code'] for r in nxt}=={r['share_code'] for r in rows}
    for path in (INPUT,NEXT,ROOT/'backend/pam/market/data/source01-v1.json'):
        # Git's configured EOL filters materialize SOURCE01 as CRLF on Windows.
        # Compare filtered blobs, retaining the actual on-disk SHA256 separately.
        assert git('hash-object','--path='+rel(path),rel(path))==git('rev-parse',FREEZE+':'+rel(path))
    main=git('rev-parse','origin/main')
    drift=git('diff','--name-only',EXPECTED_MAIN,'origin/main').splitlines()
    assert not any(x.startswith(('docs/work-units/FUND-','backend/pam/market/')) or any(t in x.lower() for t in ('source01','market-data','fund-source')) for x in drift)
    lineage=dict(source_business_freeze_sha=FREEZE,expected_main_sha=EXPECTED_MAIN,current_main_sha=main,
        main_drift='NONE' if main==EXPECTED_MAIN else 'NON_INTERFERING_MAIN_DRIFT',main_drift_paths=drift,
        business_freeze_object_type=git('cat-file','-t',FREEZE),business_freeze_commit=git('show','--no-patch','--format=fuller',FREEZE),
        branch=git('branch','--show-current'),base=FREEZE,app_native_worktree_result='Not a git repository; project is container; git worktree fallback',
        input_hashes=[dict(path=rel(p),sha256=sha(p.read_bytes())) for p in (INPUT,NEXT,ROOT/'backend/pam/market/data/source01-v1.json')])
    save(EVID/'lineage.json',lineage)
    requests=[json.loads(s) for s in (DOCS/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines() if s.strip()]
    nav=defaultdict(list);queries=defaultdict(list);details={};lookups={}
    for r in requests:
        if not r['raw_path']:continue
        b=readraw(r);path=urlsplit(r['url']).path
        if r['http_status']!=200:continue
        if path.endswith('getPublicFundJZInfoMore.do'):
            params={p['name']:p['value'] for p in json.loads(parse_qs(urlsplit(r['url']).query)['aoData'][0])}
            code=params['fundCode'];data=json.loads(b.decode('utf-8'))
            assert isinstance(data['aaData'],list)
            queries[code].append(dict(receipt=r,params=params,total=data['iTotalRecords'],returned=len(data['aaData'])))
            for ordinal,x in enumerate(data['aaData']):nav[code].append((x,r,ordinal))
        elif path.endswith('fund_detail.do'):
            soup=BeautifulSoup(b,'html.parser');fundid=parse_qs(urlsplit(r['url']).query)['fundId'][0]
            parent=soup.select_one('#sp_fundCode').get_text(strip=True)
            sections={}
            for div in soup.select('div[id^="isShowClassification"]'):
                links=div.select('a[href*="list_net_classification.do"]')
                if not links:continue
                title=links[0].parent.parent.get_text(' ',strip=True)
                match=re.search(r'\((\d{6})\)',title)
                if not match:continue
                code=match.group(1);headers=None;values=[]
                for tr in div.find_all('tr'):
                    cells=[c.get_text(' ',strip=True) for c in tr.find_all(['td','th'],recursive=False)]
                    if cells and cells[0]=='估值日期':headers=cells
                    elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}',cells[0]):values.append(cells)
                assert headers is not None and all(h in headers for h in ('估值日期','单位净值','累计净值'))
                sections[code]=dict(title=title,section_id=div['id'],nav_history_url=urljoin(r['url'],links[0]['href']),headers=headers,values=values)
            details[fundid]=dict(parent_code=parent,sections=sections,receipt=r)
        elif path.endswith('validate_fund.do'):
            lookups[r['form']['cFundCode']]=dict(result=json.loads(b.decode('utf-8')),receipt=r)

    source01=load(EVID/'source01-local-evidence.json')
    spec=importlib.util.spec_from_file_location('s01',DOCS/(P+'-source01.py'))
    s01=importlib.util.module_from_spec(spec);spec.loader.exec_module(s01)
    coverage=[];identities=[];samples=[];semantics=[];gaps=[];excluded=[];structural=[]
    for row in rows:
        code=row['share_code'];items=nav[code]
        valid=[];seen={};problems=[]
        for x,r,ordinal in items:
            if x.get('code')!=code:
                excluded.append(dict(share_code=code,request_id=r['request_id'],row_ordinal_0=ordinal,reason='NON_EXACT_CODE',row_code=x.get('code')));continue
            if x.get('shareNetValue') in ('',None):
                excluded.append(dict(share_code=code,request_id=r['request_id'],row_ordinal_0=ordinal,reason='EMPTY_UNIT_NAV_PARENT_OR_OTHER_ROW',row_code=x.get('code')));continue
            assert isinstance(x['shareNetValue'],str) and isinstance(x['totalNetValue'],str)
            value=Decimal(x['shareNetValue']);cum=Decimal(x['totalNetValue']) if x['totalNetValue'] else None
            nd=date.fromisoformat(x['valuationDate']);fid=str(x['fund']['idStr'])
            if not value.is_finite() or value<=0:problems.append('NON_POSITIVE_OR_NONFINITE_UNIT_NAV')
            if nd>localday(r['finished_at']):problems.append('FUTURE_NAV_DATE')
            if not ('2026-09-18'<=x['valuationDate']<='2026-10-18'):problems.append('DATE_OUTSIDE_REQUEST')
            name=x['shortName'];classification=x['classification']['code']
            # Currency is explicit in names, or inherited from frozen exact-code official identity.
            tokens='USD' if ('美元' in name or '美钞' in name or '美汇' in name) else ('CNY' if ('人民币' in name or 'RMB' in name) else None)
            currency=tokens or row['currency']
            if currency!=row['currency']:problems.append('CURRENCY_MISMATCH')
            if row['share_class'] in ('A','C','D','I') and not re.search(r'(?<![A-Za-z])'+row['share_class']+r'(?![A-Za-z])',name):problems.append('CLASS_LABEL_UNRESOLVED')
            payload=(value,cum,fid,classification,currency,name)
            if x['valuationDate'] in seen:
                if seen[x['valuationDate']]!=payload:problems.append('DUPLICATE_DATE_CONFLICT')
                continue
            seen[x['valuationDate']]=payload
            valid.append(dict(share_code=code,nav_date=x['valuationDate'],unit_nav=x['shareNetValue'],cumulative_nav=x['totalNetValue'],currency=currency,
                eid_fund_id=fid,source_url=r['url'],retrieved_at=r['finished_at'],disclosure_date=x.get('reportSendDate') or '',
                disclosure_date_status='NOT_PUBLISHED_IN_QUERY' if not x.get('reportSendDate') else 'OFFICIAL_REPORT_SEND_DATE',
                raw_code=x['code'],raw_short_name=name,raw_classification=classification,
                unit_nav_source_field='shareNetValue',cumulative_nav_source_field='totalNetValue',nav_date_source_field='valuationDate',
                currency_source_field='shortName' if tokens else '',currency_binding='EXPLICIT_EID_SHARE_NAME' if tokens else 'FROZEN_EXACT_CODE_OFFICIAL_IDENTITY_INHERITANCE',
                body_sha256=r['body_sha256'],request_id=r['request_id'],row_ordinal_0=ordinal))
        valid.sort(key=lambda x:x['nav_date'],reverse=True)
        fundids={x['eid_fund_id'] for x in valid};fid=next(iter(fundids)) if len(fundids)==1 else None
        detail=details.get(fid);section=detail['sections'].get(code) if detail else None
        detail_matches=[]
        if valid:
            if len(fundids)!=1 or not section:problems.append('DETAIL_EXACT_SHARE_BINDING_UNRESOLVED')
            elif detail['parent_code']!=row['parent_code']:problems.append('PARENT_IDENTITY_CONFLICT')
            else:
                fields=section['headers'];bydate={v['nav_date']:v for v in valid}
                for cells in section['values']:
                    d=cells[fields.index('估值日期')]
                    if d not in bydate or not cells[fields.index('单位净值')]:continue
                    u=Decimal(cells[fields.index('单位净值')]);c=Decimal(cells[fields.index('累计净值')]);v=bydate[d]
                    match=u==Decimal(v['unit_nav']) and c==Decimal(v['cumulative_nav'])
                    if not match:problems.append('DETAIL_NAV_FIELD_CONFLICT')
                    detail_matches.append(dict(nav_date=d,detail_unit_nav=str(u),detail_cumulative_nav=str(c),json_unit_nav=v['unit_nav'],json_cumulative_nav=v['cumulative_nav'],match=match))
                if not detail_matches:problems.append('NO_LABELED_DETAIL_VALUE_CORROBORATION')
        technical=not queries[code] or any(q['receipt']['http_status']!=200 for q in queries[code])
        if valid and not problems:status='VALIDATED_EXACT_SHARE_NAV';mapping='EXACT_SHARE_MATCH'
        elif problems:status='IDENTITY_FOUND_NAV_SEMANTICS_UNRESOLVED';mapping='AMBIGUOUS'
        elif technical:status='TECHNICAL_ACCESS_FAILURE';mapping='NOT_FOUND'
        else:
            # Only a bounded public-interface negative; never a global EID absence claim.
            lookup=lookups.get(code)
            assert lookup is not None and lookup['result'].get('isSuccess') is False
            assert all(q['total']==0 for q in queries[code])
            status='EID_EXACT_SHARE_NOT_FOUND';mapping='PARENT_LEVEL_ONLY'
            parent_details=[d for d in details.values() if d['parent_code']==row['parent_code']]
            assert parent_details and all(code not in d['sections'] for d in parent_details)
        latest=valid[0] if valid else None
        nav_url=queries[code][0]['receipt']['url'] if queries[code] else ''
        ids=dict(parent_code=row['parent_code'],share_code=code,official_share_name=row['official_share_name'],share_class=row['share_class'],currency=row['currency'],
            eid_fund_id=fid or '',eid_identity_url=nav_url if valid else (lookups[code]['receipt']['url'] if code in lookups else ''),
            eid_detail_url=detail['receipt']['url'] if detail else next((d['receipt']['url'] for d in details.values() if d['parent_code']==row['parent_code']),''),
            nav_endpoint='http://eid.csrc.gov.cn/fund/disclose/getPublicFundJZInfoMore.do',nav_request_method='GET',nav_request_form='aoData: fundCode='+code+'; dates=2026-09-18..2026-10-18; pagination recorded in request manifest',
            nav_history_url=section['nav_history_url'] if section else '',eid_section_locator='#'+section['section_id'] if section else '',
            eid_exact_title=section['title'] if section else '',eid_raw_share_name=latest['raw_short_name'] if latest else '',eid_classification=latest['raw_classification'] if latest else '',
            mapping_status=mapping,mapping_evidence_request_ids=';'.join([q['receipt']['request_id'] for q in queries[code]]+([detail['receipt']['request_id']] if detail else [])+([lookups[code]['receipt']['request_id']] if code in lookups else [])),
            mapping_limit='' if valid else 'Exact-code NAV query empty; anonymous identity lookup false; parent NAV page has only CNY A/C. Not a claim of absence from all EID legal documents.')
        identities.append(ids)
        structural.append(dict(share_code=code,status='PASS' if valid and not problems else 'NOT_APPLICABLE_NO_EXACT_NAV' if not valid else 'FAIL',
            observed_valid_records=len(valid),unique_dates=len(seen),future_date_count=sum(date.fromisoformat(x['nav_date'])>localday(x['retrieved_at']) for x in valid),
            duplicate_date_conflicts=problems.count('DUPLICATE_DATE_CONFLICT'),problems=sorted(set(problems)),manager_crosscheck=code in source01['eligible_overlap']))
        sem=dict(share_code=code,unit_nav_source_field='shareNetValue',unit_nav_semantics_status='VALIDATED_LABELED_DETAIL_AND_PUBLIC_JS' if valid and not problems else 'NOT_VALIDATED_NO_EXACT_NAV',
            cumulative_nav_source_field='totalNetValue',cumulative_nav_semantics_status='SEPARATE_CUMULATIVE_NAV',
            observed_equality='CUMULATIVE_NAV_EQUAL_TO_UNIT_NAV' if valid and all(Decimal(x['unit_nav'])==Decimal(x['cumulative_nav']) for x in valid) else 'NOT_ALL_EQUAL_OR_NO_SAMPLE',
            nav_date_source_field='valuationDate',nav_date_semantics='NAV_DATE_FROM_ESTIMATION_DATE_LABEL; not disclosure/retrieval date',
            disclosure_date='NOT_PUBLISHED_IN_QUERY',currency_source_field='shortName or frozen exact-code identity',currency_expected=row['currency'],
            currency_binding=latest['currency_binding'] if latest else 'NOT_VALIDATED_NO_EXACT_NAV',
            frozen_identity_locator=rel(INPUT)+'#share_code='+code,frozen_currency_evidence_refs={k:row[k] for k in ('identity_evidence_ref','evidence_refs','source_refs','final_evidence_refs','final3_evidence_refs') if row.get(k)},
            detail_request_id=detail['receipt']['request_id'] if detail else None,detail_body_sha256=detail['receipt']['body_sha256'] if detail else None,
            detail_locator='#'+section['section_id'] if section else None,detail_headers=section['headers'] if section else None,labeled_detail_comparisons=detail_matches,
            classification_rule='classification.code is scoped to the parent and exact code; it is not a global A/C/currency enum')
        semantics.append(sem)
        c=dict(parent_code=row['parent_code'],share_code=code,official_share_name=row['official_share_name'],share_class=row['share_class'],currency=row['currency'],target_index=row['target_index'],manager=row['manager_name'],
            eligibility=row['eligibility'],purchase_status=row['purchase_status'],mapping_status=mapping,EID_NAV_STATUS=status,
            eid_fund_id=fid or '',latest_nav_date=latest['nav_date'] if latest else '',latest_unit_nav=latest['unit_nav'] if latest else '',latest_cumulative_nav=latest['cumulative_nav'] if latest else '',
            retrieved_at=latest['retrieved_at'] if latest else queries[code][0]['receipt']['finished_at'],
            observed_lag_days=(localday(latest['retrieved_at'])-date.fromisoformat(latest['nav_date'])).days if latest else '',
            days_between_nav_and_retrieval=(localday(latest['retrieved_at'])-date.fromisoformat(latest['nav_date'])).days if latest else '',
            earliest_nav_date_observed=min(x['nav_date'] for x in valid) if valid else '',latest_nav_date_observed=latest['nav_date'] if latest else '',
            records_available_in_query=max(q['total'] for q in queries[code]) if queries[code] else 0,records_returned=sum(q['returned'] for q in queries[code]),
            usable_records_observed=len(valid),nav_sample_records=min(10,len(valid)),unit_nav_source_field='shareNetValue',unit_nav_semantics_status=sem['unit_nav_semantics_status'],
            cumulative_nav_source_field='totalNetValue',nav_date_source_field='valuationDate',currency_source_field=latest['currency_source_field'] if latest else '',
            currency_binding=sem['currency_binding'],labeled_detail_matches=len(detail_matches),structural_validation=structural[-1]['status'],
            observed_disclosure_pattern='OBSERVED_DISCLOSURE_PATTERN_ONLY; no freshness SLA or universal QDII T+n',
            freshness_status='NOT_ASSESSED_NO_ADMITTED_NAV_CALENDAR',gap_reason=';'.join(sorted(set(problems))) if problems else ids['mapping_limit'])
        coverage.append(c);samples.extend(valid[:10])
        if status!='VALIDATED_EXACT_SHARE_NAV':gaps.append({**{k:c[k] for k in ('parent_code','share_code','official_share_name','share_class','currency','target_index','manager','eligibility','purchase_status','EID_NAV_STATUS','gap_reason')},'next_action':'OWNER_MANAGER_NAV_SOURCE_CLOSURE_REQUIRED; no manager fallback implemented'})

    cross=[];cross_share=[]
    for code in source01['eligible_overlap']:
        e={r['nav_date']:r for r in samples if r['share_code']==code}
        m={r['nav_date']:r for r in source01['samples'] if r['share_code']==code}
        common=sorted(e.keys()&m.keys(),reverse=True)[:5]
        cross_share.append(dict(share_code=code,common_dates=common,status='COMPLETED_5_COMMON_DATES' if len(common)>=5 else 'INSUFFICIENT_OVERLAP_DATES'))
        for d in common:
            a,b=e[d],m[d];status,absolute,relative=s01.compare(a['unit_nav'],b['unit_nav'],a['currency'],b['currency'])
            cross.append(dict(share_code=code,nav_date=d,eid_unit_nav=a['unit_nav'],source01_unit_nav=b['unit_nav'],absolute_difference=str(absolute),relative_difference=str(relative),
                eid_currency=a['currency'],source01_currency=b['currency'],status=status,eid_body_sha256=a['body_sha256'],source01_body_sha256=b['body_sha256'],
                eid_request_id=a['request_id'],source01_locator=b['locator'],rounding_precision_proof='NOT_USED; no rounding tolerance admitted'))
    counts=Counter(r['EID_NAV_STATUS'] for r in coverage);cc=Counter(r['status'] for r in cross)
    net=[r for r in requests if r['network_request']]
    waf=[r['request_id'] for r in net if r['raw_path'] and b'<title>waf' in readraw(r).lower()]
    intervals=[(datetime.fromisoformat(b['started_at'])-datetime.fromisoformat(a['started_at'])).total_seconds() for a,b in zip(net,net[1:])]
    fingerprints=[(r['method'],r['normalized_url'],json.dumps(r.get('form'),sort_keys=True),r['body_sha256']) for r in net]
    duplicate=len(fingerprints)-len(set(fingerprints))
    review_path=DOCS/(P+'-accuracy-review.json');review=load(review_path)['status'] if review_path.exists() else 'PENDING'
    validated=counts['VALIDATED_EXACT_SHARE_NAV'];bad=sum(cc[s] for s in ('MISMATCH','DATE_MISMATCH','CURRENCY_MISMATCH'))
    enough=all(len(x['common_dates'])>=5 for x in cross_share)
    primary=('YES' if validated==29 else 'YES_WITH_GAPS' if validated else 'NO') if review=='PASS' and not bad and enough else 'NO'
    latest=[c['latest_nav_date'] for c in coverage if c['latest_nav_date']]
    by_index={k:dict(ELIGIBLE=sum(c['target_index']==k for c in coverage),EID_VALIDATED=sum(c['target_index']==k and c['EID_NAV_STATUS']=='VALIDATED_EXACT_SHARE_NAV' for c in coverage),
        EID_GAPS=sum(c['target_index']==k and c['EID_NAV_STATUS']!='VALIDATED_EXACT_SHARE_NAV' for c in coverage)) for k in sorted({c['target_index'] for c in coverage})}
    summary=dict(RESULT='FUND_EID_NAV_SOURCE_VALIDATION_COMPLETE',VALIDATION_OUTCOME='PASS_FULL_COVERAGE' if validated==29 else 'PASS_PARTIAL_COVERAGE' if validated else 'BLOCKED_TECHNICAL',
        SOURCE_BUSINESS_FREEZE_SHA=FREEZE,CURRENT_MAIN_SHA=main,ELIGIBLE_INPUT_ROWS=len(rows),UNIQUE_SHARE_CODES=len({x['share_code'] for x in rows}),
        EID_EXACT_IDENTITY_FOUND=sum(x['mapping_status']=='EXACT_SHARE_MATCH' for x in identities),EID_EXACT_SHARE_NAV_VALIDATED=validated,
        EID_NAV_MISSING=counts['EXACT_SHARE_FOUND_NAV_MISSING'],EID_SEMANTICS_UNRESOLVED=counts['IDENTITY_FOUND_NAV_SEMANTICS_UNRESOLVED'],EID_IDENTITY_NOT_FOUND=counts['EID_EXACT_SHARE_NOT_FOUND'],
        TECHNICAL_FAILURE=counts['TECHNICAL_ACCESS_FAILURE'],OFFICIAL_SOURCE_CONFLICT=counts['OFFICIAL_SOURCE_CONFLICT'],EID_NAV_COVERAGE=f'{validated}/{len(rows)}',BY_INDEX=by_index,
        TOTAL_SOURCE01_CONTRACTS=source01['total_contracts'],ELIGIBLE_SOURCE01_OVERLAP=len(source01['eligible_overlap']),SOURCE01_OVERLAP_CODES=source01['eligible_overlap'],
        CROSSCHECK_SHARES=len({r['share_code'] for r in cross}),CROSSCHECK_COMMON_DATES=len(cross),CROSSCHECK_UNIQUE_CALENDAR_DATES=len({r['nav_date'] for r in cross}),
        EXACT_MATCH_ROWS=cc['EXACT_MATCH'],ROUNDING_COMPATIBLE_ROWS=cc['ROUNDING_COMPATIBLE'],MISMATCH_ROWS=cc['MISMATCH'],DATE_MISMATCH_ROWS=cc['DATE_MISMATCH'],CURRENCY_MISMATCH_ROWS=cc['CURRENCY_MISMATCH'],
        CROSSCHECK_BY_SHARE=cross_share,MISMATCH_DETAILS=[r for r in cross if r['status'] in ('MISMATCH','DATE_MISMATCH','CURRENCY_MISMATCH')],
        EARLIEST_LATEST_NAV_DATE=min(latest) if latest else None,LATEST_LATEST_NAV_DATE=max(latest) if latest else None,
        UNIT_NAV_FIELD='shareNetValue',CUMULATIVE_NAV_FIELD='totalNetValue',NAV_DATE_FIELD='valuationDate',CURRENCY_FIELD='No populated dedicated currency field; explicit shortName or frozen exact-code official identity inheritance',
        EID_NAV_PRIMARY_SOURCE_CANDIDATE=primary,PROVISIONAL_EID_NAV_PRIMARY_SOURCE_CANDIDATE='YES_WITH_GAPS' if validated and validated<29 and not bad else 'YES' if validated==29 and not bad else 'NO',
        RECOMMENDED_SOURCE_ROLE='EID_AND_MANAGER_CROSS_CHECK_REQUIRED' if validated else 'EID_NOT_ADMISSIBLE',
        SOURCE_USE_TERMS_STATUS='UNRESOLVED',PRODUCTION_ADMITTED='NO',SOURCE_ADMISSION_CEILING='PRODUCTION_SOURCE_CANDIDATE',ADMITTED_NAV_CALENDARS=[],
        FALLBACK_REQUIRED_SHARE_COUNT=len(gaps),FALLBACK_REQUIRED_CODES=[r['share_code'] for r in gaps],
        EID_REQUESTS=len(net),EID_SUCCESS=sum(r['http_status'] is not None and 200<=r['http_status']<300 and r['request_id'] not in waf for r in net),
        EID_FAILURES=sum(r['http_status'] is None or not 200<=r['http_status']<300 or r['request_id'] in waf for r in net),EID_RETRIES=sum(r['retry_count']>0 for r in net),
        EID_HTTP_2XX=sum(r['http_status'] is not None and 200<=r['http_status']<300 for r in net),EID_WAF_BLOCKED_REQUEST_IDS=waf,
        EID_REUSED_RAW_RESPONSES=sum(not r['network_request'] for r in requests),MINIMUM_EID_REQUEST_START_INTERVAL_SECONDS=min(intervals) if intervals else None,
        SOURCE01_LOCAL_READS=source01['source01_local_reads'],SOURCE01_VALIDATION_REQUESTS=0,MANAGER_NEW_NETWORK_REQUESTS=0,MANAGER_NEW_NAV_DISCOVERY_REQUESTS=0,DUPLICATE_RAW_DOWNLOADS=duplicate,
        DUPLICATE_RAW_DOWNLOADS_DEFINITION='Repeated (method, normalized_url, form, body_sha256). Distinct public POST exact-code forms are distinct queries even if both negative response bodies are identical; raw storage is content-addressed.',
        THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SOURCE02_STATUS='NOT_PASS',INDEPENDENT_ACCURACY_REVIEW=review,
        BRANCH=lineage['branch'],PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',
        BLOCKERS=['EID exact NAV identity unclosed for '+','.join(r['share_code'] for r in gaps)] if gaps else [],
        PRODUCTION_BLOCKERS=['source-use terms unresolved','adapter/parser tests and contract admission not implemented','freshness/calendar/fail-safe/scheduler decisions pending','stability observed in one bounded capture only; no uptime guarantee'],
        NEXT_ACTION='RETURN_TO_OWNER_FOR_EID_NAV_ADAPTER_IMPLEMENTATION_PLAN' if primary=='YES' else 'RETURN_TO_OWNER_FOR_EID_PLUS_MANAGER_FALLBACK_PLAN' if primary=='YES_WITH_GAPS' else 'RETURN_TO_OWNER_FOR_MANAGER_NAV_SOURCE_CLOSURE',
        ARTIFACTS=[rel(DOCS/n) for n in [P+'.md',P+'.json',P+'-coverage.csv',P+'-identity-map.csv',P+'-nav-samples.csv',P+'-source01-crosscheck.csv',P+'-request-manifest.jsonl',P+'-source-semantics.json',
            'FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json','FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv',P+'-accuracy-review.md',P+'-accuracy-review.json',P+'-sha256.json']],
        SHA256_MANIFEST=rel(DOCS/(P+'-sha256.json')),COMMIT_LOCATOR='Local branch final commit; exact SHA returned to owner after commit (not self-embedded)',
        FINAL_SCOPE_STATEMENT=FINAL_SENTENCE)
    assert sum(counts.values())==29 and duplicate==0 and (not intervals or min(intervals)>=5.1)
    save(DOCS/(P+'.json'),summary)
    table(P+'-coverage.csv',coverage);table(P+'-identity-map.csv',identities);table(P+'-nav-samples.csv',samples)
    table(P+'-source01-crosscheck.csv',cross, list(cross[0]) if cross else ['share_code','nav_date','eid_unit_nav','source01_unit_nav','absolute_difference','relative_difference','eid_currency','source01_currency','status'])
    if gaps:table('FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv',gaps)
    save(DOCS/(P+'-source-semantics.json'),dict(source='CSRC EID',scope='RESEARCH_ONLY',share_semantics=semantics,
        field_provenance=dict(public_script_request_id='R0004',unit_nav='defaultColumns third column -> row.shareNetValue; defaultHeader 当日净值; per-share detail labelled 单位净值 with matching values',
            cumulative_nav='defaultColumns fourth column -> row.totalNetValue; header 累计净值; independent detail column',nav_date='defaultColumns mData=valuationDate; header 估值日期; independent of empty reportSendDate and retrieval time',
            currency='Never read empty fund.raiseCurrency as evidence; no currency default or FX conversion; inherit only frozen exact-code official identity if name lacks explicit currency'),
        terms=dict(status='UNRESOLVED',index_copyright='中国证券监督管理委员会; see R0001 footer',
            visible_external_website_statement='http://www.csrc.gov.cn/csrc/c100227/c1362477/content.shtml',external_statement_read=False,
            external_statement_limit='Outside user-permitted eid.csrc.gov.cn host, so not fetched; no automation permission inferred from public access',
            robots=[dict(request_id=r['request_id'],http_status=r['http_status'],body_sha256=r['body_sha256'],access_outcome='WAF_BLOCKED_HTTP200' if r['request_id'] in waf else 'PUBLIC_RESPONSE_REQUIRES_REVIEW',followed_external_assets=False) for r in requests if urlsplit(r['url']).path=='/robots.txt']),
        observed_disclosure_pattern='Latest validated exact-share dates observed, lag in Asia/Shanghai calendar days only. No universal QDII T+n, no FRESH/STALE decision, no calendar admission.'))
    save(EVID/'structural-validation.json',structural);save(EVID/'excluded-rows.json',excluded)
    save(EVID/'query-summary.json',[dict(share_code=code,request_id=q['receipt']['request_id'],params=q['params'],records_available_in_query=q['total'],returned=q['returned']) for code in queries for q in queries[code]])
    save(EVID/'detail-bindings.json',{fid:dict(parent_code=d['parent_code'],request_id=d['receipt']['request_id'],sections=d['sections']) for fid,d in details.items()})
    candidate=dict(source_id='CSRC_EID_EXACT_SHARE_NAV_RESEARCH_CANDIDATE_20261018',research_only=True,production_admitted=False,source02_status='NOT_PASS',official_owner='中国证券监督管理委员会',base_url='http://eid.csrc.gov.cn',
        identity_lookup_method='Public exact-code NAV GET, plus observed anonymous POST /fund/disclose/validate_fund.do cFundCode, then /fund/disclose/fund_detail.do?fundId=<fund.idStr>',
        exact_share_binding_method='row.code == six-character share_code AND scoped fund.idStr/classification.code AND exact share code in labelled detail section title; never parent-only or global classification enum',
        nav_endpoint='http://eid.csrc.gov.cn/fund/disclose/getPublicFundJZInfoMore.do',request_method='GET',required_params=dict(aoData='JSON array of {name,value}; official DataTables envelope plus fundType,fundCompanyShortName,fundCode,fundName,startDate,endDate',
            observed_pagination='sEcho,iColumns,sColumns,iDisplayStart,iDisplayLength,mDataProp_0..4',fundCode='frozen six-digit exact share code',window='bounded caller-specified NAV-date interval; research used 2026-09-18..2026-10-18',page_size='10 pilot / 20 standard; see request manifest; no full history'),
        response_format='JSON object: aaData array; iTotalRecords and iTotalDisplayRecords include parent rows with empty NAV',unit_nav_field='aaData[].shareNetValue',cumulative_nav_field='aaData[].totalNetValue',nav_date_field='aaData[].valuationDate',
        currency_field=None,currency_binding='Explicit exact-share shortName currency, otherwise versioned frozen exact-code official identity currency; never default CNY or empty fund.raiseCurrency',
        parser_rules=['Preserve exact code and original share name/classification/fundId','Decimal only; retain original decimal strings and trailing precision','Map fields by official JS and per-share labelled detail corroboration','Skip empty unit NAV; preserve excluded-row reason; do not use parent NAV for child shares','Reject conflicting duplicate dates, nonfinite/nonpositive UNIT_NAV, future NAV_DATE, identity/currency conflicts','Retain CUMULATIVE_NAV separately even when equal; do not derive disclosure date from NAV_DATE or retrieved_at'],
        missing_value_rules={'unit_nav':'empty/null => unavailable; never zero','cumulative_nav':'empty/null => missing separate field; never copy UNIT_NAV','nav_date':'empty/invalid => reject record','currency':'ambiguous identity/currency => SEMANTICS_UNRESOLVED','identity':'empty exact-code result is query-scope negative; lookup/detail inspection required'},
        request_rate_rule='Single serial host requester; start-to-start >=5.1 seconds; content-addressed cache and receipts',
        error_handling='At most one retry for timeout/5xx; stop security denial 401/403/405/412/429/WAF; no CAPTCHA/auth bypass; no redirect followed in this research',
        no_login_required=True,observed_no_token_required=True,coverage=summary['EID_NAV_COVERAGE'],closed_exact_codes=[r['share_code'] for r in coverage if r['EID_NAV_STATUS']=='VALIDATED_EXACT_SHARE_NAV'],excluded_exact_codes=summary['FALLBACK_REQUIRED_CODES'],
        source_use_terms_status='UNRESOLVED',technical_stability='Observed all NAV/detail calls HTTP200 in one bounded session; no production stability guarantee',
        freshness_observability='Official NAV_DATE observable for validated shares; publication time absent; lag observed only',admitted_nav_calendars=[],freshness_sla=None,
        fail_safe='Research recommendation only: fail closed on semantics, identity, date, currency or source conflicts; never silently substitute another share',
        independent_accuracy_review=review,recommended_source_role=summary['RECOMMENDED_SOURCE_ROLE'],production_followups=summary['PRODUCTION_BLOCKERS'])
    save(DOCS/'FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json',candidate)
    lines=['# CSRC EID exact-share NAV source validation — 2026-10-18','',
        f"研究结果：**{summary['VALIDATION_OUTCOME']}**。精确份额 NAV 覆盖 **{validated}/29**；统一29条主源假设未完全成立。主源候选：`{primary}`；独立审查：`{review}`。",'',
        f"冻结业务 `{FREEZE}`；origin/main `{main}`，漂移 `{lineage['main_drift']}`。程序读取最终 eligible manifest 与 NAV next input，均29条且exact code集合相同；标普500 {by_index['SP500']['ELIGIBLE']}、纳斯达克100 {by_index['NASDAQ100']['ELIGIBLE']}。",'',
        '公开链路：[EID首页](http://eid.csrc.gov.cn/fund/disclose/index.html) → index.js → public_net_value_subpage.html/.js → getPublicFundJZInfoMore.do（GET，aoData）→ 结果code/fund.idStr → fund_detail.do的精确代码分类NAV表。首页及脚本复用已验SHA256原件；本轮NAV/详情按host串行取证。', '',
        '## 覆盖与缺口','', '| 指数 | eligible | validated | gaps |','|---|---:|---:|---:|']
    lines += [f"| {k} | {v['ELIGIBLE']} | {v['EID_VALIDATED']} | {v['EID_GAPS']} |" for k,v in by_index.items()]
    lines += ['',f"精确身份 {summary['EID_EXACT_IDENTITY_FOUND']}；NAV missing {summary['EID_NAV_MISSING']}；语义未闭合 {summary['EID_SEMANTICS_UNRESOLVED']}；精确身份未找到 {summary['EID_IDENTITY_NOT_FOUND']}；technical failure {summary['TECHNICAL_FAILURE']}。",'']
    for g in gaps:lines.append(f"- `{g['share_code']}` {g['official_share_name']}（{g['currency']}）：{g['gap_reason']}")
    lines += ['', '上述缺口仅指本轮公开NAV查询、匿名身份查询及母基金NAV分类表未闭合；不声称EID所有法律文件均无该份额。两份额不得借用017641人民币A或019305人民币C的数值。', '',
        '## 字段、日期、币种','',
        '`shareNetValue` → UNIT_NAV；`totalNetValue` → CUMULATIVE_NAV；`valuationDate` → NAV_DATE。映射由官方JS表头/renderer和每份额详情的“单位净值/累计净值/估值日期”及逐值匹配共同证明，见source-semantics。不能用未填的raiseCurrency证明币种；名称显式人民币/美元时从名称读取，否则按冻结官方精确代码身份无歧义继承，并逐条保存证据引用。', '',
        f"保存 {len(samples)} 条近期NAV样本，每个验证份额10条。raw保留查询返回的全部记录；records_available_in_query为服务端报告数，可能包含没有NAV的母基金行；earliest/latest observed仅表示本次实际取得的有效记录范围，不代表全历史深度。最新NAV日期范围 {summary['EARLIEST_LATEST_NAV_DATE']}..{summary['LATEST_LATEST_NAV_DATE']}。retrieved_at独立保存，observed lag按Asia/Shanghai日历日计算；reportSendDate为空，披露日期不补造。", '',
        '即使观测到单位与累计数值相同，也保留两个字段。分类编号必须在母基金及精确代码上下文解释，例如建信2030-1010为A美元、2030-1020为A人民币，不能套全局A/C字典。结构校验检查日期、正数、Decimal类型及同日冲突；无SOURCE01重叠份额的结构校验不等于manager交叉验证。', '',
        'ADMITTED_NAV_CALENDARS仍为空；不作FRESH/STALE判定，不创建freshness SLA，不套统一QDII T+n，不做FX。', '',
        '## SOURCE01交叉验证','',
        f"6条合同与eligible做exact-code join，重叠 {len(source01['eligible_overlap'])} 条：{', '.join(source01['eligible_overlap'])}。只读取已有官方XLS/XML原件，不新增manager网络请求。最近5个共同日期逐份额比较，共 {len(cross)} 个share-date配对、{len({r['nav_date'] for r in cross})} 个独立日历日期。", '',
        f"EXACT_MATCH={cc['EXACT_MATCH']}；ROUNDING_COMPATIBLE={cc['ROUNDING_COMPATIBLE']}；MISMATCH={cc['MISMATCH']}；DATE_MISMATCH={cc['DATE_MISMATCH']}；CURRENCY_MISMATCH={cc['CURRENCY_MISMATCH']}。使用Decimal，未启用容差或rounding放宽；日期交集不足会明确记录INSUFFICIENT_OVERLAP_DATES。本轮mismatch详情：{json.dumps(summary['MISMATCH_DETAILS'],ensure_ascii=False)}。", '',
        '## 访问纪律与使用条件','',
        f"新EID请求 {len(net)}；成功 {summary['EID_SUCCESS']}；失败 {summary['EID_FAILURES']}；重试 {summary['EID_RETRIES']}；复用raw {summary['EID_REUSED_RAW_RESPONSES']}；最小start-to-start {summary['MINIMUM_EID_REQUEST_START_INTERVAL_SECONDS']} 秒。SOURCE01_LOCAL_READS={summary['SOURCE01_LOCAL_READS']}（逻辑取证输入：合同、原receipt、原语义证据及两个raw；不含复算重复IO）。SOURCE01_VALIDATION_REQUESTS=0；MANAGER_NEW_NETWORK_REQUESTS=0；MANAGER_NEW_NAV_DISCOVERY_REQUESTS=0。", '',
        'DUPLICATE_RAW_DOWNLOADS=0按method+normalized_url+form+body_sha256计算。017642/017643是不同POST业务查询，均返回相同false字节，raw按SHA256只存一份；不是同一请求的重复下载。每次请求及旧证据capture时间保留在manifest，缺失旧元数据保持null并保存原receipt。无第三方业务证据、登录、cookie、token或安全绕过。', '',
        'SOURCE_USE_TERMS_STATUS=UNRESOLVED。robots.txt返回HTTP200的WAF拦截HTML（计EID_FAILURES=1，HTTP_2XX另计）；未重试、未执行或抓取拦截页的外部资源，随后没有EID请求。首页网站声明指向www.csrc.gov.cn，超出本轮eid-only范围，未访问。公开可访问不能证明批量/自动化获准，robots结果也不等于授权。详细HTTP结果见source-semantics及request manifest。', '',
        '## 候选决策与边界','',
        f"EID_NAV_PRIMARY_SOURCE_CANDIDATE={primary}（审查未PASS前保持NO，provisional结果单列）。推荐 `{summary['RECOMMENDED_SOURCE_ROLE']}`：已验证覆盖可作为研究候选，但两条美元份额仍需owner安排manager来源闭合；有限窗口和3份额交叉验证不证明长期稳定性，采用前须完善持续交叉核验和失败关闭。", '',
        'SOURCE02_STATUS=NOT_PASS；PRODUCTION_ADMITTED=NO。未修改SOURCE01、生产adapter、scheduler、frontend、直销冻结或投资框架。adapter实现、parser测试、来源合同准入、freshness/fail-safe/scheduler及使用条件决策留给后续阶段。PUSH=NOT_PERFORMED；MERGE=NOT_PERFORMED。', '',
        'NEXT_ACTION='+summary['NEXT_ACTION'], '', '## 产物与复算', '',
        '数据表、原始证据和审查结果均受SHA256清单绑定。研究脚本和证据目录也纳入清单；哈希清单本身的SHA256在最终交付消息给出。独立审查与作者验证结果分开保存。', '',
        '\n'.join('- ['+Path(p).name+']('+Path(p).name+')' for p in summary['ARTIFACTS']), '',
        '离线复算：`python docs/work-units/'+P+'-build.py`；验证：`python docs/work-units/'+P+'-verify.py --final`。运行不新增网络请求。raw使用Git属性保留原字节；既有换行规则完整保留，新增规则仅限本包。', '',
        FINAL_SENTENCE, '']
    (DOCS/(P+'.md')).write_text('\n'.join(lines),'utf-8')
    print(json.dumps({k:summary[k] for k in ('VALIDATION_OUTCOME','EID_NAV_COVERAGE','FALLBACK_REQUIRED_CODES','EXACT_MATCH_ROWS','EID_REQUESTS','EID_FAILURES','INDEPENDENT_ACCURACY_REVIEW')},ensure_ascii=False))
    return summary

if __name__=='__main__':build()
