"""Offline semantic controls and independent output/source conservation checks."""
import ast, collections, csv, hashlib, importlib.util, ipaddress, json, subprocess
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018';R3='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018';R3_SHA='f9528b1909f5771b1e3a529dc217c7b5a53b1ac7'
s=importlib.util.spec_from_file_location('offline_classifier_verification',D/(P+'-classifier.py'));cl=importlib.util.module_from_spec(s);s.loader.exec_module(cl)
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def csvrows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(n,v):(D/n).write_bytes((json.dumps(v,ensure_ascii=False,indent=2)+'\n').replace('\n','\r\n').encode('utf8'))
def semantic_controls():
    cases=[
      ('explicit getaddrinfo',dict(error_type='gaierror',raw_error_text='[Errno11001] getaddrinfo failed'),b'','DNS_RESOLUTION_FAILURE',True,'NOT_PROVEN'),
      ('returned private-address policy',dict(error_type='AssertionError',raw_error_text='NON_PUBLIC_DNS',logged_dns_addresses=['198.18.0.42']),b'','UNKNOWN_FAILURE',False,'NOT_PROVEN'),
      ('plain403',dict(http_status=403),b'<h1>403 Forbidden</h1>','HTTP_403',False,'NOT_PROVEN'),
      ('403 and independent explicit WAF',dict(http_status=403),b'Web Application Firewall: captcha challenge','HTTP_403',False,'EXPLICIT'),
      ('Chinese403 security-policy body',dict(http_status=403),'您的访问请求可能对网站造成安全威胁，请求已被阻断。'.encode('utf8'),'HTTP_403',False,'EXPLICIT'),
      ('Chinese405 security-policy body',dict(http_status=405),'您的请求可能存在威胁，已被拦截！'.encode('utf8'),'HTTP_405',False,'EXPLICIT'),
      ('405 is not DNS or automatic WAF',dict(http_status=405,method='GET',response_headers={'Allow':'POST'}),b'<h1>Method Not Allowed</h1>','HTTP_405',False,'NOT_PROVEN'),
      ('TLS EOF separate from generic connect',dict(error_type='ConnectError',raw_error_text='[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol'),b'','TLS_HANDSHAKE_OR_CERT_FAILURE',False,'NOT_PROVEN'),
      ('connect timeout',dict(error_type='ConnectTimeout',raw_error_text='connection timed out'),b'','CONNECT_TIMEOUT',False,'NOT_PROVEN'),
      ('read timeout',dict(error_type='ReadTimeout',raw_error_text='timed out'),b'','READ_TIMEOUT',False,'NOT_PROVEN'),
      ('total timeout',dict(raw_error_text='WALL_TIMEOUT_35S'),b'','TOTAL_TIMEOUT',False,'NOT_PROVEN'),
      ('unspecified timeout remains unspecified',dict(error_type='TimeoutException',raw_error_text='timeout'),b'','TIMEOUT_UNSPECIFIED',False,'NOT_PROVEN'),
      ('TCP refused not DNS',dict(error_type='ConnectError',raw_error_text='Connection refused'),b'','TCP_CONNECT_FAILURE',False,'NOT_PROVEN'),
      ('server disconnect not DNS',dict(error_type='RemoteProtocolError',raw_error_text='Server disconnected without sending a response.'),b'','CLIENT_METHOD_OR_PROTOCOL_ERROR',False,'NOT_PROVEN'),
      ('normal redirect not loop',dict(http_status=301,redirect_target='https://example.invalid/a'),b'','SUCCESS_HTTP',False,'NOT_PROVEN'),
      ('explicit redirect loop',dict(raw_error_text='Too many redirects'),b'','REDIRECT_LOOP_OR_INVALID_REDIRECT',False,'NOT_PROVEN'),
      ('login navigation is not authentication required',dict(http_status=200),b'<a>personal login</a><h1>public products</h1>','SUCCESS_HTTP',False,'NOT_PROVEN'),
      ('200 explicit challenge',dict(http_status=200),b'<script>var cf_app_waf=1;</script>','WAF_OR_ANTI_BOT_EXPLICIT',False,'EXPLICIT'),
    ]
    checked=[]
    for name,obs,body,kind,dns,waf in cases:
        v=cl.classify(obs,body);assert (v['normalized_failure_class'],v['dns_failure'],v['waf_indicator'])==(kind,dns,waf),name;checked.append(name)
    rr=[dict(cl.classify(x),normalized_failure_class=cl.classify(x)['normalized_failure_class']) for x in [dict(raw_error_text='getaddrinfo failed'),dict(http_status=403),dict(http_status=405)]]
    assert cl.share_blocker(rr)=='MIXED_TECHNICAL_FAILURES';checked.append('DNS+403+405 stays mixed')
    return checked
def main():
    controls=semantic_controls();o=read(P+'.json');s=o['summary'];src=read(P+'-source-manifest.json');requests=o['requests'];shares=o['shares'];hosts=o['hosts'];managers=o['managers']
    for n,meta in src['files'].items():assert sha(D/n)==meta['sha256'],n
    for n,h in src['raw_files_read_sha256'].items():assert sha(D/n)==h,n
    for n,h in read(R3+'-sha256.json')['files'].items():assert sha(D/n)==h,n
    original=read(R3+'.json');assert src['r3_business_results_canonical_sha256']==canonical(original['results'])
    truth=[r for r in csvrows(R3+'-results.csv') if r['eligibility']=='UNRESOLVED' and r['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED']
    assert len(truth)==len(shares)==24 and {r['share_code'] for r in truth}=={r['share_code'] for r in shares}
    assert len({r['manager_name'] for r in truth})==len(managers)==5
    for r in shares:assert r['eligibility']=='UNRESOLVED' and r['PRIMARY_ACCESS_BLOCKER'] in cl.BLOCKERS
    assert len(requests)==len({r['diagnostic_request_key'] for r in requests})==s['TOTAL_HISTORICAL_REQUESTS_ANALYZED']
    rawlines={n:[json.loads(line) for line in (D/n).read_text('utf-8-sig').split('\n') if line.strip()] for n in src['files'] if n.endswith('request-manifest.jsonl')}
    # source_records refer to physical LF lines; verify raw observation, not a renderer or report.
    physical={n:(D/n).read_text('utf-8-sig').split('\n') for n in rawlines}
    for r in requests:
        original_record={}
        for ref in r['source_records']:
            x=json.loads(physical[ref['artifact']][ref['line']-1]);original_record.update(x)
            assert (x.get('URL') or x.get('url') or x.get('source_url'))==r['url']
        status=original_record.get('HTTP_status',original_record.get('http_status',original_record.get('status')))
        status=int(status) if str(status).isdigit() else None;assert r['http_status']==status
        err='\n'.join(str(original_record[k]) for k in ['error','error_message','exception','error_detail'] if original_record.get(k));assert r['raw_error_text']==err
        body=(D/r['raw_path_used']).read_bytes() if r['raw_path_used'] else b''
        if r['raw_path_used']:assert hashlib.sha256(body).hexdigest()==r['response_body_sha256']
        independently=cl.classify(r,body)
        for k,v in independently.items():assert r[k]==v,(r['request_id'],k)
        assert not r['dns_failure'] if r['http_status'] is not None else True
        if r['dns_address_preflight_rejected']:
            assert r['raw_error_text']=='NON_PUBLIC_DNS' and r['logged_dns_addresses'] and not r['dns_failure']
            assert any(not ipaddress.ip_address(ip).is_global for ip in r['logged_dns_addresses'])
        assert 'set-cookie' not in {k.lower() for k in r['response_headers']}
    phasecounts=collections.Counter(r['phase'] for r in requests)
    assert phasecounts['PHASE_B_INITIAL']>0 and phasecounts['PHASE_B_R2']>0 and phasecounts['PHASE_B_R3']>0 and phasecounts['SHARE_VECTOR_R1_RETAINED']>0
    core=[r for r in requests if r['diagnostic_scope']=='TARGET_SHARE_OR_MANAGER_PATH'];context=[r for r in requests if r['diagnostic_scope']!='TARGET_SHARE_OR_MANAGER_PATH']
    assert all(not r['share_codes_covered'] for r in context)
    targetcodes={r['share_code'] for r in truth};assert all(set(r['share_codes_covered'])<=targetcodes for r in requests)
    for r in shares:
        rr=[q for q in core if r['share_code'] in q['share_codes_covered']]
        assert r['request_keys']==[q['diagnostic_request_key'] for q in rr] and r['PRIMARY_ACCESS_BLOCKER']==cl.share_blocker(rr)
        failed={q['normalized_failure_class'] for q in rr if q['normalized_failure_class']!='SUCCESS_HTTP'}
        assert r['all_observed_failure_classes']==sorted(failed)
    for h in hosts:
        rr=[r for r in requests if r['host']==h['host']];http=sum(r['any_http_response'] for r in rr)
        assert h['total_requests']==len(rr) and h['any_http_response_requests']==http
        assert h['HOST_RESOLUTION_WAS_SUCCESSFUL_AT_LEAST_ONCE']==(http>0)
        assert not h['dns_failures'] and h['persistent_dns_supported']=='NO'
    for m in managers:
        codes={r['share_code'] for r in truth if r['manager_name']==m['manager_name']};rr=[r for r in core if codes&set(r['share_codes_covered'])]
        assert len(codes)==m['affected_share_count'] and m['historical_core_requests']==len(rr)
    counts={k:sum(r['normalized_failure_class']==k for r in requests) for k in cl.CLASSES}
    assert s['REQUEST_DIAGNOSTICS']==counts and sum(counts.values())==len(requests)
    assert s['EXPLICIT_WAF_INDICATOR_REQUESTS']==sum(r['waf_indicator']=='EXPLICIT' for r in requests)==13
    assert all(r['waf_indicator']=='EXPLICIT' for r in requests if r['http_status'] in [403,405])
    ds=s['DNS_SUMMARY'];assert ds['ACCESS_EXHAUSTED_SHARES_TOUCHED_BY_DNS_FAILURE']==sum(r['dns_failure_observed'] for r in shares)
    assert ds['ACCESS_EXHAUSTED_SHARES_WITH_DNS_AS_ONLY_OBSERVED_FAILURE']+ds['ACCESS_EXHAUSTED_SHARES_WITH_MIXED_FAILURES_INCLUDING_DNS']==ds['ACCESS_EXHAUSTED_SHARES_TOUCHED_BY_DNS_FAILURE']
    assert ds['ACCESS_EXHAUSTED_SHARES_TOUCHED_BY_DNS_FAILURE']+ds['ACCESS_EXHAUSTED_SHARES_WITH_NO_DNS_FAILURE_OBSERVED']==24
    assert ds['REQUESTS_WITH_DNS_FAILURE']==0 and ds['DNS_ADDRESS_PREFLIGHT_REJECTED_REQUESTS']==9 and ds['SHARES_TOUCHED_BY_ADDRESS_PREFLIGHT_REJECTION']==22
    assert ds['LOCAL_DNS_CONFIGURATION_PROBLEM']=='NOT_PROVEN' and s['BOTTOM_LINE']=='DOES_NOT_SUPPORT_DNS_AS_PRIMARY_CAUSE'
    assert sum(s['PRIMARY_SHARE_BLOCKERS'].values())==24
    assert s['NEW_NETWORK_REQUESTS']==0 and s['BUSINESS_STATUS_CHANGED']=='NO' and s['SOURCE02_STATUS_CHANGED']=='NO' and s['SOURCE02_STATUS']=='NOT_PASS'
    assert src['network_policy']['git_fetch_not_executed'] and not src['network_policy']['remote_ref_refreshed'] and src['network_policy']['network_audit_events']==[]
    for name in [P+'-build.py',P+'-classifier.py']:
        tree=ast.parse((D/name).read_text('utf8'))
        imports=[x.module for x in ast.walk(tree) if isinstance(x,ast.ImportFrom)]+[a.name for x in ast.walk(tree) if isinstance(x,ast.Import) for a in x.names]
        assert not any(n and (n.startswith(('httpx','requests','urllib.request','http.client','socket','ssl'))) for n in imports),imports
    for suffix,key in [('-requests.csv','requests'),('-shares.csv','shares'),('-hosts.csv','hosts'),('-managers.csv','managers')]:
        rr=csvrows(P+suffix);assert len(rr)==len(o[key])
        for x,y in zip(rr,o[key]):
            for k,v in y.items():
                enc=json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else '' if v is None else str(v)
                assert x[k]==enc,(suffix,k)
    changed=subprocess.check_output(['git','diff','--name-status',R3_SHA],cwd=D.parent.parent,text=True).splitlines()
    assert all(line.startswith('A\tdocs/work-units/'+P) for line in changed),changed
    untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=D.parent.parent,text=True).splitlines();assert all(n.startswith('docs/work-units/'+P) for n in untracked),untracked
    result=dict(status='PASS',target_shares=24,managers=5,historical_requests=len(requests),core_requests=len(core),host_counterevidence_requests=len(context),request_class_counts=counts,source_artifacts_pinned=len(src['files']),raw_files_pinned=len(src['raw_files_read_sha256']),R3_55_manifest_files_unchanged=True,source_lines_and_error_text_verified=True,all_csv_values_match_json=True,semantic_controls=controls,dns_resolver_failures=0,address_policy_preflight_rejections=9,shares_touched_by_address_policy=22,no_false_403_waf_inference=True,http405_is_not_dns=True,timeout_stages_preserved=True,shared_host_counterevidence_does_not_bind_other_shares=True,network_imports_absent=True,network_requests=0,business_status_unchanged=True,SOURCE02_status_unchanged=True,only_diagnostic_artifacts_added=True)
    write(P+'-validation.json',result);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
