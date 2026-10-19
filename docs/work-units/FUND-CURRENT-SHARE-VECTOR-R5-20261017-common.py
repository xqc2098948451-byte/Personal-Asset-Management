"""Offline artifact utilities. No network, production imports or dependency changes."""
import csv,hashlib,json
from pathlib import Path
D=Path(__file__).resolve().parent
P='FUND-CURRENT-SHARE-VECTOR-R5-20261017'
POL='FUND-CURRENT-SHARE-ACTIVATION-POLICY-20261017'
R4='FUND-CURRENT-SHARE-VECTOR-R4-20261017'
R4_SHA='22b05e223fa395e9cd45fad004c828881494f9d2'
MAIN='a949d88ca81d8994a033aa795a80c85876ac7181'
FREEZE='569150f908a87ea5266ef6c55e5691ea762ee65c'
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
