"""Offline Phase B evidence and serialization utilities."""
import csv,hashlib,importlib.util,json,re,unicodedata
from pathlib import Path
D=Path(__file__).resolve().parent;ROOT=D.parent.parent
P='FUND-CURRENT-DIRECT-SALES-PHASEB-20261017';R5='FUND-CURRENT-SHARE-VECTOR-R5-20261017'
R5_SHA='55b734b0d1f105f1319019bac2cf4b9f32a23b87';MAIN='a949d88ca81d8994a033aa795a80c85876ac7181'
INPUT=R5+'-phase-b-input.csv';INPUT_SHA='59cce712ce081ec05d696bd6f09e598f974c7e6bed238ea7b1ffb4ba3513baef'
MATRIX='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017';GAPS='FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017'
ELIG='FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017.csv';NAV='FUND-NAV-SOURCE-NEXT-INPUT-20261017.csv'
def read(name):return json.loads((D/name).read_text('utf-8-sig'))
def write(name,obj):(D/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\r\n')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def canonical(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def rows(name):return list(csv.DictReader((D/name).open(encoding='utf-8-sig',newline='')))
def csv_write(name,values,fields=None):
 fields=fields or list(dict.fromkeys(k for row in values for k in row))
 with (D/name).open('w',encoding='utf-8-sig',newline='') as out:
  w=csv.DictWriter(out,fields,lineterminator='\r\n');w.writeheader()
  for row in values:w.writerow({k:json.dumps(row.get(k,''),ensure_ascii=False,separators=(',',':')) if isinstance(row.get(k),(dict,list)) else row.get(k,'') for k in fields})
def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def records():
 spec=importlib.util.spec_from_file_location('_r4',D/'FUND-CURRENT-SHARE-VECTOR-R4-20261017-research.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old);r=old.records()
 for x in map(json.loads,(D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines()):
  r[x['request_id']]=dict(x,url=x['URL'],request_start=x['request_started_at'],request_end=x['request_finished_at'],body_sha256=x.get('body_hash'))
 cat=read(P+'-historical-raw-catalog.json')
 for rid,key in [('H0001','south_personal_direct_20250113'),('H0002','htf_personal_direct_20260814')]:
  x=cat[key];r[rid]=dict(request_id=rid,url=x['url'],request_start=x.get('fetched_at_utc',x.get('captured_at_utc')),request_end=x.get('fetched_at_utc',x.get('captured_at_utc')),HTTP_status=x.get('status','UNKNOWN_RETAINED_METADATA_NOT_EXPOSED'),body_sha256=x['sha256'],raw_path=x['reused_raw_path'],text_path=x['text_path'],text_sha256=x['text_sha256'],document_date=x['source_date'],provenance='REUSED_HISTORICAL_OFFICIAL_RAW_NO_NEW_REQUEST')
 return r
def text(row):return (D/row['text_path']).read_text('utf-8') if row.get('text_path') else ''
def raw_text(row):
 raw=(D/row['raw_path']).read_bytes()
 try:return raw.decode('utf-8')
 except UnicodeDecodeError:return raw.decode('gb18030',errors='replace')
def proof(R,rid,locator,claim,quote,codes,kind):
 r=R[rid];assert r.get('raw_path') and sha(D/r['raw_path'])==r['body_sha256']
 match_source='SAVED_EXTRACTED_TEXT' if norm(quote) in norm(text(r)) else 'RAW_RESPONSE_TEXT_INLINE_SCRIPT'
 assert match_source=='SAVED_EXTRACTED_TEXT' or norm(quote) in norm(raw_text(r)),(rid,quote)
 if rid.startswith('B'):assert r['HTTP_status']==200 and r['complete_response']
 return dict(request_id=rid,source_url=r['url'],retrieved_at=r['request_start'],HTTP_status=r['HTTP_status'],body_sha256=r['body_sha256'],raw_path=r['raw_path'],text_path=r['text_path'],text_sha256=r.get('text_sha256',sha(D/r['text_path'])),locator=locator,observed_status=claim,effective_date='NOT_STATED_UNLESS_ROW_EXPLICITLY_BINDS',quote=quote,quote_matching='NFKC and whitespace removal only; raw bytes unchanged',quote_match_source=match_source,covered_share_codes=codes,evidence_kind=kind)
def excerpt(R,rid,pattern,after=140,before=0):
 t=norm(text(R[rid]));m=re.search(pattern,t)
 if not m:t=norm(raw_text(R[rid]));m=re.search(pattern,t)
 assert m,(rid,pattern);return t[max(0,m.start()-before):m.end()+after]
