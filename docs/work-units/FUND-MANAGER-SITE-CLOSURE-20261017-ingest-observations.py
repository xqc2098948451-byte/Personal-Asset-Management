"""Archive normal-browser bytes and transparent DOM excerpts with observed metadata."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,importlib.util
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
sp=importlib.util.spec_from_file_location('capture',D/(P+'-collector.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
funds={f['code']:f for f in json.loads((D/(P+'-navigation-input.json')).read_text('utf-8'))['funds']}
for f in D.glob(P+'-browser-?.json'):
    for r in json.loads(f.read_text('utf-8')):
        if r.get('discovery_only') or not r.get('path'):continue
        if any(x.get('sha256')==r.get('sha256') for x in m.lines(m.EVIDENCE/'requests.jsonl')):continue
        code=r.get('primary_code',r.get('code'));source=Path(r['path']);body=source.read_bytes();sha=hashlib.sha256(body).hexdigest()
        assert sha==r['sha256'],(code,sha,r['sha256'])
        if any(x.get('sha256')==sha for x in m.lines(m.EVIDENCE/'requests.jsonl')):continue
        domain=funds[code]['domains'][0].removeprefix('www.')
        assert m.allowed(r['source_url'],[domain])
        raw=m.EVIDENCE/'raw'/(sha+'.body');raw.write_bytes(body)
        if body.startswith(b'%PDF'):
            e=m.extract(body,'application/pdf',r['source_url']);kind='PDF';transport='NORMAL_BROWSER_OFFICIAL_PDF_DOWNLOAD';ct='application/pdf'
        elif r.get('capture_type') in ('NORMAL_BROWSER_VISIBLE_AX_TEXT_EXCERPT','NORMAL_BROWSER_VISIBLE_CATALOG_DOM_EXCERPT'):
            e=dict(kind='TEXT',title=r['title'],text=body.decode('utf-8-sig'),capture_note='Verbatim normal-browser visible AX text excerpt, not original HTTP/HTML bytes.');kind='TEXT';transport=r['capture_type'];ct='text/plain'
        else:
            obj=json.loads(body.decode('utf-8-sig'));assert obj.get('kind') in ('BROWSER_VISIBLE_DOM_EXCERPTS','BROWSER_ACCESSIBILITY_TEXT_EXCERPTS')
            e=dict(kind=obj['kind'],title=r['title'],text='\n\n'.join(obj['excerpts']),excerpts=obj['excerpts'],capture_note=obj['extraction_note']);kind=e['kind'];transport=kind;ct='application/json'
        extracted=m.EVIDENCE/'extracted'/(sha+'.json');extracted.write_text(json.dumps(e,ensure_ascii=False),encoding='utf-8')
        row=dict(manager=r['manager'],primary_codes=[code],url=r['source_url'],source_url=r['source_url'],download_url_observed=r.get('download_url_observed',''),approved_domains=[domain],sha256=sha,raw_path=str(raw),extracted_path=str(extracted),document_title=r['title'],document_date=r.get('document_date',''),document_kind=kind,content_type=ct,transport=transport,HTTP_status=None,http_status_note='No HTTP status exposed by normal browser; DOM excerpts are not server body bytes.',outcome='SUCCESS',retrieved_at=r['retrieved_at'],archived_at=datetime.now(timezone.utc).isoformat(),retry_count=0,bytes=len(body),browser_observation_source=str(f),browser_download_path=str(source))
        m.append(m.EVIDENCE/'requests.jsonl',row)
        print(code,kind,sha)
