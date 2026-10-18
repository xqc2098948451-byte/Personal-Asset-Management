"""Read-only historical transport diagnostic. Standard library; network audit guard."""
import collections, csv, hashlib, importlib.util, json, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent;ROOT=D.parent.parent;P='FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018'
R3='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018';R2='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017';B='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
R3_SHA='f9528b1909f5771b1e3a529dc217c7b5a53b1ac7';MAIN='f8755c497314995171a86ea1c009ebcef819b83c';BRANCH='fund-direct-sales-access-failure-offline-diagnostic-20261018'
sp=importlib.util.spec_from_file_location('offline_failure_classifier',D/(P+'-classifier.py'));cl=importlib.util.module_from_spec(sp);sp.loader.exec_module(cl)
NETWORK_EVENTS=[]
def network_guard(event,args):
    if event.startswith('socket.') or event in ['http.client.connect','urllib.Request']:
        NETWORK_EVENTS.append(event);raise RuntimeError('NETWORK_FORBIDDEN_BY_OFFLINE_WORK_UNIT: '+event)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def write(n,v):(D/n).write_bytes((json.dumps(v,ensure_ascii=False,indent=2)+'\n').replace('\n','\r\n').encode('utf8'))
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def csvrows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def csvwrite(n,rr):
    fields=list(dict.fromkeys(k for r in rr for k in r))
    with (D/n).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields);w.writeheader()
        for r in rr:w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def git(*args):
    assert args[0] in ['rev-parse','cat-file','show','diff','status','ls-files','merge-base','branch']
    return subprocess.check_output(['git',*args],cwd=ROOT)
def phase(n):
    if 'r1-reference' in n:return 'SHARE_VECTOR_R1_RETAINED'
    if R3 in n:return 'PHASE_B_R3'
    if R2 in n:return 'PHASE_B_R2'
    if B in n:return 'PHASE_B_INITIAL'
    return Path(n).name.removesuffix('-request-manifest.jsonl')
def values(x,*names):
    for n in names:
        if x.get(n) is not None:return x[n]
    return None
def read_sources():
    inputs={};parsed=[];audits=[]
    sources=sorted(D.glob('*request-manifest*.jsonl'))+[D/'evidence/FUND-CURRENT-SHARE-VECTOR-R2-20261017/r1-reference/request-manifest.jsonl']
    def pin(p,role):
        n=p.relative_to(D).as_posix();inputs[n]=dict(sha256=sha(p),bytes=p.stat().st_size,role=role);return n
    for p in sources:
        name=pin(p,'HISTORICAL_REQUEST_MANIFEST');pairs={};plain=[];count=0
        # JSONL boundaries are literal LF. str.splitlines() would incorrectly split
        # valid U+0085 and other Unicode characters inside old decoded title strings.
        for line_no,line in enumerate(p.read_text('utf-8-sig').split('\n'),1):
            if not line.strip():continue
            x=json.loads(line);count+=1;source=dict(artifact=name,line=line_no,event=x.get('event','RECORD'))
            if x.get('event') and x.get('attempt_id'):
                pair=pairs.setdefault(x['attempt_id'],dict(record={},sources=[]));pair['record'].update(x);pair['sources'].append(source)
            else:plain.append(dict(record=x,sources=[source]))
        for pair in pairs.values():
            if any(x['event']=='REQUEST_STARTED' for x in pair['sources']):plain.append(pair)
        for item in plain:item['phase']=phase(name);parsed.append(item)
        audits.append(dict(artifact=name,jsonl_records=count,distinct_attempt_records=len(plain),event_pairing_used=bool(pairs),json_parse_errors=0))
    required=[R3+x for x in ['-results.csv','-unresolved.csv','-evidence.csv','-manager-gap-closure.csv','.json','-sha256.json','-path-audit.json','-cache-index.json']]
    for prefix in [B,R2]:required += [prefix+x for x in ['-evidence.csv','-manager-summary.csv','-unresolved.csv','.json']]
    for prefix in [B,R2,R3]:required.append(prefix+'-capture.py')
    for n in required:
        p=D/n;pin(p,'REQUIRED_UPSTREAM_CONTEXT_OR_CAPTURE_SOURCE')
        if n.endswith('.csv'):csvrows(n)
        elif n.endswith('.json'):read(n)
        else:p.read_text('utf8')
    return parsed,inputs,audits

def main():
    sys.addaudithook(network_guard)
    assert git('cat-file','-t',R3_SHA).decode().strip()=='commit'
    assert git('merge-base',R3_SHA,'HEAD').decode().strip()==R3_SHA
    assert git('branch','--show-current').decode().strip()==BRANCH
    origin=git('rev-parse','origin/main').decode().strip()
    result_rows=csvrows(R3+'-results.csv');targets=[r for r in result_rows if r['eligibility']=='UNRESOLVED' and r['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED']
    assert len(targets)==len({r['share_code'] for r in targets})==24,'BLOCKED_BY_ACCESS_EXHAUSTED_SET_MISMATCH'
    assert collections.Counter(r['eligibility'] for r in result_rows)==dict(CURRENTLY_AVAILABLE=20,TEMPORARY_CURRENT_EXCLUSION=28,INELIGIBLE=2,UNRESOLVED=29)
    pinned=read(R3+'-sha256.json')
    assert git('show',R3_SHA+':docs/work-units/'+R3+'-sha256.json')==(D/(R3+'-sha256.json')).read_bytes()
    for n,h in pinned['files'].items():assert sha(D/n)==h,(n,'R3 input changed')
    source01=ROOT/'backend/pam/market/data/source01-v1.json'
    assert sha(source01)==read(R3+'.json')['source01_join']['sha256']
    assert not git('diff','--name-only',R3_SHA,'--','backend/pam/market/data/source01-v1.json').strip()
    raw_records,inputs,source_audit=read_sources();bycode={r['share_code']:r for r in targets};managers=sorted({r['manager_name'] for r in targets});parents={r['parent_code'] for r in targets}
    domains={'gffunds.com.cn':'广发基金管理有限公司','efunds.com.cn':'易方达基金管理有限公司','thfund.com.cn':'天弘基金管理有限公司','tianhongjijin.com.cn':'天弘基金管理有限公司','huatai-pb.com':'华泰柏瑞基金管理有限公司','byfunds.com':'宝盈基金管理有限公司'}
    raw_by_sha={}
    for p in sorted((D/'evidence').rglob('*.body')):raw_by_sha.setdefault(p.stem,p)
    raw_used={};raw_cache={};unique={};excluded=collections.Counter()
    managerwide_paths={'/','/funds','/funds/','/fundlist','/notice_list','/thfund/funds/api/0/0'}
    for entry in raw_records:
        x=entry['record'];url=values(x,'URL','url','source_url') or '';host=(urlsplit(url).hostname or '').lower()
        own=next((m for h,m in domains.items() if host==h or host.endswith('.'+h)),None)
        declared=values(x,'share_codes_covered','target_share_codes') or []
        pp=values(x,'parents','primary_codes') or ([x['primary_code']] if x.get('primary_code') else [])
        if isinstance(pp,str):pp=[pp]
        if isinstance(declared,str):declared=[declared]
        coverage=set(declared)&set(bycode)
        coverage.update(r['share_code'] for r in targets if r['parent_code'] in pp)
        scope_basis='SAVED_EXACT_TARGET_OR_PARENT_METADATA'
        if not coverage and own and urlsplit(url).path in managerwide_paths:
            coverage={r['share_code'] for r in targets if r['manager_name']==own};scope_basis='SHARED_MANAGER_PUBLIC_SOURCE_ACCESS'
        if not coverage:
            url_codes=set(re.findall(r'(?<!\d)\d{6}(?!\d)',url))
            # A URL code only establishes transport relevance, never sibling business eligibility.
            if own:coverage={r['share_code'] for r in targets if r['manager_name']==own and (r['share_code'] in url_codes or r['parent_code'] in url_codes)}
            if coverage:scope_basis='URL_EXACT_CODE_OR_PARENT_TRANSPORT_RELEVANCE_ONLY'
        if not coverage and not own:excluded[entry['phase']]+=1;continue
        scope='TARGET_SHARE_OR_MANAGER_PATH' if coverage else 'SAME_HOST_TRANSPORT_COUNTEREVIDENCE_ONLY'
        affected_managers=sorted({bycode[z]['manager_name'] for z in coverage}) if coverage else [own]
        started=values(x,'started_at','request_started_at','request_start','retrieved_at')
        finished=values(x,'finished_at','request_finished_at','request_end','retrieved_at')
        request_id=values(x,'request_id','attempt_id') or 'SITE_LINE_'+str(entry['sources'][0]['line'])
        method=values(x,'method','http_method') or 'UNKNOWN_NOT_RECORDED'
        key=(url,started,json.dumps(x.get('form'),sort_keys=True))
        if key in unique:
            old=unique[key];old['source_records']+=entry['sources'];old['phases_referenced']=sorted(set(old['phases_referenced']+[entry['phase']]));continue
        status=values(x,'HTTP_status','http_status','status');status=int(status) if str(status).isdigit() else None
        err='\n'.join(str(x[k]) for k in ['error','error_message','exception','error_detail'] if x.get(k))
        digest=values(x,'body_sha256','body_hash','content_hash','sha256','partial_body_hash')
        original_path=values(x,'raw_path','partial_raw_path');actual=None
        if original_path:
            candidate=Path(original_path)
            if not candidate.is_absolute():candidate=D/candidate
            try:inside=candidate.resolve().is_relative_to(ROOT.resolve())
            except OSError:inside=False
            if inside and candidate.is_file():actual=candidate
        if actual is None and digest in raw_by_sha:actual=raw_by_sha[digest]
        body=b''
        if actual:
            n=actual.relative_to(D).as_posix()
            if n not in raw_cache:
                raw_cache[n]=actual.read_bytes();raw_used[n]=hashlib.sha256(raw_cache[n]).hexdigest()
            body=raw_cache[n]
            if digest:assert raw_used[n]==digest,(request_id,'raw hash mismatch')
            else:digest=raw_used[n]
        redirects=values(x,'redirects','redirect')
        redirect_count=len(redirects) if isinstance(redirects,list) else int(bool(redirects or x.get('redirect_location') or x.get('location')))
        headers=x.get('response_headers') or {}
        row=dict(phase=entry['phase'],phases_referenced=[entry['phase']],request_id=request_id,diagnostic_request_key=hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest(),manager_name=' | '.join(affected_managers),share_codes_covered=sorted(coverage),declared_share_codes=declared,declared_parent_codes=pp,coverage_basis=scope_basis,diagnostic_scope=scope,host=host,url=url,method=method,started_at=started,finished_at=finished,http_status=status,raw_error_text=err,error_type=x.get('error_type',''),response_body_present=bool(actual),response_body_declared_in_metadata=bool(digest or (x.get('bytes') or 0)>0),response_body_sha256=digest,body_hash_verified=bool(actual),raw_path_used=actual.relative_to(D).as_posix() if actual else '',original_saved_raw_path=original_path,bytes=x.get('bytes'),complete_response=values(x,'complete_response','complete'),redirect_count=redirect_count,retry_count=values(x,'retry_count','retry') or 0,allow_header=next((v for k,v in headers.items() if k.lower()=='allow'),'NOT_RECORDED'),redirect_target=values(x,'redirect_location','location'),logged_dns_addresses=values(x,'public_dns_ips','dns_addresses') or [],response_headers={k:v for k,v in headers.items() if k.lower() not in ['set-cookie','authorization','cookie']},source_artifact=entry['sources'][0]['artifact'],source_records=entry['sources'],original_outcome=values(x,'validated_response_outcome','outcome'),original_role=values(x,'role','kind','purpose'))
        row.update(cl.classify(row,body));unique[key]=row
    requests=sorted(unique.values(),key=lambda r:(r['started_at'] or '',r['url'],r['request_id']))
    # Only same hosts actually used for the24-share scope supply contextual counterevidence.
    core_hosts={r['host'] for r in requests if r['diagnostic_scope']=='TARGET_SHARE_OR_MANAGER_PATH'}
    requests=[r for r in requests if r['diagnostic_scope']=='TARGET_SHARE_OR_MANAGER_PATH' or r['host'] in core_hosts]
    core=[r for r in requests if r['diagnostic_scope']=='TARGET_SHARE_OR_MANAGER_PATH'];context=[r for r in requests if r['diagnostic_scope']!='TARGET_SHARE_OR_MANAGER_PATH']
    shares=[]
    for t in targets:
        rr=[r for r in core if t['share_code'] in r['share_codes_covered']];failed=[r for r in rr if r['normalized_failure_class']!='SUCCESS_HTTP'];fc=collections.Counter(r['normalized_failure_class'] for r in failed);dns=any(r['dns_failure'] for r in rr)
        shares.append(dict(share_code=t['share_code'],parent_code=t['parent_code'],manager_name=t['manager_name'],eligibility='UNRESOLVED',upstream_primary_unresolved_reason=t['primary_unresolved_reason'],PRIMARY_ACCESS_BLOCKER=cl.share_blocker(rr),all_observed_failure_classes=sorted(fc),failure_class_counts=dict(sorted(fc.items())),historical_requests=len(rr),dns_failure_observed=dns,dns_as_only_observed_failure=dns and set(fc)=={'DNS_RESOLUTION_FAILURE'},mixed_failures_including_dns=dns and set(fc)!={'DNS_RESOLUTION_FAILURE'},dns_address_preflight_rejections=sum(r['dns_address_preflight_rejected'] for r in rr),explicit_waf_indicators=sum(r['waf_indicator']=='EXPLICIT' for r in rr),request_keys=[r['diagnostic_request_key'] for r in rr],request_ids=[r['request_id'] for r in rr],diagnostic_confidence='HIGH' if all(r['diagnostic_confidence']=='HIGH' for r in failed) else 'MEDIUM',final_business_gap='No complete current exact-share manager-own direct ordinary-subscription fact established; transport success is not business closure.'))
    hosts=[]
    for host in sorted(core_hosts):
        rr=[r for r in requests if r['host']==host];dh=sum(r['dns_failure'] for r in rr);http=sum(r['any_http_response'] for r in rr);good=sum(r['normalized_failure_class']=='SUCCESS_HTTP' for r in rr)
        pattern='NO_DNS_RESOLUTION_FAILURE_OBSERVED' if not dh else 'INTERMITTENT_DNS_FAILURE_OBSERVED' if http or any(r['dns_resolution_completed'] for r in rr) else 'DNS_FAILURE_CONSISTENT_IN_OBSERVED_LOGS'
        hosts.append(dict(manager_name=' | '.join(sorted({r['manager_name'] for r in rr})),host=host,total_requests=len(rr),core_requests=sum(r['diagnostic_scope']=='TARGET_SHARE_OR_MANAGER_PATH' for r in rr),same_host_counterevidence_requests=sum(r['diagnostic_scope']!='TARGET_SHARE_OR_MANAGER_PATH' for r in rr),success_requests=good,failed_requests=len(rr)-good,dns_failures=dh,tcp_failures=sum(r['tcp_connect_failure'] for r in rr),tls_failures=sum(r['tls_failure'] for r in rr),http_403=sum(r['http_status']==403 for r in rr),http_405=sum(r['http_status']==405 for r in rr),http_429=sum(r['http_status']==429 for r in rr),http_5xx=sum(isinstance(r['http_status'],int) and r['http_status']>=500 for r in rr),timeouts=sum(r['timeout_type']!='NONE' for r in rr),explicit_waf_indicators=sum(r['waf_indicator']=='EXPLICIT' for r in rr),dns_address_preflight_rejections=sum(r['dns_address_preflight_rejected'] for r in rr),first_observed_at=min(r['started_at'] for r in rr if r['started_at']),last_observed_at=max(r['finished_at'] or r['started_at'] for r in rr if r['started_at']),has_any_successful_http_response=good>0,any_http_response_requests=http,other_http_response_requests=sum(r['any_http_response'] and r['normalized_failure_class']!='SUCCESS_HTTP' for r in rr),tls_or_connect_requests=sum(r['tls_failure'] or r['tcp_connect_failure'] or r['timeout_type']=='CONNECT_TIMEOUT' for r in rr),HOST_RESOLUTION_WAS_SUCCESSFUL_AT_LEAST_ONCE=http>0,DNS_ANSWER_RETURNED_AT_LEAST_ONCE=any(bool(r['logged_dns_addresses']) for r in rr),dns_observation_pattern=pattern,persistent_dns_supported='NO',dns_persistence_note='Finite saved logs cannot establish a persistent/local resolver configuration fault. HTTP or returned IPs demonstrate resolution occurred for those attempts.'))
    manager_rows=[]
    for m in managers:
        ss=[s for s in shares if s['manager_name']==m];codes={s['share_code'] for s in ss};rr=[r for r in core if codes&set(r['share_codes_covered'])];cc=[r for r in context if r['manager_name']==m];fc=collections.Counter(r['normalized_failure_class'] for r in rr)
        good=[r for r in rr if r['normalized_failure_class']=='SUCCESS_HTTP'];bad=[r for r in rr if r['normalized_failure_class']!='SUCCESS_HTTP']
        manager_rows.append(dict(manager_name=m,affected_share_count=len(ss),share_codes=sorted(codes),hosts_attempted=sorted({r['host'] for r in rr}),official_paths_attempted=sorted({r['url'] for r in rr}),successful_paths=sorted({r['url'] for r in good}),failed_paths=sorted({r['url'] for r in bad}),failure_class_counts={k:v for k,v in sorted(fc.items()) if k!='SUCCESS_HTTP'},core_request_class_counts=dict(sorted(fc.items())),historical_core_requests=len(rr),same_host_counterevidence_requests=len(cc),dominant_pattern=' | '.join(sorted({s['PRIMARY_ACCESS_BLOCKER'] for s in ss})),dns_involved='YES' if any(r['dns_failure'] for r in rr) else 'NO',dns_address_policy_involved='YES' if any(r['dns_address_preflight_rejected'] for r in rr) else 'NO',persistent_dns_supported='NO',explicit_waf_supported='YES' if any(r['waf_indicator']=='EXPLICIT' for r in rr) else 'NO',diagnostic_confidence='HIGH' if all(r['diagnostic_confidence']=='HIGH' for r in bad) else 'MEDIUM',remaining_scope='Access/field-binding gap retained; accessible documents/catalogs do not imply current direct purchase availability.'))
    counts={k:sum(r['normalized_failure_class']==k for r in requests) for k in cl.CLASSES};corecounts={k:sum(r['normalized_failure_class']==k for r in core) for k in cl.CLASSES}
    touched=sum(s['dns_failure_observed'] for s in shares);only=sum(s['dns_as_only_observed_failure'] for s in shares);mixed=sum(s['mixed_failures_including_dns'] for s in shares);no=24-touched
    dns_summary=dict(REQUESTS_WITH_DNS_FAILURE=counts['DNS_RESOLUTION_FAILURE'],UNIQUE_HOSTS_WITH_DNS_FAILURE=len({r['host'] for r in requests if r['dns_failure']}),ACCESS_EXHAUSTED_SHARES_TOUCHED_BY_DNS_FAILURE=touched,ACCESS_EXHAUSTED_SHARES_WITH_DNS_AS_ONLY_OBSERVED_FAILURE=only,ACCESS_EXHAUSTED_SHARES_WITH_MIXED_FAILURES_INCLUDING_DNS=mixed,ACCESS_EXHAUSTED_SHARES_WITH_NO_DNS_FAILURE_OBSERVED=no,LOCAL_DNS_CONFIGURATION_PROBLEM='NOT_PROVEN',DNS_ADDRESS_PREFLIGHT_REJECTED_REQUESTS=sum(r['dns_address_preflight_rejected'] for r in requests),SHARES_TOUCHED_BY_ADDRESS_PREFLIGHT_REJECTION=sum(s['dns_address_preflight_rejections']>0 for s in shares))
    bottom='DOES_NOT_SUPPORT_DNS_AS_PRIMARY_CAUSE' if not touched else 'SUPPORTS_DNS_AS_PRIMARY_CAUSE' if only>12 else 'DNS_IS_ONE_OF_MULTIPLE_CAUSES'
    review=read(P+'-accuracy-review.json') if (D/(P+'-accuracy-review.json')).exists() else {'status':'PENDING_FRESH_REVIEW'}
    artifacts=[P+x for x in ['.md','.json','-requests.csv','-shares.csv','-hosts.csv','-managers.csv','-source-manifest.json','-accuracy-review.json','-accuracy-review.md','-sha256.json']]
    summary=dict(RESULT='FUND_DIRECT_SALES_ACCESS_FAILURE_OFFLINE_DIAGNOSTIC_COMPLETE' if review['status']=='PASS' else 'DIAGNOSTIC_BUILT_PENDING_FRESH_REVIEW',SOURCE_R3_SHA=R3_SHA,CURRENT_MAIN_SHA=origin,CURRENT_MAIN_SHA_OBSERVATION='LOCAL_ORIGIN_MAIN_REF_ONLY_NOT_FETCHED',EXPECTED_MAIN_SHA=MAIN,LOCAL_MAIN_REF_MATCHES_EXPECTED=origin==MAIN,NEW_NETWORK_REQUESTS=0,ACCESS_EXHAUSTED_SHARES=24,ACCESS_EXHAUSTED_MANAGERS=len(managers),TOTAL_HISTORICAL_REQUESTS_ANALYZED=len(requests),TARGET_SCOPE_REQUESTS=len(core),SAME_HOST_TRANSPORT_COUNTEREVIDENCE_REQUESTS=len(context),NORMAL_HTTP_REDIRECT_RESPONSES=sum(isinstance(r['http_status'],int) and 300<=r['http_status']<400 for r in requests),RAW_RESPONSE_BODIES_VERIFIED=sum(r['body_hash_verified'] for r in requests),REQUEST_DIAGNOSTICS=counts,TARGET_SCOPE_REQUEST_DIAGNOSTICS=corecounts,DNS_SUMMARY=dns_summary,EXPLICIT_WAF_INDICATOR_REQUESTS=sum(r['waf_indicator']=='EXPLICIT' for r in requests),PRIMARY_SHARE_BLOCKERS={k:sum(s['PRIMARY_ACCESS_BLOCKER']==k for s in shares) for k in cl.BLOCKERS},MANAGER_SUMMARY=manager_rows,BOTTOM_LINE=bottom,BUSINESS_STATUS_CHANGED='NO',SOURCE02_STATUS_CHANGED='NO',SOURCE02_STATUS='NOT_PASS',SOURCE02_BUSINESS_UNIVERSE_STATUS='PARTIAL',INDEPENDENT_ACCURACY_REVIEW=review['status'],BRANCH=BRANCH,PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',ARTIFACTS=artifacts)
    csvwrite(P+'-requests.csv',requests);csvwrite(P+'-shares.csv',shares);csvwrite(P+'-hosts.csv',hosts);csvwrite(P+'-managers.csv',manager_rows)
    write(P+'-source-manifest.json',dict(source_r3_sha=R3_SHA,files=inputs,raw_files_read_sha256=raw_used,request_source_coverage=source_audit,excluded_out_of_scope_attempts_by_phase=dict(sorted(excluded.items())),upstream_r3_all_55_manifest_files_unchanged=True,source01_sha256=sha(source01),schema_mapping=dict(requested_reason_column='unresolved_reason',actual_enum_column='primary_unresolved_reason',requested_literal_column_matches=sum(r['unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED' for r in result_rows),actual_semantic_target_count=24,upstream_modified=False),network_policy=dict(git_fetch_not_executed=True,reason='Later strict NEW_NETWORK_REQUESTS=0 rule overrides opening fetch instruction.',origin_main_ref=origin,remote_ref_refreshed=False,network_audit_events=NETWORK_EVENTS),dedup_policy='Started/completed event rows form one attempt. Same URL/start/form across source manifests is counted once with all source row references. Different historical attempts remain distinct.',scope_policy='Target/manager-wide paths determine share blockers. Other products on the same host provide transport resolution counterevidence only; their business facts are not analyzed or borrowed.',classification_policy=dict(NON_PUBLIC_DNS='UNKNOWN_FAILURE + NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION; addresses were returned, so not a resolver failure; enum lacks a policy-preflight category',HTTP_403_405='Keep HTTP class even when independent explicit WAF indicator exists',HTTP_2XX_3XX='SUCCESS_HTTP indicates response/normal redirect only; does not prove usable current business content',TIMEOUT_UNSPECIFIED='Required extension under instruction section12; no stage guessed'),r3_business_results_canonical_sha256=canonical(read(R3+'.json')['results'])))
    write(P+'.json',dict(summary=summary,requests=requests,shares=shares,hosts=hosts,managers=manager_rows,limits=['No resolver, connection, TLS or HTTP operation was performed in this work unit.','A failed client global-address preflight does not identify which machine, resolver, network or publisher caused that answer.','Saved metadata with unavailable raw bodies cannot establish an explicit WAF body indicator; absence of indicators is NOT_PROVEN, not proof of no WAF.','Historical successful responses on unrelated products are used only for same-host transport counterevidence.','No HTTP method variation or endpoint experiment was made.']))
    intro=f'24条访问耗尽share中，DNS失败涉及{touched}条；其中仅观察到DNS失败的有{only}条；DNS与其他错误混合的有{mixed}条；没有观察到DNS失败的有{no}条。\n\n因此现有证据：'+('不支持' if bottom=='DOES_NOT_SUPPORT_DNS_AS_PRIMARY_CAUSE' else '支持' if bottom=='SUPPORTS_DNS_AS_PRIMARY_CAUSE' else '不支持单一归因于')+'“24条主要是DNS问题”这一判断。\n\n'
    report=intro+f'分析{len(requests)}次已有请求：目标/管理人共用路径{len(core)}次，同host历史传输反证{len(context)}次。HTTP403 {counts["HTTP_403"]}次，405 {counts["HTTP_405"]}次，TLS {counts["TLS_HANDSHAKE_OR_CERT_FAILURE"]}次，timeout {sum(counts[x] for x in counts if "TIMEOUT" in x)}次，独立显式WAF指标{summary["EXPLICIT_WAF_INDICATOR_REQUESTS"]}次（可与403/405重叠，不能相加）。其他分类见下表。\n\n'
    report+=f'核心区别：{dns_summary["DNS_ADDRESS_PREFLIGHT_REJECTED_REQUESTS"]}次NON_PUBLIC_DNS属于地址预检拒绝，涉及{dns_summary["SHARES_TOUCHED_BY_ADDRESS_PREFLIGHT_REJECTION"]}条份额。日志已保存返回的IP；采集器因is_global检查失败而在HTTP前中止。它不是getaddrinfo解析失败，不能据此断言本机DNS配置错误。按用户有限枚举记UNKNOWN_FAILURE，并以独立subtype准确保留已知的预检阶段；不把这个标签解释成全部日志不足。\n\n'
    report+='| 请求分类 | 数量 |\n|---|---:|\n'+''.join(f'| {k} | {v} |\n' for k,v in counts.items())+'\n'
    report+='| 管理人 | 份额数 | 主阻断模式 | DNS失败 | 地址预检 | 显式WAF |\n|---|---:|---|---|---|---|\n'+''.join(f'| {m["manager_name"]} | {m["affected_share_count"]} | {m["dominant_pattern"]} | {m["dns_involved"]} | {m["dns_address_policy_involved"]} | {m["explicit_waf_supported"]} |\n' for m in manager_rows)+'\n'
    report+='主因统计与单次失败分开。混合错误保留全部类别；普通HTTP返回、法规PDF、静态产品HTML或跳转均不等于当前精确份额申购状态可闭合。仅地址预检失败同时有官方HTTP内容、但当前状态字段不可用的情形，主类记OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE，另保留预检subtype。\n\n'
    report+='本地origin/main='+origin+'，仅为未联网刷新的本地引用。为遵守严格禁网，没有执行附件开头互相冲突的git fetch。枚举筛选使用R3真实字段primary_unresolved_reason；unresolved_reason仅为解释文本，源文件未改。JSONL用实际LF分行，避免旧标题中的Unicode U+0085被splitlines误拆。\n\n'
    report+='精确24条、逐请求原始错误/HTTP/Allow/header或body指标/来源行、host跨轮反证、全部输入hash见配套CSV、JSON和source-manifest。SOURCE02仍PARTIAL/NOT_PASS，79行状态仍20/28/2/29。\n\n'+json.dumps({k:v for k,v in summary.items() if k not in ['MANAGER_SUMMARY','ARTIFACTS']},ensure_ascii=False,indent=2)+'\n\n'
    report+='本Work Unit仅对已保存的历史请求、错误日志及raw evidence进行离线诊断，没有新增任何网络请求，也没有改变24条份额的业务状态。DNS只有在底层错误明确显示解析失败时才被计为DNS问题；403、405、TLS、timeout和WAF均独立分类。\n'
    (D/(P+'.md')).write_bytes(report.replace('\n','\r\n').encode('utf8'))
    assert not NETWORK_EVENTS
    print(json.dumps({k:summary[k] for k in ['RESULT','TOTAL_HISTORICAL_REQUESTS_ANALYZED','TARGET_SCOPE_REQUESTS','SAME_HOST_TRANSPORT_COUNTEREVIDENCE_REQUESTS','REQUEST_DIAGNOSTICS','DNS_SUMMARY','PRIMARY_SHARE_BLOCKERS','BOTTOM_LINE']},ensure_ascii=False))
if __name__=='__main__':main()
