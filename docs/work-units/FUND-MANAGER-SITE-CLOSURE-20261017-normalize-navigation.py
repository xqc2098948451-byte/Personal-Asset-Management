from pathlib import Path
import json,re
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
for f in D.glob(P+'-navigation-5*.json'):
    rows=json.loads(f.read_text('utf-8'))
    for b in rows:
        text='\n'.join(c.get('text','') for c in b['result'].get('content',[]) if c.get('type')=='text')
        b['links']=[dict(title=t,url=u) for t,u in re.findall(r'^(.+?) \((https?://.+?)\)$',text,re.M)]
        b['role']='NAVIGATION_ONLY_NOT_CLASSIFICATION_EVIDENCE'
    f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f.name,sum(len(b['links']) for b in rows))
