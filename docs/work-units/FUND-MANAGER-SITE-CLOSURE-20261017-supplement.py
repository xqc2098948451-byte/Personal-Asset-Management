"""Queue only reviewed outstanding official URLs, with explicit observed CDN delegation."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urljoin
import json

DOCS=Path(__file__).resolve().parent
PREFIX='FUND-MANAGER-SITE-CLOSURE-20261017'
EVIDENCE=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')

def main():
    current_required_path=DOCS/(PREFIX+'-current-update-required.json')
    current_required=set(json.loads(current_required_path.read_text('utf-8'))) if current_required_path.exists() else set()
    funds={r['code']:r for r in json.loads((DOCS/(PREFIX+'-navigation-input.json')).read_text('utf-8'))['funds']}
    closed=set()
    for path in DOCS.glob(PREFIX+'-decisions-?.json'):
        closed.update(r['primary_code'] for r in json.loads(path.read_text('utf-8')) if r.get('review_state')=='CLOSED')
    logs=[json.loads(s) for s in (EVIDENCE/'requests.jsonl').read_text('utf-8').split('\n') if s.strip()]
    seen={r.get('url',r['source_url']) for r in logs}
    queue={}
    for path in sorted(DOCS.glob(PREFIX+'-needs-?.json')):
        for item in json.loads(path.read_text('utf-8')):
            code=item['primary_code']
            if code in closed and code not in current_required:continue
            fund=funds[code]
            root=fund['domains'][0].removeprefix('www.')
            for url in item.get('suggested_urls',[]):
                if not isinstance(url,str) or url in seen:continue
                host=(urlsplit(url).hostname or '').lower()
                if not (host==root or host.endswith('.'+root)):continue
                if url not in queue:queue[url]=dict(manager=fund['manager'],primary_codes=[],url=url,approved_domains=[root],kind='REVIEW_REQUESTED_OFFICIAL_SUPPLEMENT',discovery_path=str(path),review_request=item['reason'])
                queue[url]['primary_codes'].append(code)
                # One necessary new body per code, then assess again.
                break
    for path in sorted(DOCS.glob(PREFIX+'-browser-?.json')):
        for item in json.loads(path.read_text('utf-8')):
            code=item.get('primary_code',item.get('code'))
            if (code in closed and code not in current_required) or not item.get('discovery_only'):continue
            url=item.get('download_url_observed',item.get('url'))
            if url and 'file=' in url:
                actual=parse_qs(urlsplit(url).query).get('file',[''])[0]
                if actual:url=urljoin(url,actual)
            if not url or url in seen:continue
            fund=funds[code]
            root=fund['domains'][0].removeprefix('www.')
            parent=item['source_url']
            parent_host=(urlsplit(parent).hostname or '').lower()
            assert parent_host==root or parent_host.endswith('.'+root)
            host=(urlsplit(url).hostname or '').lower()
            assert host and not any(x in host for x in ('eastmoney','dfcfw','10jqka'))
            queue[url]=dict(manager=fund['manager'],primary_codes=[code],url=url,approved_domains=[root,host],
                kind='BROWSER_OBSERVED_OFFICIAL_CDN_LEGAL',discovery_path=parent,
                cdn_delegation_source=str(path),navigation_title=item.get('title',''))
    out=DOCS/(PREFIX+'-supplement-queue.jsonl')
    out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in queue.values()),encoding='utf-8')
    print(json.dumps(dict(closed=len(closed),new_necessary_requests=len(queue)),ensure_ascii=False))

if __name__=='__main__':main()
