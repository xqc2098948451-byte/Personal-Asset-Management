"""Archive explicitly quoted normal-browser DOM observations; never infer response status."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,importlib.util
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
sp=importlib.util.spec_from_file_location('capture',D/(P+'-collector.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
for r in json.loads((D/(P+'-browser-root.json')).read_text('utf-8')):
    body=r['browser_evidence'].encode('utf-8');sha=hashlib.sha256(body).hexdigest()
    raw=m.EVIDENCE/'raw'/(sha+'.body');raw.write_bytes(body)
    out=m.EVIDENCE/'extracted'/(sha+'.json');out.write_text(json.dumps(dict(kind='BROWSER_DOM_TEXT',title=r['title'],text=r['browser_evidence'],capture_type=r['capture_type']),ensure_ascii=False),encoding='utf-8')
    row={k:v for k,v in r.items() if k!='browser_evidence'}
    row.update(primary_codes=[r['primary_code']],sha256=sha,raw_path=str(raw),extracted_path=str(out),document_kind='BROWSER_DOM_TEXT',document_title=r['title'],retrieved_at=datetime.now(timezone.utc).isoformat(),outcome='SUCCESS',transport='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',retry_count=0,bytes=len(body))
    prior=m.lines(m.EVIDENCE/'requests.jsonl')
    if not any(x.get('sha256')==sha for x in prior):
        m.append(m.EVIDENCE/'requests.jsonl',row)
        print(json.dumps({k:row[k] for k in ('primary_codes','sha256','raw_path','page_or_anchor')},ensure_ascii=False))
