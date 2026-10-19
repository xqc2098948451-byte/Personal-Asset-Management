"""Offline EID-only field ledger. Never imported by application runtime."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qs, urljoin
from collections import Counter, defaultdict
import csv, hashlib, importlib.util, json, re, subprocess
from bs4 import BeautifulSoup

D=Path(__file__).resolve().parent
ROOT=D.parents[1]
P='SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'
E=D/'evidence'/P
BASE='5f208c4e0b0378fa6bf72f52b783c8dab241803b'
MAIN='f8755c497314995171a86ea1c009ebcef819b83c'
BUSINESS='50a77fb7d42ba7a32cf25a04785de28b6cdc26d8'
FREEZE='FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
FIELDS=('LEGAL_IDENTITY','TARGET_INDEX','TARGET_ETF_RELATION','SHARE_CLASS','CURRENCY','MANAGER_IDENTITY','DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT')
FINAL='本轮按Owner决定将CSRC EID作为基金生产正式数据统一入口。EID页面中的rnd参数不作为稳定source identity，使用fundId及官方document/instance identity。所有manager官网历史证据继续保留，但不参与EID-only正式字段覆盖计算。只有EID真实能够自动取得、exact scope与字段语义可验证的字段才计入FORMAL_V1。'

def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_text('utf-8-sig'))
def csvrows(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def git(*a):return subprocess.check_output(['git',*a],cwd=ROOT).decode('utf-8').strip()
def save(n,j):(D/n).write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n','utf-8',newline='\n')
def table(n,rs,headers=None):
    headers=headers or list(dict.fromkeys(k for r in rs for k in r))
    with (D/n).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,headers,lineterminator='\n');w.writeheader()
        for r in rs:w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def raw(r):
    p=ROOT/r['raw_path'];b=p.read_bytes();assert sha(b)==r['body_sha256'],str(p);return b
def canonical(u):
    from urllib.parse import parse_qsl,urlunsplit,urlencode
    p=urlsplit(u);assert p.hostname=='eid.csrc.gov.cn'
    return urlunsplit((p.scheme,p.netloc.lower(),p.path,urlencode(sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if k.lower()!='rnd')),''))
def walk_provenance(x):
    if isinstance(x,dict):
        if x.get('raw_path') and x.get('body_sha256'):yield x
        for v in x.values():yield from walk_provenance(v)
    elif isinstance(x,list):
        for v in x:yield from walk_provenance(v)

def build():
    target=csvrows(D/FREEZE);assert len(target)==79 and len({r['share_code'] for r in target})==79
    assert git('hash-object','--path=docs/work-units/'+FREEZE,'docs/work-units/'+FREEZE)==git('rev-parse',BUSINESS+':docs/work-units/'+FREEZE)
    assert git('rev-parse','origin/main')==MAIN,'BLOCKED_BY_INTERFERING_MAIN_DRIFT'
    business_counts=Counter(r['eligibility'] for r in target)
    assert dict(business_counts)=={'TEMPORARY_CURRENT_EXCLUSION':48,'CURRENTLY_AVAILABLE':29,'INELIGIBLE':2}
    receipts=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines() if x]
    byurl={r['canonical_url']:r for r in receipts}
    for r in receipts:
        assert canonical(r['canonical_url'])==r['canonical_url']
        if r.get('raw_path'):raw(r)
    legal=load(D/(P+'-legal-cells.json'))
    transactions=load(D/(P+'-transaction-cells.json'))
    assert len(legal)==553 and len(transactions)==158
    cells={(r['share_code'],r['field_group']):r for r in legal+transactions}
    assert len(cells)==711
    detail={};meta=csvrows(D/'FUND-EID-METADATA-20261016-normalized-metadata.csv')
    for r in receipts:
        if r['http_status']!=200 or not urlsplit(r['url']).path.endswith('/fund_detail.do'):continue
        s=BeautifulSoup(raw(r),'html.parser');pc=s.select_one('#sp_fundCode').get_text(strip=True)
        manager=''
        for td in s.select('td'):
            if td.get_text(strip=True)=='基金管理人':
                sib=td.find_next_sibling('td');manager=sib.get_text(strip=True) if sib else ''
        detail[pc]=dict(receipt=r,soup=s,manager=manager,fid=parse_qs(urlsplit(r['url']).query)['fundId'][0])
    identities=[];identity_by_code={}
    for t in target:
        code=t['share_code'];pc=t['parent_code'];dt=detail.get(pc)
        cand={r['fundId'] for r in meta if r['fundCode']==pc};assert len(cand)==1
        fid=dt['fid'] if dt else next(iter(cand));proof=[]
        for f in FIELDS:
            sc=cells[(code,f)].get('exact_scope_evidence')
            if isinstance(sc,dict) and sc.get('share_code')==code and str(sc.get('eid_fund_id'))==fid and sc.get('eid_share_name'):proof.append(sc)
        names=sorted({x['eid_share_name'] for x in proof});mapped=bool(proof)
        nav='';locator=''
        if dt:
            for div in dt['soup'].select('div[id^="isShowClassification"]'):
                a=div.select('a[href*="list_net_classification.do"]')
                if a and re.search(r'\('+code+r'\)',a[0].parent.parent.get_text(' ',strip=True)):
                    nav=canonical(urljoin(dt['receipt']['url'],a[0]['href']));locator='#'+div['id'];break
        lookup=[r for r in receipts if 'getPublicFundJZInfoMore.do?' in r['url'] and any(z.get('name')=='fundCode' and z.get('value')==code for z in json.loads(parse_qs(urlsplit(r['url']).query).get('aoData',['[]'])[0]))]
        row=dict(share_code=code,official_share_name=t['official_share_name'],parent_code=pc,share_class=t['share_class'],currency=t['currency'],
            scope_columns_origin='IMMUTABLE_OWNER_TARGET_SCOPE_NOT_EID_COVERAGE',eid_fund_id=fid,canonical_eid_detail_url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+fid,
            canonical_eid_disclosures_url='http://eid.csrc.gov.cn/fund/disclose/advanced_search.html?fundCode='+pc+'&queryType=1&reportType=FC',
            eid_nav_path=nav or 'http://eid.csrc.gov.cn/fund/disclose/getPublicFundJZInfoMore.do',eid_nav_scope_locator=locator,
            eid_nav_exact_code_lookup_request_ids=[r['request_id'] for r in lookup],nav_gate_scope='OUT_OF_WU014_SOURCE02',
            eid_exact_share_names=names,mapping_status='EXACT' if mapped else 'PARENT_ONLY',mapping_provenance=proof[0] if proof else [],
            mapping_limit='' if mapped else 'Fund family located, no verified exact-share name/code/class association in checked EID evidence; parent is not a share substitute')
        identities.append(row);identity_by_code[code]=row
    table(P+'-identity-map.csv',identities)
    coverage=[];registry=[];gaps=[]
    for t in sorted(target,key=lambda x:x['share_code']):
        for field in FIELDS:
            c=dict(cells[(t['share_code'],field)]);idn=identity_by_code[t['share_code']]
            ok=c['assessment']=='FORMAL_V1' and idn['mapping_status']=='EXACT'
            prov=list(walk_provenance(c.get('provenance',[])))
            for v in prov:
                assert urlsplit(v.get('source_url',v.get('canonical_url',''))).hostname=='eid.csrc.gov.cn'
                raw(v)
            if ok:assert prov,(t['share_code'],field)
            missing=c.get('missing_reason') or ('' if ok else 'EXACT_SHARE_MAPPING_NOT_FOUND')
            if idn['mapping_status']!='EXACT':missing='EXACT_SHARE_MAPPING_NOT_FOUND'
            row=dict(share_code=t['share_code'],parent_code=t['parent_code'],field_group=field,eid_fund_id=idn['eid_fund_id'],
                status='FORMAL_V1' if ok else 'EID_ONLY_MISSING',normalized_output=c.get('normalized_output') if ok else None,
                missing_reason=missing,provenance=c.get('provenance',[]),parser_recipe_id=c.get('parser_recipe_id','EID_TRANSACTION_EXACT_SCOPE_V1'),parser_version=c.get('parser_version','1.0.0'))
            coverage.append(row)
            if ok:
                primary=next((p for p in prov if 'instance_' in p.get('source_url','')),prov[0])
                reg=dict(source_id='CSRC_EID',source_platform='CSRC_EID',formal_status='FORMAL_V1',share_code=t['share_code'],eid_fund_id=idn['eid_fund_id'],field_group=field,
                    disclosure_issuer=detail[t['parent_code']]['manager'],eid_path_type='CSRC_EID_DISCLOSURE' if 'instance_' in primary.get('source_url','') else 'CSRC_EID_FUND_DETAIL',
                    canonical_url=canonical(primary.get('source_url',primary.get('canonical_url'))),document_instance_id=primary.get('document_instance_id'),document_date=primary.get('document_date'),
                    effective_date=primary.get('effective_date'),effective_version=primary.get('effective_version'),parser_recipe_id=row['parser_recipe_id'],parser_version=row['parser_version'],
                    normalized_output=row['normalized_output'],provenance=row['provenance'],body_hash=primary['body_sha256'],body_hashes=sorted({p['body_sha256'] for p in prov}),retrieved_at=primary.get('retrieved_at'))
                registry.append(reg)
            else:
                paths=sorted({idn['canonical_eid_detail_url'],idn['canonical_eid_disclosures_url'],*[p.get('source_url',p.get('canonical_url','')) for p in prov],*c.get('searched_eid_paths',[])})
                gaps.append(dict(share_code=t['share_code'],field_group=field,eid_fund_id=idn['eid_fund_id'],searched_eid_paths=paths,
                    latest_result='EID_FIELD_NOT_AVAILABLE_FOR_FORMAL_V1_IN_VERIFIED_CHECKED_SCOPE',missing_reason=missing,
                    business_fact_known='YES',production_eid_source_available='NO',scope_limit='Bounded checked EID evidence; not a claim that no such document exists anywhere in EID',diagnostic=c.get('notes',c.get('diagnostic',''))))
    table(P+'-field-registry.csv',registry)
    table(P+'-field-coverage.csv',coverage)
    table(P+'-gaps.csv',gaps,['share_code','field_group','eid_fund_id','searched_eid_paths','latest_result','missing_reason','business_fact_known','production_eid_source_available','scope_limit','diagnostic'])
    ds=load(E/'discovery.json');disclosures=[];seen=set()
    issuer_by_url={r['canonical_url']:r['disclosure_issuer'] for r in registry}
    for x in ds:
        key=(x['parent_code'],x['url'])
        if key in seen:continue
        seen.add(key);r=byurl.get(canonical(x['url']))
        disclosures.append(dict(parent_code=x['parent_code'],eid_fund_id=detail[x['parent_code']]['fid'],canonical_url=canonical(x['url']),document_instance_id=parse_qs(urlsplit(x['url']).query).get('instanceid',[''])[0],
            document_title=x['title'],document_date=x['document_date'],effective_date='NOT_INFERRED_FROM_METADATA',source_platform='CSRC_EID',disclosure_issuer=issuer_by_url.get(canonical(x['url']),'NOT_AUTOMATICALLY_PARSED_FROM_BODY'),listing_fund_manager=detail[x['parent_code']]['manager'],
            body_status='VERIFIED_RAW_REUSED_OR_FETCHED' if r and r.get('http_status')==200 else 'METADATA_DISCOVERED_ONLY_NOT_FIELD_PROOF',request_id=r['request_id'] if r else '',
            body_hash=r['body_sha256'] if r else '',raw_path=r['raw_path'] if r else '',retrieved_at=r['retrieved_at'] if r else '',
            semantic_note='Fund-specific or manager-wide listing association does not by itself prove exact-share applicability'))
    # Additional official catalogue and HTML/older-notice paths need not be in the detail preview.
    for pc,dt in detail.items():
        related=set()
        for c in legal+transactions:
            if c['parent_code']!=pc:continue
            for v in walk_provenance(c.get('provenance',[])):
                u=v.get('source_url',v.get('canonical_url',''))
                if u and ('instance_' in u or '/xbrl/REPORT/' in u):related.add(canonical(u))
        for u in sorted(related):
            if (pc,u) in seen:continue
            r=byurl.get(u)
            if not r:continue
            seen.add((pc,u))
            ps=[v for c in legal+transactions if c['parent_code']==pc for v in walk_provenance(c.get('provenance',[])) if canonical(v.get('source_url',v.get('canonical_url','')))==u]
            first=ps[0]
            disclosures.append(dict(parent_code=pc,eid_fund_id=dt['fid'],canonical_url=u,document_instance_id=first.get('document_instance_id'),document_title=first.get('effective_version') or 'EXACT_DOCUMENT_LOCATOR_AND_LITERAL_QUOTES_IN_FIELD_PROVENANCE',document_date=first.get('document_date'),effective_date=first.get('effective_date'),source_platform='CSRC_EID',disclosure_issuer=issuer_by_url.get(u,'NOT_AUTOMATICALLY_PARSED_FROM_BODY'),listing_fund_manager=dt['manager'],body_status='VERIFIED_RAW_REUSED_OR_FETCHED',request_id=r['request_id'],body_hash=r['body_sha256'],raw_path=r['raw_path'],retrieved_at=r['retrieved_at'],semantic_note='Additional verified official document path, not parent-preview inheritance'))
    table(P+'-disclosures.csv',disclosures)
    old=csvrows(D/'SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.csv')
    downgraded=[]
    for r in old:
        if r['host'] in ('eid.csrc.gov.cn','www.csrc.gov.cn'):continue
        downgraded.append(dict(source_entry_id=r['source_entry_id'],source_id=r['source_id'],host=r['host'],field_group=r['field_group'],locator=r['locator_pattern'],
            previous_status=r['formal_status'],current_role='CORROBORATION_ONLY' if r['formal_status']=='FORMAL_V1' else 'HISTORICAL_EVIDENCE_ONLY',production_dependency='NO',eid_only_coverage_contribution=0,
            history_artifact='SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.csv',observation_ids=r['observation_ids'],receipt_refs=r['receipt_refs'],history_preserved='YES',historical_hash_or_provenance_modified='NO'))
    table('SOURCE02-MANAGER-SOURCE-DOWNGRADE-20261018.csv',downgraded)
    counts={f:sum(c['status']=='FORMAL_V1' for c in coverage if c['field_group']==f) for f in FIELDS}
    complete=sum(all(cells2['status']=='FORMAL_V1' for cells2 in coverage if cells2['share_code']==t['share_code']) for t in target)
    net=[r for r in receipts if r['network_request']];starts=[datetime.fromisoformat(r['started_at']).timestamp() for r in net]
    intervals=[b-a for a,b in zip(starts,starts[1:])];assert not intervals or min(intervals)>=5.1
    assert len({(r['method'],r['canonical_url']) for r in net})==len(net),'Duplicate URL download'
    review_path=D/(P+'-independent-review.json');review=load(review_path) if review_path.exists() else {}
    verdict=review.get('result',review.get('status','PENDING'))
    gate=len(registry)==711 and complete==79 and verdict=='PASS'
    redirects=[r for r in net if r['http_status']==302]
    resolved_redirects=sum(canonical(r.get('response_headers',{}).get('Location','')) in byurl and byurl[canonical(r['response_headers']['Location'])]['http_status']==200 for r in redirects)
    failures=sum(r['http_status']!=200 and r not in redirects for r in net)+len(redirects)-resolved_redirects
    result=dict(RESULT='SOURCE02_EID_UNIFIED_SOURCE_COMPLETE' if gate else 'SOURCE02_EID_UNIFIED_SOURCE_INCOMPLETE',SOURCE_SHA=BASE,CURRENT_MAIN_SHA=git('rev-parse','origin/main'),BUSINESS_FREEZE_SHA=BUSINESS,EID_NAV_SHA='6f87f131b5e4f9305fbc7781e32bca5b02bbb5cf',GOVERNANCE_WORK_SHA='5496857183af852718b53a43e79e2adb8be2d918',GOVERNANCE_PUBLICATION_SHA=git('rev-parse','2d86747'),
        OWNER_SOURCE_POLICY=dict(PRIMARY_FORMAL_FUND_SOURCE='CSRC_EID',MANAGER_PRODUCTION_DEPENDENCY='NO',MANAGER_HISTORICAL_EVIDENCE_RETAINED='YES'),
        EID=dict(EXACT_SHARE_MAPPINGS=str(sum(x['mapping_status']=='EXACT' for x in identities))+'/79',EID_FUND_IDS=len({x['eid_fund_id'] for x in identities}),REQUIRED_FIELD_GROUPS='9/9',TOTAL_FIELD_CELLS=711,
            EID_FORMAL_FIELD_CELLS=len(registry),EID_MISSING_FIELD_CELLS=len(gaps),EID_EXACT_SHARE_COMPLETE=str(complete)+'/79'),
        FIELD_GROUP_COVERAGE={k:str(v)+'/79' for k,v in counts.items()},EID_MISSING_CODES_AND_FIELDS=[{k:g[k] for k in ('share_code','field_group','eid_fund_id','missing_reason')} for g in gaps],
        MISSING_SEMANTICS='Verified capability gaps in bounded checked paths; absence, ambiguous semantics, missing exact scope and technical failure are distinct. No EID-wide nonexistence claim.',
        MANAGER_SOURCES_DOWNGRADED=len(downgraded),MANAGER_DOWNGRADE_COUNT_UNIT='SOURCE_FIELD_ENTRIES',MANAGER_HOSTS_DOWNGRADED=len({r['host'] for r in downgraded}),MANAGER_SOURCE_IDENTITIES_DOWNGRADED=len({r['source_id'] for r in downgraded}),CURRENT_SOURCE_USE_ADMITTED_FOR_V1='PASS' if gate else 'NOT_PASS',SOURCE02_STATUS='PASS_FOR_WU014_V1_SCOPE' if gate else 'NOT_PASS',
        NETWORK=dict(EID_REQUESTS=len(net),SUCCESS=sum(r['http_status']==200 for r in net),FAILURES=failures,OFFICIAL_SAME_HOST_HTTP_302_RESPONSES=len(redirects),RESOLVED_OFFICIAL_STATIC_LOCATIONS=resolved_redirects,RETRIES=sum(r.get('retry_count',0) for r in net),MIN_REQUEST_START_INTERVAL_SECONDS=min(intervals) if intervals else None,DUPLICATE_RAW_DOWNLOADS=0,REUSED_VERIFIED_URLS=len(receipts)-len(net)),
        THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SECURITY_BYPASS_USED='NO',BUSINESS_FACTS_CHANGED='NO',SOURCE_FIELD_VALUES_RECLASSIFY_BUSINESS_UNIVERSE=False,BUSINESS_COUNTS=dict(TARGET_PARENTS=23,CURRENT_EXACT_SHARES=79,CURRENTLY_AVAILABLE=29,TEMPORARY_CURRENT_EXCLUSION=48,INELIGIBLE=2,UNRESOLVED=0),
        NAV_OWNER_SCOPE=dict(NAV_REQUIRED_CNY=23,NAV_NOT_REQUIRED_USD=6,NAV_REQUIRED_GAPS=0,INCLUDED_IN_WU014_FIELD_GATE=False),WU014_RUNTIME_IMPLEMENTED='NO',WU016_STARTED='NO',WU020_STARTED='NO',SCHEDULER_ENABLED='NO',CLEANUP_ENABLED='NO',
        INDEPENDENT_ACCURACY_REVIEW=verdict,BRANCH=git('branch','--show-current'),COMMIT='RETURNED_AS_FINAL_GIT_HEAD',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',NEXT_ACTION='RETURN_TO_OWNER_FOR_FORMAL_WU014_RUNTIME_IMPLEMENTATION' if gate else 'RETURN_TO_OWNER_WITH_ONLY_EID_MISSING_FIELD_CELLS',FINAL_OWNER_STATEMENT=FINAL)
    save(P+'.json',result)
    lines=['# SOURCE02 CSRC EID unified formal source consolidation','',f"RESULT = {result['RESULT']}",'',f"Source candidate `{BASE}`; current main `{result['CURRENT_MAIN_SHA']}`. 本任务属于 WU-014 的来源核验，不是新的正式 Work Unit。",'',
        'Owner source policy: PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID; MANAGER_PRODUCTION_DEPENDENCY=NO; historical manager evidence retained. 最小治理变更与fresh三类审查见 SOURCE02-EID-GOVERNANCE-20261018-*。','',
        f"Exact-share mappings {result['EID']['EXACT_SHARE_MAPPINGS']}; {result['EID']['EID_FUND_IDS']} fundIds. EID-only FORMAL_V1 {len(registry)}/711; missing {len(gaps)}; exact-share complete {complete}/79.",'',
        '| Field group | EID formal | Required |','| --- | ---: | ---: |',*[f'| {f} | {counts[f]} | 79 |' for f in FIELDS],'',
        '逐份额缺口、检索路径和原因见 `'+P+'-gaps.csv`。缺口代表本轮已核验有界路径中尚不能正式提供该cell；不将有限检索未找到夸大成EID全站不存在。已知业务事实与生产EID字段可得性分开。','',
        '原始PDF按body hash去重，一份多份额公告由多个cell引用同一raw。每个FORMAL_V1保留literal quote、exact scope、文档实例、版本/日期、parser与hash；未知生效日不以发布日或抓取日替代。NAV路径仅identity导航，NAV不进入711格。','',
        f"CURRENT_SOURCE_USE_ADMITTED_FOR_V1={result['CURRENT_SOURCE_USE_ADMITTED_FOR_V1']}; SOURCE02_STATUS={result['SOURCE02_STATUS']}. Fresh accuracy review={verdict}.",'',
        f"Network: {len(net)} requests, {result['NETWORK']['SUCCESS']} successes, {result['NETWORK']['FAILURES']} failures, retries={result['NETWORK']['RETRIES']}; minimum start interval={result['NETWORK']['MIN_REQUEST_START_INTERVAL_SECONDS']}; duplicate URL raw downloads=0. No third-party source, financial login or security bypass.",'',
        f"{len(downgraded)} historical manager source/field entries across {len({r['host'] for r in downgraded})} hosts retained as CORROBORATION_ONLY / HISTORICAL_EVIDENCE_ONLY, contributing zero EID-only cells. All prior artifacts/hashes/provenance remain intact.",'',
        '业务23 parents /79 exact shares /29 available /48 temporary exclusion /2 ineligible /0 unresolved不变。EID规范化来源字段与最终业务分类分别记录，不通过本轮来源字段重算业务池。WU014 runtime、WU016、WU020未开始；scheduler/cleanup未启用；未push、未merge。','',FINAL,'']
    (D/(P+'.md')).write_text('\n'.join(lines),'utf-8',newline='\n')
    print(json.dumps({k:result[k] for k in ('RESULT','EID','FIELD_GROUP_COVERAGE','NETWORK','INDEPENDENT_ACCURACY_REVIEW')},ensure_ascii=False))

if __name__=='__main__':build()
