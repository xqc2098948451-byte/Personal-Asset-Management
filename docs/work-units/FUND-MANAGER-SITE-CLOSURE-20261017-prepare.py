"""Select bounded official navigation candidates; never makes fund decisions."""
from pathlib import Path
from urllib.parse import urlsplit, urljoin, parse_qs
import collections, json, re

DOCS=Path(__file__).resolve().parent
PREFIX='FUND-MANAGER-SITE-CLOSURE-20261017'
EVIDENCE=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')

def normalized(text):
    return re.sub(r'[\W_]+','',text).upper()

def rank(fund,link):
    url,title=link['url'],link['title']
    host=(urlsplit(url).hostname or '').lower()
    root=fund['domains'][0].removeprefix('www.')
    if not (host==root or host.endswith('.'+root)) or re.search(r'test|dev|staging',host):
        return 0
    if re.search(r'/buy(?:[/?]|$)|thirdparttrade|/login(?:[/?.]|$)',url.lower()):
        return 0
    exact=bool(re.search(r'(?<!\d)'+fund['code']+r'(?!\d)',url+' '+title))
    clean=normalized(title)
    prefix=normalized(fund['name'])[:min(12,len(normalized(fund['name'])))]
    name=bool(prefix) and prefix in clean
    if not exact and not name:
        return 0
    score=20*exact+20*name
    if '.pdf' in url.lower():
        score+=25
        if '基金合同' in title:score+=15
        elif '招募说明书' in title:score+=12
        elif '资料概要' in title:score+=8
        elif '中期报告' in title:score+=10
        elif '发售公告' in title:score-=10
    if any(x in title for x in ('C类','C 类','C）','C)')):score-=2
    if any(x in title for x in ('风险揭示','风险提示','销售机构','分红公告','经理变更')):score-=20
    return score

def main():
    data=json.loads((DOCS/(PREFIX+'-navigation-input.json')).read_text('utf-8'))
    funds=data['funds']
    closed=set()
    for path in DOCS.glob(PREFIX+'-decisions-?.json'):
        try:
            closed.update(r['primary_code'] for r in json.loads(path.read_text('utf-8')) if r.get('review_state')=='CLOSED')
        except json.JSONDecodeError:
            pass
    pools=collections.defaultdict(dict)
    for path in sorted(DOCS.glob(PREFIX+'-navigation-[0-9]*.json')):
        for batch in json.loads(path.read_text('utf-8')):
            for fund in batch['funds']:
                for link in batch.get('links',[]):
                    if '/viewer.html' in link['url'] and 'file=' in link['url']:
                        value=parse_qs(urlsplit(link['url']).query).get('file',[''])[0]
                        if value:link=dict(link,url=urljoin(link['url'],value),viewer_source=link['url'])
                    value=rank(fund,link)
                    if value:
                        pools[fund['code']][link['url']]=dict(link,score=value,discovery_path=str(path))
    manifest=EVIDENCE/'requests.jsonl'
    logs=[json.loads(s) for s in manifest.read_text('utf-8').split('\n') if s.strip()] if manifest.exists() else []
    requested={row.get('url',row['source_url']) for row in logs}
    for row in logs:
        if row.get('outcome')!='SUCCESS' or not row.get('extracted_path'):continue
        extracted=json.loads(Path(row['extracted_path']).read_text('utf-8'))
        for fund in funds:
            if fund['manager']!=row['manager']:continue
            for link in extracted.get('links',[]):
                item=dict(url=link['url'],title=link['text'])
                value=rank(fund,item)
                if value:
                    pools[fund['code']].setdefault(item['url'],dict(item,score=value,discovery_path=row['source_url']))
    queue={}
    inventory=[]
    for fund in funds:
        ranked=sorted(pools[fund['code']].values(),key=lambda x:-x['score'])
        inventory.append(dict(fund,candidates=ranked))
        if not ranked or fund['code'] in closed:continue
        fresh=[r for r in ranked if r['url'] not in requested]
        if not fresh:continue
        best=fresh[0]
        url=best['url']
        if url not in queue:
            queue[url]=dict(manager=fund['manager'],primary_codes=[],url=url,
                approved_domains=[fund['domains'][0].removeprefix('www.')],kind='EXACT_FUND_OFFICIAL_DOCUMENT_OR_PRODUCT',
                navigation_title=best['title'],discovery_path=best['discovery_path'])
        queue[url]['primary_codes'].append(fund['code'])
    (DOCS/(PREFIX+'-candidate-inventory.json')).write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+'\n','utf-8')
    (DOCS/(PREFIX+'-document-queue.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in queue.values()),'utf-8')
    print(json.dumps(dict(funds=len(funds),with_candidates=sum(bool(x['candidates']) for x in inventory),initial_documents=len(queue)),ensure_ascii=False))

if __name__=='__main__':
    main()
