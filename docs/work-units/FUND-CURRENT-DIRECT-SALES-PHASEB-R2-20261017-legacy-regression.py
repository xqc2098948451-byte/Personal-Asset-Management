"""Run unchanged Phase B assertions with only R2 output-path admission added.

The old validator intentionally rejects every new artifact namespace. This wrapper
adds exactly the user-authorized R2 namespace and the two exact R2 input manifests.
No business assertion, expected count, network check or protected-file check changes.
The original validator and its validation artifact remain unmodified (--no-write).
"""
import hashlib,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017'
source=D/'FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-verify.py'
code=source.read_text('utf-8-sig')
needle="def allowed(path):return path.startswith('docs/work-units/'+P)"
replacement="def allowed(path):return path.startswith('docs/work-units/FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017') or path.startswith('docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017/') or path in {'docs/work-units/FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv','docs/work-units/FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv'} or path.startswith('docs/work-units/'+P)"
assert code.count(needle)==1
code=code.replace(needle,replacement)
sys.argv=[str(source),'--no-write']
scope={'__file__':str(source),'__name__':'__main__'}
exec(compile(code,str(source),'exec'),scope)
result=scope['result']
result.update(original_validator_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),adaptation='ONLY exact R2 artifact namespace allowlist extension; all original assertions unchanged; no old artifact writes')
(D/(P+'-legacy-regression.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
