"""Finite, observed public routes; no guessed endpoint or history dates."""
from pathlib import Path
import json, importlib.util
D=Path(__file__).resolve().parent
P='FUND-MANAGER-SITE-CLOSURE-20261017'
funds={f['code']:f for f in json.loads((D/(P+'-navigation-input.json')).read_text('utf-8'))['funds']}
items=[
('014299','https://www.manulifefund.com.cn/CMS5_G20306002Resource?info=3254481;res=178815319288331212240;download='),
('012126','https://www.manulifefund.com.cn/Channel/2084037'),
('026628','https://www.mingyafunds.com/mingya/upload/pdf/2026-04-21/1776757580524-mydypzsgycyqhhxjjzjj%28FOF%292026nd1jdbg.pdf'),
('018153,027162,011685','https://www.cjhxfund.com/main/product/fund/index.shtml'),
('027238','https://www.fund001.cn/list/10/027238/1.shtml'),
('011934','https://www.avicfund.cn/front/productDetail_100020_011934.jhtml'),
('006502,010703,501085','https://www.ctfund.com/static/js/d0205f91.js'),
('011408,011558','https://www.thfund.com.cn/sites/all/themes/thfund/js/thfund-front-fund-list.js?tm68bf'),
('513880','https://www.huaan.com.cn/upload2010/2026/01/15/091252386_0_f40aa45f-de2f-3747-979d-15e4dcdefce3.pdf'),
('025445,025449','https://www.wjasset.com/js/optional.js'),
('501301','https://www.fsfund.com/fund/501301/fundDetail.shtml'),
('024814','https://www.99fund.com/main/products/pofund/024814/fundgg.shtml'),
]
rows=[]
for codes,url in items:
    codes=codes.split(',');f=funds[codes[0]]
    rows.append(dict(manager=f['manager'],primary_codes=codes,url=url,approved_domains=[f['domains'][0].removeprefix('www.')],kind='OBSERVED_LIMITED_REVIEW_SUPPLEMENT',discovery_path='Reviewed already-saved official navigation / agent exact-source trace'))
(D/(P+'-final-supplement-queue.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
# Preserve the two browser downloads before final result references are normalized.
spec=importlib.util.spec_from_file_location('ingest',D/(P+'-ingest-browser.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
import sys
for a in json.loads((D/(P+'-browser-a.json')).read_text('utf-8')):
    if not a.get('path'):continue
    logs=[json.loads(s) for s in (m.capture.EVIDENCE/'requests.jsonl').read_text('utf-8').split('\n') if s.strip()]
    if any(r.get('sha256')==a['sha256'] for r in logs):continue
    sys.argv=['ingest','--file',a['path'],'--code',a['primary_code'],'--manager',a['manager'],'--domain','boscam.com.cn','--page-url',a['source_url'],'--download-url',a['download_url_observed'],'--title',a['title'],'--document-date',a['document_date']]
    m.main()
print('observed_queue',len(rows))
