"""Offline validation, including meaningful address edge cases and source replay.
Never reruns DNS capture, preflight, or other live collectors.
"""
import ast, collections, csv, hashlib, importlib.util, ipaddress, json, pathlib, re, subprocess, sys

D=pathlib.Path(__file__).resolve().parent;ROOT=D.parents[1];P='FUND-OFFICIAL-SITE-ACCESS-PATH-20261018';OLD='FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018';R3='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018';BASE='8de5a7f58e20e109cfad69d21d626c41c01bca3e'
spec=importlib.util.spec_from_file_location('verify_classify',D/(P+'-classify.py'));c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canon(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
def csvrows(n):
    with (D/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def guard(e,a):
    if e.startswith('socket.') or e in ['urllib.Request','http.client.connect']:raise RuntimeError('OFFLINE_VERIFIER_NETWORK_FORBIDDEN:'+e)

def controls():
    cases=[('8.8.8.8','PUBLIC_GLOBAL',True),('2606:4700:4700::1111','PUBLIC_GLOBAL',True),('10.0.0.1','PRIVATE_RFC1918',False),('172.31.255.255','PRIVATE_RFC1918',False),('192.168.1.1','PRIVATE_RFC1918',False),('127.0.0.1','LOOPBACK',False),('::1','LOOPBACK',False),('169.254.1.1','LINK_LOCAL',False),('100.64.0.1','CGNAT_100_64_0_0_10',False),('100.127.255.255','CGNAT_100_64_0_0_10',False),('192.0.2.1','DOCUMENTATION_RANGE',False),('2001:db8::1','DOCUMENTATION_RANGE',False),('198.18.0.42','BENCHMARK_RANGE',False),('198.19.255.255','BENCHMARK_RANGE',False),('2001:2::1','BENCHMARK_RANGE',False),('224.0.0.1','MULTICAST',False),('ff02::1','MULTICAST',False),('240.0.0.1','RESERVED',False),('0.0.0.0','UNSPECIFIED',False),('::','UNSPECIFIED',False),('fc00::1','IPV6_ULA',False),('fe80::1','IPV6_LINK_LOCAL',False),('::ffff:192.168.1.1','IPV4_MAPPED_IPV6',False),('::ffff:8.8.8.8','IPV4_MAPPED_IPV6',True),('192.0.0.8','OTHER_NON_GLOBAL',False)]
    done=[]
    for value,cat,safe in cases:
        x=c.classify_ip(value);assert (x['ip_class'],x['safe_public_global'])==(cat,safe),(value,x);done.append(value+'='+cat)
    # Benchmark boundaries cannot expand into neighboring global ranges.
    assert c.classify_ip('198.17.255.255')['ip_class']!='BENCHMARK_RANGE';done.append('benchmark lower boundary')
    assert c.classify_ip('198.20.0.0')['ip_class']!='BENCHMARK_RANGE';done.append('benchmark upper boundary')
    hostcases=[([['8.8.8.8'],['1.1.1.1'],['8.8.4.4'],['8.8.8.8']],'CURRENTLY_PUBLICLY_RESOLVABLE'),([['198.18.0.42'],['1.1.1.1'],['8.8.8.8'],['198.18.0.42']],'SYSTEM_RESOLVER_NONPUBLIC_BUT_PUBLIC_DNS_PUBLIC'),([['198.18.0.42']]*4,'ALL_OBSERVED_RESOLVERS_NONPUBLIC'),([['8.8.8.8','198.18.0.42'],['1.1.1.1'],['8.8.8.8'],['8.8.8.8']],'RESOLUTION_INCONSISTENT'),([[],[],[],[]],'RESOLUTION_FAILED_NOW'),([['198.18.0.42'],[],[],['198.18.0.42']],'INSUFFICIENT_DATA')]
    for args,want in hostcases:assert c.host_class(*args)==want;(done.append(want))
    assert c.relationship(['198.18.0.42'],['8.8.8.8'],['1.1.1.1'],['8.8.8.8'],'CURRENTLY_PUBLICLY_RESOLVABLE')=='HISTORICAL_NONPUBLIC_NOW_PUBLIC';done.append('historical nonpublic becomes public')
    assert c.relationship(['198.18.0.42'],['198.18.0.42'],['198.18.0.42'],['198.18.0.42'],'ALL_OBSERVED_RESOLVERS_NONPUBLIC')=='MATCHES_CURRENT_NONPUBLIC';done.append('historical nonpublic match')
    return done

def main():
    sys.addaudithook(guard);checks=controls();out=read(P+'.json');s=out['summary'];source=read(P+'-source-manifest.json');dns=read(P+'-dns-raw.json');pre=read(P+'-preflight-raw.json');old=read(OLD+'.json')
    for f in source['inputs']:assert sha(ROOT/f['path'])==f['sha256'],f['path']
    pins=0
    for prefix in [OLD,R3]:
        for name,h in read(prefix+'-sha256.json')['files'].items():assert sha(D/name)==h,name;pins+=1
    oldsource=read(OLD+'-source-manifest.json')
    for n,meta in oldsource['files'].items():assert sha(D/n)==meta['sha256'],n
    for n,h in oldsource['raw_files_read_sha256'].items():assert sha(D/n)==h,n
    target=[r for r in csvrows(R3+'-unresolved.csv') if r['primary_unresolved_reason']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE_EXHAUSTED']
    events=[r for r in old['requests'] if r['dns_address_preflight_rejected']]
    assert len(events)==9 and len(old['requests'])==261
    affected=sorted({code for r in events for code in r['share_codes_covered']});hosts=sorted({r['host'] for r in events})
    assert len(affected)==22 and affected==source['non_public_dns_affected_shares'] and hosts==source['non_public_dns_hosts']
    assert len(dns['records'])==36 and len(pre['records'])==6
    expected={(h,res,typ) for h in hosts for res in ['SYSTEM','1.1.1.1','8.8.8.8'] for typ in ['A','AAAA']}
    assert {(q['host'],q['resolver'],q['query_type']) for q in dns['records']}==expected
    for raw,q in zip(dns['records'],out['dns_queries']):
        assert raw['host']==q['host'] and raw['error']==q['resolver_error']
        answers=[x for x in raw['records'] if x.get('IPAddress')]
        assert q['resolved_ips']==[x['IPAddress'] for x in answers]
        assert q['ttl_seconds']==[x['TTL'] for x in answers]
        assert q['ip_classifications']==[c.classify_ip(x['IPAddress']) for x in answers]
        assert raw['checked_at']==q['checked_at'] and raw['finished_at']==q['finished_at']
        assert all(not ipaddress.ip_address(x).is_global for x in q['resolved_ips'])
    for h in out['hosts']:
        raw=next(p for p in pre['records'] if p['host']==h['host'])
        assert raw['ips']==sorted({a['sockaddr'][0] for a in raw['answers']})==h['standard_stack_ips']
        groups={r:sorted({ip for q in out['dns_queries'] if q['host']==h['host'] and q['resolver']==r for ip in q['resolved_ips']}) for r in ['SYSTEM','1.1.1.1','8.8.8.8']}
        assert h['phase_a_conclusion']==c.host_class(groups['SYSTEM'],groups['1.1.1.1'],groups['8.8.8.8'],raw['ips'])=='ALL_OBSERVED_RESOLVERS_NONPUBLIC'
        assert not c.all_public(raw['ips']) and not h['address_preflight_pass'] and not h['PHASE_B_ADMITTED'] and h['environment_resolution_blocker_confirmed']
        hist=[r for r in old['requests'] if r['host']==h['host'] and r['http_status'] is not None]
        assert h['HISTORICAL_HTTP_LAYER_REACHED']==bool(hist) and h['historical_http_response_count']==len(hist)
        if hist:
            last=max(hist,key=lambda r:r['finished_at'] or r['started_at']);assert h['last_successful_http_date']==(last['finished_at'] or last['started_at']) and h['last_successful_http_status']==last['http_status']
        else:assert h['last_successful_http_date'] is None and h['last_successful_http_status'] is None
        assert len(h['selected_known_urls'])<=2
        for url in h['selected_known_urls']:assert any(r['url']==url['url'] and r['diagnostic_request_key']==url['source_request_key'] and r['host']==h['host'] for r in events)
    assert {r['share_code'] for r in target}=={r['share_code'] for r in out['share_revalidation']} and len(out['share_revalidation'])==24
    for row in out['share_revalidation']:
        assert row['business_status']=='UNRESOLVED' and not row['business_status_changed'] and not row['new_current_business_evidence'] and not row['absence_rule_used']
        blocked=sorted(h['host'] for h in out['hosts'] if row['share_code'] in h['share_codes'] and h['environment_resolution_blocker_confirmed'])
        assert row['current_environment_blocker_hosts']==blocked and row['current_http_requests']==0
        original=next(r for r in old['shares'] if r['share_code']==row['share_code']);assert row['historical_request_keys']==original['request_keys']
        if original['PRIMARY_ACCESS_BLOCKER']=='OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE':assert row['reason']=='OFFICIAL_PAGE_ACCESSIBLE_BUT_STATUS_CONTENT_INSUFFICIENT' and row['reason_basis'].startswith('HISTORICAL_')
        elif blocked:assert row['reason']=='ENVIRONMENT_RESOLUTION_BLOCKER'
        else:assert row['reason_basis']=='HISTORICAL_ONLY_NOT_CURRENTLY_REVALIDATED' and row['reason']=='HTTP_SECURITY_POLICY_BLOCK'
    assert s['STILL_UNRESOLVED_REASONS']=={'ENVIRONMENT_RESOLUTION_BLOCKER':14,'TLS_OR_TRANSPORT_FAILURE':0,'HTTP_SECURITY_POLICY_BLOCK':2,'WAF_OR_ANTI_BOT':0,'OFFICIAL_PAGE_ACCESSIBLE_BUT_STATUS_CONTENT_INSUFFICIENT':8,'OTHER_TECHNICAL_FAILURE':0}
    assert s['SECONDARY_REASON_SHARE_COUNTS']['ENVIRONMENT_RESOLUTION_BLOCKER']==22
    assert s['LOCAL_DNS_CONFIGURATION_PROBLEM']=='NOT_PROVEN' and s['SPLIT_DNS_OR_LOCAL_REWRITE_INDICATOR_HOSTS']==0
    assert s['DNS_DIAGNOSTIC_QUERIES']==42 and s['IP_CLASS_COUNTS']['BENCHMARK_RANGE']==18 and sum(s['IP_CLASS_COUNTS'].values())==18
    assert sum(s['UNIQUE_CURRENT_IP_CLASS_COUNTS'].values())==6 and s['UNIQUE_CURRENT_IP_CLASS_COUNTS']['BENCHMARK_RANGE']==6
    assert s['HTTP_REVALIDATION']['NEW_HTTP_REQUESTS']==s['HTTP_REVALIDATION']['HOSTS_ADMITTED']==s['HTTP_REVALIDATION']['MAX_NEW_HTTP_REQUESTS']==0
    assert not (D/(P+'-request-manifest.jsonl')).read_bytes() and out['http']==[] and not csvrows(P+'-http.csv')
    for suffix,key in [('-dns.csv','dns_queries'),('-hosts.csv','hosts'),('-http.csv','http'),('-share-revalidation.csv','share_revalidation')]:
        rr=csvrows(P+suffix);assert len(rr)==len(out[key])
        for x,y in zip(rr,out[key]):
            for k,v in y.items():
                enc=json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else '' if v is None else str(v)
                assert x[k]==enc,(suffix,k)
    baseline=read(R3+'-baseline.json');assert sha(ROOT/'backend/pam/market/data/source01-v1.json')==baseline['source01_sha256']
    assert s['BUSINESS_STATUS_CHANGED']=='NO' and s['SOURCE02_STATUS']=='NOT_PASS'
    assert len(csvrows(R3+'-results.csv'))==79 and collections.Counter(r['eligibility'] for r in csvrows(R3+'-results.csv'))==s['R3_79_ROW_COUNTS_UNCHANGED']
    assert not list(D.glob('FUND-CURRENT-DIRECT-SALES-PHASEB-R3-ACCESS-REVISION-20261018*'))
    changed=git('diff','--name-status',BASE).splitlines();assert all(x.startswith('A\tdocs/work-units/'+P) for x in changed),changed
    untracked=git('ls-files','--others','--exclude-standard').splitlines();assert all(x.startswith('docs/work-units/'+P) for x in untracked),untracked
    assert git('branch','--show-current')==s['BRANCH'] and git('rev-parse','origin/main')==s['CURRENT_MAIN_SHA']
    # Static audit: offline scripts import no network client; live script only resolves.
    for suffix in ['-build.py','-classify.py','-prepare.py','-verify.py']:
        tree=ast.parse((D/(P+suffix)).read_text('utf-8'));imports=[a.name for x in ast.walk(tree) if isinstance(x,ast.Import) for a in x.names]+[x.module for x in ast.walk(tree) if isinstance(x,ast.ImportFrom)]
        assert not any(n and n.startswith(('socket','httpx','requests','urllib.request','http.client','ssl')) for n in imports)
    pretext=(D/(P+'-preflight.py')).read_text('utf-8');assert 'getaddrinfo' in pretext and 'create_connection' not in pretext and 'httpx' not in pretext
    freeze=D/(P+'-review-input-sha256.json')
    if freeze.exists():
        fr=read(freeze.name)
        for n,h in fr['files'].items():assert sha(D/n)==h,n
        assert {k:canon(out[k]) for k in ['dns_queries','hosts','http','share_revalidation','findings','limits']}==fr['canonical_sections']
        stable_summary={k:v for k,v in s.items() if k not in ['RESULT','INDEPENDENT_ACCURACY_REVIEW']}
        assert canon(stable_summary)==fr['canonical_summary_excluding_final_status']
        md=(D/(P+'.md')).read_text('utf-8')
        for field in ['RESULT','INDEPENDENT_ACCURACY_REVIEW']:md=re.sub(r'("'+field+r'": ")[^"]*(")',r'\1__FINAL_STATUS__\2',md)
        assert hashlib.sha256(md.encode('utf-8')).hexdigest()==fr['normalized_markdown_sha256']
    final=D/(P+'-sha256.json')
    if final.exists():
        for n,h in read(final.name)['files'].items():assert sha(D/n)==h,n
    validation=dict(status='PASS',semantic_controls=checks,semantic_control_count=len(checks),historical_requests_replayed=261,historical_nonpublic_events=9,affected_shares=22,hosts=6,raw_typed_dns_queries=36,standard_stack_calls=6,total_logical_dns_calls=42,http_requests=0,current_benchmark_rr_occurrences=18,current_unique_benchmark_ips=6,upstream_manifest_files_unchanged=pins,old_source_files_unchanged=len(oldsource['files']),old_raw_files_unchanged=len(oldsource['raw_files_read_sha256']),R3_79_rows_unchanged=True,SOURCE01_unchanged=True,production_network_security_unchanged=True,all_csv_json_fields_equal=True,review_freeze_respected=True,only_new_work_unit_artifacts=True)
    (D/(P+'-validation.json')).write_bytes((json.dumps(validation,ensure_ascii=False,indent=2)+'\n').encode('utf-8'));print(json.dumps(validation,ensure_ascii=False))

if __name__=='__main__':main()
