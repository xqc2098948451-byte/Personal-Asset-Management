"""Single bounded ordinary-HTTP validation of missing accepted official PDF paths."""
import hashlib
import ipaddress
import json
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

D = Path(__file__).resolve().parent
P = 'SOURCE02-FINAL16-FIELD-CLOSURE-20261018'
LOG = D / (P + '-request-manifest.jsonl')


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    # Exact supplied locators only; no source/site discovery or stability loop.
    queue = [
        'https://www.gffunds.com.cn/jjgg/zdsj/202610/P020261014313441350967.pdf',
        'https://www.gffunds.com.cn/apistore/JsonService?service=BaseInfo&method=Fund&op=queryFundByGFFundcode&fundcode=000055',
        'https://www.gffunds.com.cn/apistore/JsonService?service=BaseInfo&method=Fund&op=queryFundByGFFundcode&fundcode=006480',
        'https://e.gtfund.com/Etrade/Jijin/view/id/017030',
        'https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf',
        'http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf']
    prior = [json.loads(line) for line in LOG.read_text(encoding='utf-8').splitlines()] if LOG.exists() else []
    evidence = D / 'evidence' / P
    evidence.mkdir(exist_ok=True)
    (evidence / '.gitattributes').write_bytes(b'* -text -whitespace\n*.body -diff\n')
    for url in queue:
        if any(r['url'] == url for r in prior):
            continue
        parsed = urlsplit(url)
        assert parsed.scheme in ('http', 'https') and not parsed.username and not parsed.password
        host = parsed.hostname
        delay = 5.1
        same = [r for r in prior if r['host'] == host]
        if same:
            elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(same[-1]['finished_at'])).total_seconds()
            if elapsed < delay:
                time.sleep(delay-elapsed)
        r = dict(request_id='F16HTTP' + str(len(prior)+1).zfill(3), url=url, host=host, method='GET',
            started_at=now(), status=None, retrieved_at=None, retries=0, redirects_followed=0,
            financial_login=False, cookies_reused=False, security_guard_bypass=False,
            tls_verification=True, environment_proxy=False, enforced_host_interval_seconds=delay)
        try:
            addresses = sorted({x[4][0] for x in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme=='https' else 80), type=socket.SOCK_STREAM)})
            r['resolved_ips'] = addresses
            assert addresses and all(ipaddress.ip_address(ip).is_global for ip in addresses), 'NONPUBLIC_DNS'
            with httpx.Client(verify=True, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(15, connect=5)) as client:
                with client.stream('GET', url, headers={'Accept':'application/pdf,application/json,text/html;q=0.8'}) as response:
                    r.update(status=response.status_code, retrieved_at=now(), content_type=response.headers.get('content-type'))
                    stream = response.extensions.get('network_stream')
                    peer = stream.get_extra_info('server_addr') if stream else None
                    if not peer and stream:
                        sock = stream.get_extra_info('socket'); peer = sock.getpeername() if sock else None
                    r['remote_address'] = list(peer) if peer else None
                    assert peer and ipaddress.ip_address(peer[0]).is_global, 'NONPUBLIC_OR_UNKNOWN_PEER'
                    body = bytearray(); started = time.monotonic()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        assert len(body) <= 8*1024*1024 and time.monotonic()-started < 30, 'BOUNDED_BODY_LIMIT'
            data = bytes(body); h=hashlib.sha256(data).hexdigest()
            raw = evidence / (h+'.body'); raw.write_bytes(data)
            r.update(body_sha256=h, raw_path=raw.relative_to(D).as_posix(), bytes=len(data), complete_response=True,
                     waf_indicator=any(x in data.lower() for x in (b'cf_app_waf',b'aliyun_waf',b'aliyuncaptcha',b'access denied')),
                     pdf_body=data.startswith(b'%PDF'))
            r['result'] = 'PUBLIC_BODY_OBTAINED_REQUIRES_FIELD_VALIDATION' if r['status']==200 else 'TARGET_BODY_NOT_OBTAINED'
        except Exception as exc:
            r.update(result='TECHNICAL_FAILURE', error_type=type(exc).__name__)
        r['finished_at']=now()
        with LOG.open('a',encoding='utf-8',newline='\n') as stream:
            stream.write(json.dumps(r,ensure_ascii=False)+'\n')
        prior.append(r)
        print(json.dumps({k:r[k] for k in ('request_id','host','status','result') if k in r}),flush=True)


if __name__ == '__main__':
    main()
