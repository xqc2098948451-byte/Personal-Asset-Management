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
P = 'SOURCE02-FORMAL-FIELD-ADMISSION-20261018'
LOG = D / (P + '-current-fetch.jsonl')


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    observations = json.loads((D / (P + '-observations.json')).read_text(encoding='utf-8'))
    # Source URLs are selected from accepted evidence, never invented variants.
    wanted = [('000055', 'DIRECT_SALES_ELIGIBILITY'), ('006479', 'PURCHASE_STATUS'),
              ('000055', 'PURCHASE_STATUS'), ('019524', 'PURCHASE_LIMIT'), ('019736', 'PURCHASE_LIMIT')]
    queue = []
    for code, field in wanted:
        options = [o for o in observations if code in o['exact_codes'] and o['field_group'] == field
                   and urlsplit(o['source_url']).path.lower().endswith('.pdf')]
        if code == '006479':
            options = [o for o in options if '20261014' in o['source_url']]
        if code == '000055' and field == 'PURCHASE_STATUS':
            options = [o for o in options if '20260910' in o['source_url']]
        assert options, (code, field)
        if options[0]['source_url'] not in queue:
            queue.append(options[0]['source_url'])
    prior = [json.loads(line) for line in LOG.read_text(encoding='utf-8').splitlines()] if LOG.exists() else []
    evidence = D / 'evidence' / P
    evidence.mkdir(exist_ok=True)
    (evidence / '.gitattributes').write_text('* -text\n*.body -diff\n', encoding='ascii')
    old = [json.loads(line) for line in (D / 'SOURCE02-CURRENT-USE-ADMISSION-20261018-request-manifest.jsonl').read_text(encoding='utf-8').splitlines()]
    for url in queue:
        if any(r['url'] == url for r in prior):
            continue
        parsed = urlsplit(url)
        assert parsed.scheme in ('http', 'https') and not parsed.username and not parsed.password
        host = parsed.hostname
        delay = 5.1
        for r in old:
            if r.get('host') == host and r.get('robots_rules_valid'):
                robot = RobotFileParser()
                robot.parse((D / r['raw_path']).read_text(encoding='utf-8-sig').splitlines())
                assert robot.can_fetch('*', url), 'EXPLICIT_ROBOTS_DISALLOW'
                delay = max(delay, float(robot.crawl_delay('*') or 0))
                rate = robot.request_rate('*')
                if rate:
                    delay = max(delay, rate.seconds / rate.requests)
        same = [r for r in prior if r['host'] == host]
        if same:
            elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(same[-1]['finished_at'])).total_seconds()
            if elapsed < delay:
                time.sleep(delay-elapsed)
        r = dict(request_id='FSHTTP' + str(len(prior)+1).zfill(3), url=url, host=host, method='GET',
            started_at=now(), status=None, retrieved_at=None, retries=0, redirects_followed=0,
            financial_login=False, cookies_reused=False, security_guard_bypass=False,
            tls_verification=True, environment_proxy=False, enforced_host_interval_seconds=delay)
        try:
            addresses = sorted({x[4][0] for x in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme=='https' else 80), type=socket.SOCK_STREAM)})
            r['resolved_ips'] = addresses
            assert addresses and all(ipaddress.ip_address(ip).is_global for ip in addresses), 'NONPUBLIC_DNS'
            with httpx.Client(verify=True, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(15, connect=5)) as client:
                with client.stream('GET', url, headers={'Accept':'application/pdf,text/html;q=0.5'}) as response:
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
            r['result'] = 'OFFICIAL_PDF_DOWNLOADED_REQUIRES_FIELD_VALIDATION' if r['status']==200 and r['pdf_body'] else 'TARGET_PDF_NOT_OBTAINED'
        except Exception as exc:
            r.update(result='TECHNICAL_FAILURE', error_type=type(exc).__name__)
        r['finished_at']=now()
        with LOG.open('a',encoding='utf-8',newline='\n') as stream:
            stream.write(json.dumps(r,ensure_ascii=False)+'\n')
        prior.append(r)
        print(json.dumps({k:r[k] for k in ('request_id','host','status','result') if k in r}),flush=True)


if __name__ == '__main__':
    main()
