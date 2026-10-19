"""Hash all final research files, excluding the checksum index itself."""
from pathlib import Path
import hashlib,json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';U='FUND-FINAL-UNIVERSE-20260630'
excluded={P+'-sha256.json',P+'-sha256.txt'}
files=sorted(p for p in D.iterdir() if p.is_file() and p.name not in excluded and (p.name.startswith(P) or p.name.startswith(U+'.')))
items={p.name:{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in files}
obj={'hash_algorithm':'SHA256','scope':'Exact saved bytes of final research artifacts; checksum indexes excluded to avoid self-reference. Raw evidence hashes and absolute storage paths are separately bound inside the request manifest/evidence table.','files':items}
(D/(P+'-sha256.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
(D/(P+'-sha256.txt')).write_text(''.join(m['sha256']+'  '+name+'\n' for name,m in items.items()),encoding='utf-8',newline='\n')
print(json.dumps({'hashed_research_files':len(items),'bytes':sum(m['bytes'] for m in items.values())},ensure_ascii=False))
