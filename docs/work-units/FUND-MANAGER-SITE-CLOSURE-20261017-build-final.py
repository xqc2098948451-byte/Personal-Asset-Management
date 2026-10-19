"""Deterministic final research artifacts. Refuses pending or unaudited unresolved rows."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
from urllib.parse import urlsplit
import argparse,csv,hashlib,importlib.util,json,subprocess

D=Path(__file__).resolve().parent;ROOT=D.parents[1];P='FUND-MANAGER-SITE-CLOSURE-20261017'
U='FUND-FINAL-UNIVERSE-20260630';E=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')
MAIN='a949d88ca81d8994a033aa795a80c85876ac7181';EID='28e6e40d740eb5aade77d880af5e51a7ab3533b4'
STATUSES=('TARGET_SP500_OTC','TARGET_NASDAQ100_OTC','NON_TARGET_PROVEN','TARGET_INDEX_BUT_NOT_OTC','OFFICIAL_PUBLIC_DATA_UNRESOLVED')
REASONS={'MANAGER_SITE_NO_PRODUCT_PAGE','MANAGER_SITE_NO_HISTORICAL_DOCUMENT','HISTORICAL_EFFECTIVE_DATE_UNRESOLVED','TARGET_ETF_RELATION_UNRESOLVED','INDEX_IDENTITY_UNRESOLVED','CHANNEL_UNRESOLVED','DOCUMENT_CONFLICT','DOCUMENT_UNAVAILABLE','MANAGER_SITE_TECHNICAL_FAILURE','OTHER_OFFICIAL_DATA_GAP'}
POLICY={'fixed_universe_reference_date':'2026-06-30','observed_change_review_date':'2026-10-17','policy':'FIXED_20260630_UNIVERSE_WITH_OBSERVED_CURRENT_EFFECTIVE_CHANGES','owner_amendment_verbatim':'6月30日之后转变的按照现在的事实确认信息','scope_note':'保留固定14,170主代码名单及已有前序证据；本轮发现截止日后已生效变更者按当前官网有效事实确认，并另存截止日旧身份。不声称14170只均已重新验证到2026-10-17，也不再将混合结果称为纯2026-06-30状态快照。'}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def jl(path):return [json.loads(s) for s in Path(path).read_text('utf-8').split('\n') if s.strip()]
def dump(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def cell(v):
    if isinstance(v,(list,dict)):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
    if isinstance(v,bool):return str(v).lower()
    if isinstance(v,str):return v.replace('\r\n','\n')
    return '' if v is None else v
def write_csv(path,rows,fields=None):
    if fields is None:fields=list(dict.fromkeys(k for r in rows for k in r))
    with Path(path).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore',lineterminator='\n');w.writeheader()
        w.writerows({k:cell(r.get(k,'')) for k in fields} for r in rows)

def target_family(identity):
    # Legal tracking identity only; never call this with benchmark or holdings text.
    x=''.join(str(identity).upper().split()).replace('-','').replace('&','')
    if x in ('SP500','S&P500','标普500','标准普尔500','标准普尔500指数','标普500指数'):return 'SP500'
    if x in ('NASDAQ100','纳斯达克100','纳斯达克100指数','纳指100','纳指100指数'):return 'NASDAQ100'
    return ''

def main(seal=False):
    now=datetime.now(timezone.utc).isoformat()
    input_path=D/'FUND-EID-FINAL-PASS-20261016-manager-site-required.csv'
    with input_path.open(encoding='utf-8-sig',newline='') as f:inputs=list(csv.DictReader(f))
    input_codes=[r['primary_code'] for r in inputs];assert len(input_codes)==len(set(input_codes))==283
    blob=git('show',EID+':docs/work-units/'+input_path.name)
    assert blob.replace(b'\r\n',b'\n')==input_path.read_bytes().replace(b'\r\n',b'\n')
    nav=read(D/(P+'-navigation-input.json'))['funds'];nav_by={r['code']:r for r in nav}
    diagnostic=read(D/(P+'-diagnostic.json'));mapping={r['primary_code']:r for r in diagnostic['funds']}
    decisions=sum([read(D/(P+'-decisions-'+c+'.json')) for c in 'abc'],[])
    assert len(decisions)==283 and {r['primary_code'] for r in decisions}==set(input_codes)
    decision_by={r['primary_code']:r for r in decisions};assert len(decision_by)==283
    bounded_file=D/(P+'-bounded-review.json');bounded=read(bounded_file) if bounded_file.exists() else []
    bounds={r['primary_code']:r for r in bounded};assert len(bounds)==len(bounded)
    logs=jl(E/'requests.jsonl')
    by_hash=defaultdict(list)
    for m in logs:
        if m.get('sha256'):by_hash[m['sha256']].append(m)
    with (D/'FUND-EID-FINAL-PASS-20261016-evidence.csv').open(encoding='utf-8-sig',newline='') as f:
        for m in csv.DictReader(f):
            if m.get('sha256'):by_hash[m['sha256']].append(m)
    evidence=[];results=[];routes=[];checked_raw={}
    for code in input_codes:
        r=dict(decision_by[code]);fund=nav_by[code];mp=mapping[code]
        if r.get('review_state')!='CLOSED':
            assert code in bounds,('PENDING_WITHOUT_BOUNDED_ROUTE_REVIEW',code)
            b=bounds[code];assert b['reasonable_paths_reviewed'] is True and b['unresolved_reason'] in REASONS
            assert b.get('reviewed_routes') and b.get('remaining_gap') and not b.get('unattempted_observed_necessary_url')
            r.update(final_status='OFFICIAL_PUBLIC_DATA_UNRESOLVED',unresolved_reason=b['unresolved_reason'],decision_reason=b['remaining_gap'])
        assert r.get('final_status') in STATUSES,(code,r.get('final_status'))
        unresolved=r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED'
        if unresolved:assert r.get('unresolved_reason') in REASONS
        else:assert not r.get('unresolved_reason'),code
        basis=r.get('identity_time_basis') or 'CUTOFF_EVIDENCE_WITH_NO_OBSERVED_LATER_CHANGE'
        manager=r.get('current_manager_name') or r.get('fund_manager_name') or mp.get('fund_manager_name','')
        assert manager,(code,'NO_MANAGER_MAPPING')
        current=r.get('current_legal_name') or r.get('current_name_if_different','')
        final_name=current if basis.startswith('CURRENT') and current else r.get('legal_name_at_cutoff','')
        evs=[]
        for j,e0 in enumerate(r.get('evidence',[])):
            e=dict(e0);h=e.get('sha256','');assert h and e.get('raw_path'),(code,'MISSING_RAW_REF')
            metas=by_hash.get(h,[]);m=next((x for x in metas if x.get('raw_path') and Path(x['raw_path']).exists()),{})
            raw=m.get('raw_path',e['raw_path']);assert Path(raw).exists(),(code,raw)
            if raw not in checked_raw:checked_raw[raw]=sha(raw)
            assert checked_raw[raw]==h,(code,raw,h,checked_raw[raw])
            e.update(primary_code=code,evidence_id=code+':'+str(j+1),raw_path=raw,retrieved_at=e.get('retrieved_at') or m.get('retrieved_at',''),HTTP_status=m.get('HTTP_status'),capture_kind=m.get('transport') or 'SAVED_HTTP_RESPONSE_BYTES',manager_domain=r.get('manager_official_domain') or fund['domains'][0])
            host=(urlsplit(e['source_url']).hostname or '').lower();secondary=host=='eid.csrc.gov.cn'
            e['evidence_role']='EID_SECONDARY_CORROBORATION' if secondary else 'MANAGER_OFFICIAL_EVIDENCE'
            if not secondary:
                root=fund['domains'][0].removeprefix('www.')
                domains=m.get('approved_domains',[])+[root]
                assert any(host==x or host.endswith('.'+x) for x in domains),(code,host,domains)
            e['source_document_url_observed']=m.get('download_url_observed','')
            e['evidence_hash_role']='BROWSER_VISIBLE_EXCERPT_BYTES_NOT_HTTP_BODY' if any(x in str(e['capture_kind']) for x in ('DOM','EXCERPT')) else 'RAW_OFFICIAL_DOCUMENT_OR_RESPONSE_BYTES'
            evs.append(e);evidence.append(e)
        official=[e for e in evs if e['evidence_role']=='MANAGER_OFFICIAL_EVIDENCE']
        if not unresolved:assert official,(code,'CLOSED_WITHOUT_MANAGER_EVIDENCE')
        primary=official[0] if official else (evs[0] if evs else {})
        family=r.get('resolved_index_family','');identity=r.get('resolved_index_identity') or family
        tf=target_family(identity)
        if r['final_status']=='NON_TARGET_PROVEN':assert not tf,(code,'TARGET_CANNOT_BE_NON_TARGET')
        if r['final_status'].startswith('TARGET_'):
            assert tf in ('SP500','NASDAQ100'),(code,'TARGET_REQUIRES_PRECISE_IDENTITY')
            if r['final_status']!='TARGET_INDEX_BUT_NOT_OTC':assert r.get('channel_status')=='PROVEN_OTC_ACCESSIBLE',code
        row=dict(primary_code=code,legal_name_at_cutoff=r.get('legal_name_at_cutoff',''),final_legal_name=final_name,current_legal_name=current,current_name_if_different=r.get('current_name_if_different',''),fund_manager_name=manager,manager_name_in_cutoff_evidence=r.get('fund_manager_name',''),current_manager_name=r.get('current_manager_name',''),manager_mapping_basis='EID_MAPPING_AND_ROW_OFFICIAL_EVIDENCE',identity_time_basis=basis,eid_unresolved_reason=fund['reason'],manager_official_domain=r.get('manager_official_domain') or fund['domains'][0],manager_site_identity_found=bool(official),final_status=r['final_status'],resolved_index_identity=identity,resolved_index_family=family,target_etf_code=r.get('target_etf_code',''),target_etf_name=r.get('target_etf_name',''),channel_status=r.get('channel_status') or 'CHANNEL_STILL_UNKNOWN',decision_reason=r.get('decision_reason',''),cutoff_basis=r.get('cutoff_basis',''),source_document_type=primary.get('source_document_type',''),source_document_title=primary.get('source_document_title',''),source_url=primary.get('source_url',''),document_date=primary.get('document_date',''),effective_date=primary.get('effective_date',''),retrieved_at=primary.get('retrieved_at',''),sha256=primary.get('sha256',''),page_or_anchor=primary.get('page_or_anchor',''),primary_evidence_hash_role=primary.get('evidence_hash_role',''),secondary_sources=[e for e in evs if e is not primary],unresolved_reason=r.get('unresolved_reason',''),timeline=r.get('timeline',[]),lifecycle=r.get('lifecycle',r.get('current_lifecycle',{})),additional_decision_metadata={k:v for k,v in r.items() if k not in ('evidence','timeline') and k not in r.keys()&{'decision_reason','cutoff_basis'}})
        results.append(row)
        row['identity_effective_date']=r.get('identity_effective_date','')
        row['current_fact_effective_date']=r.get('effective_date','')
        row['channel_status_scope']='STRUCTURAL_CHANNEL_EVIDENCE_NOT_REAL_TIME_SUBSCRIPTION_AVAILABILITY'
        row['current_trading_status']=row['lifecycle'].get('current_trading_status','') if isinstance(row['lifecycle'],dict) else ''
        if 'old_manager_name_at_cutoff' in r:
            row['manager_name_in_cutoff_evidence']=r['old_manager_name_at_cutoff']
        matches=[m for m in logs if code in m.get('primary_codes',[])]
        routes.append(dict(primary_code=code,manager_group=fund['manager'],request_records=len(matches),attempted_urls=list(dict.fromkeys(m['source_url'] for m in matches)),navigation_records=[str(f.relative_to(ROOT)) for f in sorted(D.glob(P+'-navigation-[0-9]*.json')) if any(code==x.get('code') for b in read(f) for x in b.get('funds',[]))] if code else [],bounded_review=bounds.get(code),closure_reason=row['decision_reason']))
    counts=Counter(r['final_status'] for r in results);assert sum(counts.values())==283
    bs=read(D/(P+'-baseline-summary.json'));baseline=read(E/'baseline.json')
    assert sha(E/'baseline.json')==bs['baseline_binding']['sha256']
    full=baseline['rows'];assert len(full)==len({r['primary_code'] for r in full})==14170
    original_codes={r['primary_code'] for r in full};result_by={r['primary_code']:r for r in results}
    assert {r['primary_code'] for r in full if r['final_business_status']=='PENDING_MANAGER_REVIEW'}==set(input_codes)
    for f in full:
        code=f['primary_code']
        if code not in result_by:
            f.update(final_legal_name=f['legal_name_at_cutoff'],current_legal_name='',identity_time_basis='INHERITED_ACCEPTED_PRE_MANAGER_EVIDENCE_NO_CURRENT_REVALIDATION')
            continue
        r=result_by[code];is_sp=r['final_status'] in ('TARGET_SP500_OTC','TARGET_INDEX_BUT_NOT_OTC') and target_family(r['resolved_index_identity'])=='SP500';is_na=r['final_status'] in ('TARGET_NASDAQ100_OTC','TARGET_INDEX_BUT_NOT_OTC') and target_family(r['resolved_index_identity'])=='NASDAQ100'
        f.update(legal_name_at_cutoff=r['legal_name_at_cutoff'],final_legal_name=r['final_legal_name'],current_legal_name=r['current_legal_name'],identity_time_basis=r['identity_time_basis'],final_index_identity=r['resolved_index_identity'],final_business_status=r['final_status'],is_sp500=is_sp,is_nasdaq100=is_na,channel_status=r['channel_status'],is_otc_target=r['final_status'] in ('TARGET_SP500_OTC','TARGET_NASDAQ100_OTC'),target_etf_code=r['target_etf_code'],decision_source_stage='FUND_MANAGER_SITE_FINAL_CLOSURE',evidence_source=r['source_document_type'],evidence_url=r['source_url'],evidence_effective_date=r['effective_date'],evidence_hash=r['sha256'],evidence_hash_role=r['primary_evidence_hash_role'],final_unresolved_reason=r['unresolved_reason'],evidence_artifact_ref=P+'-evidence.csv#primary_code='+code,name_evidence_scope='FULL_LEGAL_NAME_WHERE_SUPPORTED_ELSE_EMPTY_HISTORICAL_UNKNOWN',fund_manager_name=r['fund_manager_name'])
        f.update(identity_effective_date=r['identity_effective_date'],current_fact_effective_date=r['current_fact_effective_date'],lifecycle=r['lifecycle'],current_trading_status=r['current_trading_status'],channel_status_scope=r['channel_status_scope'])
    assert {r['primary_code'] for r in full}==original_codes
    assert all(r['final_business_status'] in STATUSES for r in full)
    assert not any(r['is_sp500'] and r['is_nasdaq100'] for r in full)
    all_counts={k:sum(bool(r['is_sp500' if k=='SP500' else 'is_nasdaq100']) for r in full) for k in ('SP500','NASDAQ100')}
    otc_counts={k:sum(bool(r['is_otc_target']) and bool(r['is_sp500' if k=='SP500' else 'is_nasdaq100']) for r in full) for k in all_counts}
    fc=Counter(r['final_business_status'] for r in full);unresolved=fc['OFFICIAL_PUBLIC_DATA_UNRESOLVED']
    assert bs['control_stats']['known39']['false_non_target']==bs['control_stats']['known159']['false_targets']==0
    assert all(target_family(r['observed_index'])==r['expected_index'] for r in bs['control_rows'] if r['control']=='KNOWN39')
    assert all(not target_family(r.get('observed_index','')) for r in bs['control_rows'] if r['control']=='KNOWN159')
    fields=list(results[0]);write_csv(D/(P+'-results.csv'),results,fields)
    for label,pred in [('targets',lambda r:r['final_status'].startswith('TARGET_')),('non-targets',lambda r:r['final_status']=='NON_TARGET_PROVEN'),('unresolved',lambda r:r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED')]:write_csv(D/(P+'-'+label+'.csv'),[r for r in results if pred(r)],fields)
    write_csv(D/(P+'-evidence.csv'),evidence)
    write_csv(D/(U+'.csv'),full)
    dump(D/(P+'-route-audit.json'),routes)
    spec=importlib.util.spec_from_file_location('capture',D/(P+'-collector.py'));capture=importlib.util.module_from_spec(spec);spec.loader.exec_module(capture)
    audited=[]
    for m0 in logs:
        m=dict(m0);out=m.get('outcome','')
        if out=='SUCCESS' and m.get('raw_path') and not m.get('transport','').startswith(('NORMAL_BROWSER','BROWSER_')):out=capture.response_outcome(m.get('HTTP_status'),Path(m['raw_path']).read_bytes(),m.get('content_type',''))
        m['validated_response_outcome']=out;audited.append(m)
    (D/(P+'-request-manifest.jsonl')).write_text(''.join(json.dumps(m,ensure_ascii=False,separators=(',',':'))+'\n' for m in audited),encoding='utf-8',newline='\n')
    groups=defaultdict(list)
    for r in results:groups[nav_by[r['primary_code']]['manager']].append(r)
    managers=[dict(manager_group=k,manager_legal_names=sorted({r['fund_manager_name'] for r in rs}),fund_count=len(rs),official_domain=sorted({r['manager_official_domain'] for r in rs}),resolved_count=sum(r['final_status']!='OFFICIAL_PUBLIC_DATA_UNRESOLVED' for r in rs),unresolved_count=sum(r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED' for r in rs)) for k,rs in sorted(groups.items())]
    assert len(managers)==71 and sum(m['fund_count'] for m in managers)==283
    write_csv(D/(P+'-manager-summary.csv'),managers)
    core_names=[P+'-results.csv',P+'-targets.csv',P+'-non-targets.csv',P+'-unresolved.csv',P+'-evidence.csv',P+'-manager-summary.csv',P+'-request-manifest.jsonl',P+'-route-audit.json',U+'.csv']
    bindings={name:sha(D/name) for name in core_names}
    review_path=D/(P+'-accuracy-review.json');review=read(review_path) if review_path.exists() else {}
    approved=review.get('result')=='PASS' and review.get('reviewed_artifact_sha256')==bindings
    if seal:assert approved,'Fresh independent PASS must bind the exact final core artifacts.'
    outcomes=Counter(m['validated_response_outcome'] for m in audited)
    req=dict(TOTAL=len(audited),SUCCESS=outcomes['SUCCESS'],FAILURES=sum(v for k,v in outcomes.items() if k not in ('SUCCESS','REDIRECT')),REDIRECTS=outcomes['REDIRECT'],RETRIES=sum(int(m.get('retry_count',0) or 0)>0 for m in audited),browser_capture_records=sum(bool(m.get('transport')) for m in audited),outcome_counts=dict(outcomes),count_scope='Manifest capture/request events; browser HTTP subrequests and search engine requests are not exposed and are not invented.')
    summary=dict(result='FUND_MANAGER_SITE_FINAL_CLOSURE_COMPLETE' if seal else 'CANDIDATE_READY_FOR_FRESH_INDEPENDENT_REVIEW',generated_at=now,source_main_sha=MAIN,eid_pass_sha=EID,temporal_policy=POLICY,input_rows=283,input_unique_codes=283,input_working_tree_bytes_sha256=sha(input_path),input_immutable_git_blob_sha256=hashlib.sha256(blob).hexdigest(),input_newline_normalized_equal=True,unique_managers=71,input_reason_counts=dict(Counter(f['reason'] for f in nav)),manager_site_results={s:counts[s] for s in STATUSES},final_unresolved_reason_counts=dict(Counter(r['unresolved_reason'] for r in results if r['unresolved_reason'])),index_identity_targets_all_channels=all_counts,final_otc_targets=otc_counts,final_universe=dict(rows=14170,unique_codes=14170,non_target=fc['NON_TARGET_PROVEN'],target_index_all_channels=sum(all_counts.values()),otc_target=sum(otc_counts.values()),unresolved=unresolved,status_counts=dict(fc)),conservation=dict(manager_rows=283,manager_unique=283,full_rows=14170,full_unique=14170,duplicates=0,missing=0,extra=0),known39_false_non_target=0,known159_false_target=0,control_evidence=bs['control_stats'],control_scope='Frozen legal-evidence parser re-run by baseline.py plus shared precise-identity boundary guard; no 39 new downloads asserted.',requests=req,independent_accuracy_review='PASS' if approved else 'PENDING',fund_universe_status='FINAL_WITH_BOUNDED_OFFICIAL_PUBLIC_DATA_UNRESOLVED' if unresolved else 'CLOSED_WITHIN_FIXED_UNIVERSE_AND_OBTAINABLE_OFFICIAL_PUBLIC_DATA',freeze_state='PUBLIC_DATA_CANDIDATE_REVIEW_PASSED_OWNER_FREEZE_PENDING' if seal else 'NOT_FROZEN_REVIEW_PENDING',reviewed_artifact_sha256=bindings,evidence_storage=str(E),checked_unique_raw_files=len(checked_raw),inherited_evidence_limit='前序接受的12257条排除等沿用不可变阶段来源；其中无raw文档的行明确hash_role为接受artifact哈希，不伪装raw，不补造官网URL或完整法定名称。',push='NOT_PERFORMED',branch='fund-manager-site-final-closure-20261017',blockers=[] if approved else ['FRESH_INDEPENDENT_REVIEW_PENDING'])
    summary['bounded_unresolved_codes']=sorted(r['primary_code'] for r in results if r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED')
    summary['next_action']='RETURN_TO_OWNER_FOR_BOUNDED_UNRESOLVED_REVIEW' if unresolved else 'RETURN_TO_OWNER_FOR_FINAL_FUND_DATA_FREEZE'
    summary['channel_status_scope']='Structural channel evidence; not a real-time subscription/suspension check. Proven liquidation lifecycle is separately recorded.'
    summary['material_evidence_limitations']=['三份华泰柏瑞官网PDF缺正常EOF，必要物理页1–2已恢复核读，独立审查需重新提取相同页；原始字节及异常说明保留。','浏览器可见DOM/AX节选透明标记为节选字节，不能代表HTTP原始响应；HTTP状态不可得时留空。','旧法律名或当前更名生效日未获证明者留空；不将成立日、文件目录日、经理任职日或基准调整日冒充身份变更日。']
    dump(D/(P+'.json'),summary)
    universe_meta={k:summary[k] for k in ('result','generated_at','source_main_sha','eid_pass_sha','temporal_policy','final_universe','conservation','index_identity_targets_all_channels','final_otc_targets','fund_universe_status','freeze_state','inherited_evidence_limit','reviewed_artifact_sha256')};dump(D/(U+'.json'),universe_meta)
    body='# 基金管理人官网最终补证\n\n'+POLICY['scope_note']+'\n\n```json\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n```\n\n逐码资料见 results/evidence/unresolved 表；原始文件保存在 '+str(E)+'，由 manifest 的 SHA256 与页码定位复核。浏览器DOM节选明确标为节选，HTTP状态未知保留空值。来源无信息、技术失败不构成排除证据。\n\n最终终态以 results.csv 和全集CSV为准；decisions/needs/bounded-a/c 是分组中间工作稿，不另设最终状态。五只未决由根代理 bounded-review 的有限路径复核保留；早期 independent-review-working 不是最终审查，最终审查见 accuracy-review。\n'
    (D/(P+'.md')).write_text(body,encoding='utf-8',newline='\n')
    (D/(U+'.md')).write_text('# 固定14,170主代码公开数据版本\n\n'+POLICY['scope_note']+'\n\n```json\n'+json.dumps(universe_meta,ensure_ascii=False,indent=2)+'\n```\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:summary[k] for k in ('result','manager_site_results','final_universe','independent_accuracy_review')},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');a=p.parse_args();main(a.seal)
