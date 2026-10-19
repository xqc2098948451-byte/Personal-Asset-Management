"""One ordinary system-stack resolution per host; never connect to a rejected host.

This capture intentionally contains no HTTP transport. A zero-admission result
writes an empty HTTP-only request manifest; DNS/preflight has its own raw record.
An unexpected admission stops for a separately reviewed bounded GET queue.
"""
import importlib.util, json, pathlib, socket, sys
from datetime import datetime, timezone

D=pathlib.Path(__file__).resolve().parent;P='FUND-OFFICIAL-SITE-ACCESS-PATH-20261018'
spec=importlib.util.spec_from_file_location('access_classify',D/(P+'-classify.py'))
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)

def now():return datetime.now(timezone.utc).isoformat()

def main():
    dest=D/(P+'-preflight-raw.json')
    assert not dest.exists(),'DO_NOT_REPEAT_LIVE_RESOLUTION'
    source=json.loads((D/(P+'-source-manifest.json')).read_text('utf-8'))
    dns=json.loads((D/(P+'-dns-raw.json')).read_text('utf-8'))
    records=[];admitted=[]
    for host in source['non_public_dns_hosts']:
        row=dict(host=host,checked_at=now(),tool='socket.getaddrinfo',family='AF_UNSPEC',socket_type='SOCK_STREAM',port=443,answers=[],error=None,http_request_sent=False)
        try:
            answers=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
            row['answers']=[dict(family=int(a[0]),socktype=int(a[1]),protocol=a[2],canonname=a[3],sockaddr=list(a[4])) for a in answers]
            ips=sorted({a[4][0] for a in answers})
        except Exception as e:
            row['error']=dict(type=type(e).__name__,message=str(e),errno=getattr(e,'errno',None));ips=[]
        row['ips']=ips;row['ip_classification']=[c.classify_ip(x) for x in ips]
        groups={r:sorted({a['IPAddress'] for q in dns['records'] if q['host']==host and q['resolver']==r for a in q['records'] if a.get('IPAddress')}) for r in ['SYSTEM','1.1.1.1','8.8.8.8']}
        row['phase_a_conclusion']=c.host_class(groups['SYSTEM'],groups['1.1.1.1'],groups['8.8.8.8'],ips)
        row['address_preflight_pass']=c.all_public(ips)
        row['admitted']=row['phase_a_conclusion']=='CURRENTLY_PUBLICLY_RESOLVABLE' and row['address_preflight_pass']
        row['decision']='ADMITTED_REQUIRES_BOUNDED_GET_STAGE' if row['admitted'] else 'ENVIRONMENT_RESOLUTION_BLOCKER_CONFIRMED' if ips and not row['address_preflight_pass'] else 'RESOLUTION_NOT_ADMITTED'
        row['finished_at']=now();records.append(row)
        if row['admitted']:admitted.append(host)
        print(json.dumps(dict(host=host,ips=ips,decision=row['decision']),ensure_ascii=False),flush=True)
    result=dict(records=records,logical_getaddrinfo_calls=len(records),new_http_requests=0,admitted_hosts=admitted,normal_network_stack=True,dns_pinning=False,client_address_guard_enforced=True,python_version=sys.version)
    dest.write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    assert not admitted,'ADMITTED_HOSTS_REQUIRE_SEPARATE_BOUNDED_HTTP_STAGE'
    log=D/(P+'-request-manifest.jsonl');assert not log.exists();log.write_bytes(b'')

if __name__=='__main__':main()
