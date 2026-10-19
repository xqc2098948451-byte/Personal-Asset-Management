"""Read-only R4 evidence helpers; upstream R3 remains a rejected historical candidate."""
import csv, hashlib, importlib.util, json, re, unicodedata
from pathlib import Path
D=Path(__file__).resolve().parent
P='FUND-CURRENT-SHARE-VECTOR-R4-20261017'
R2='FUND-CURRENT-SHARE-VECTOR-R3-20261017'
R2_SHA='c171561163fab77083d715a14fce78825473d3cb'
spec=importlib.util.spec_from_file_location('_r2_evidence',D/(R2+'-research.py'))
r2=importlib.util.module_from_spec(spec);spec.loader.exec_module(r2)
def read(name): return json.loads((D/name).read_text('utf-8-sig'))
def write(name,obj): (D/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\r\n')
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def norm(text): return re.sub(r'\s+','',unicodedata.normalize('NFKC',text))
def records():
 out=r2.records()
 for row in out.values():row['reference_via_r3_sha']=R2_SHA
 for line in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines():
  row=json.loads(line);row['provenance']='R4_NEW_OFFICIAL_REQUEST';assert row['request_id'] not in out;out[row['request_id']]=row
 return out
def text(row):return (D/row['text_path']).read_text('utf-8') if row.get('text_path') else ''
def data(row):
 try:return json.loads((D/row['raw_path']).read_text('utf-8'))
 except (KeyError,ValueError,UnicodeError):return {}
def proof(rid,locator,claim,quote=''):
 row=records()[rid];assert row['HTTP_status']==200 and row.get('bytes',0)>0,rid
 if quote:assert norm(quote) in norm(text(row)),(rid,quote)
 return dict(request_id=rid,source_url=row['url'],retrieved_at=row['request_start'],HTTP_status=200,body_sha256=row['body_sha256'],text_sha256=row['text_sha256'],raw_path=row['raw_path'],text_path=row['text_path'],locator=locator,claim=claim,quote=quote,quote_normalization='NFKC + whitespace removal for matching only; saved raw/extracted bytes unchanged',reference_via_r3_sha=R2_SHA if not rid.startswith('V') else None)
def excerpt(rid,pattern,before=0,after=200):
 t=norm(text(records()[rid]));m=re.search(pattern,t);assert m,(rid,pattern);return t[max(0,m.start()-before):m.end()+after]
def rows(name):return list(csv.DictReader((D/name).open(encoding='utf-8-sig',newline='')))
def csv_write(name,values,fields=None):
 fields=fields or list(dict.fromkeys(k for row in values for k in row));
 with (D/name).open('w',encoding='utf-8-sig',newline='') as out:
  w=csv.DictWriter(out,fields,lineterminator='\r\n');w.writeheader()
  for row in values:w.writerow({k:json.dumps(row.get(k,''),ensure_ascii=False,separators=(',',':')) if isinstance(row.get(k), (dict,list)) else row.get(k,'') for k in fields})
