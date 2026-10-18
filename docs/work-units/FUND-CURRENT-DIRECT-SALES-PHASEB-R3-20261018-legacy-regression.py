"""Read-only prior validators with explicit lineage/output-namespace adapters only.

No prior source files or validation artifacts are modified. The original Phase B
main assertion is replaced only after proving the authorized direct-child docs-only
drift. Original business/evidence/R5 assertions execute unchanged.
"""
import contextlib, hashlib, importlib.util, io, json, sys
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018'
s=importlib.util.spec_from_file_location('r3_common_legacy',D/(P+'-common.py'));c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
assert c.git('rev-parse','origin/main')==c.MAIN
assert c.git('rev-parse',c.MAIN+'^')==c.OLD_MAIN
assert all(p.startswith('docs/investment-framework/') for p in c.git('diff','--name-only',c.OLD_MAIN,c.MAIN).splitlines())
def allowed_new(path):
    return path.startswith('docs/work-units/'+P) or path.startswith('docs/work-units/evidence/'+P+'/') or path in {'docs/work-units/FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-R3.csv','docs/work-units/FUND-NAV-SOURCE-NEXT-INPUT-20261018-R3.csv','docs/work-units/'+c.M+'.csv','docs/work-units/'+c.M+'.json','docs/work-units/'+c.M+'.md','docs/work-units/'+c.G+'.csv'}
source=D/(c.O+'-verify.py');code=source.read_text('utf-8-sig')
needle="def allowed(path):return path.startswith('docs/work-units/'+P)"
extra="def allowed(path):return r3_allowed(path) or path.startswith('docs/work-units/FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017') or path.startswith('docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017/') or path in {'docs/work-units/FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv','docs/work-units/FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv'} or path.startswith('docs/work-units/'+P)"
assert code.count(needle)==1;code=code.replace(needle,extra)
needle="assert git('rev-parse','origin/main').decode().strip()==e.MAIN"
assert code.count(needle)==1;code=code.replace(needle,"assert git('rev-parse','origin/main').decode().strip()=='"+c.MAIN+"'")
scope={'__file__':str(source),'__name__':'__main__','r3_allowed':allowed_new};saved_argv=sys.argv
with contextlib.redirect_stdout(io.StringIO()):
    sys.argv=[str(source),'--no-write'];exec(compile(code,str(source),'exec'),scope);sys.argv=saved_argv
phase_b=scope['result']
source2=D/(c.R2+'-verify.py');code2=source2.read_text('utf-8-sig')
needle="assert not [p for p in changed if not (P in p or p.endswith('FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv') or p.endswith('FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv'))],changed"
assert code2.count(needle)==1
code2=code2.replace(needle,needle.replace('not (P in p','not (r3_allowed(p) or P in p'))
scope2={'__file__':str(source2),'__name__':'readonly_prior_module','r3_allowed':allowed_new};exec(compile(code2,str(source2),'exec'),scope2)
collected={};scope2['c'].write=lambda name,obj:collected.update(obj)
with contextlib.redirect_stdout(io.StringIO()):scope2['main']()
result=dict(status='PASS',phase_b=phase_b,r2=collected,prior_validator_sha256={source.name:hashlib.sha256(source.read_bytes()).hexdigest(),source2.name:hashlib.sha256(source2.read_bytes()).hexdigest()},adaptations=['Phase B output namespace extends exactly to committed R2 artifacts and authorized R3 artifacts','Phase B origin/main assertion expects verified authorized docs-only direct child; original business baseline remains unchanged','R2 output namespace extends exactly to authorized R3 artifacts','All prior business assertions unchanged; all old validator writes disabled'],old_artifact_writes=False)
c.write(P+'-legacy-regression.json',result)
print(json.dumps(dict(status='PASS',phase_b_status=phase_b['status'],r2_status=collected['status'],r5_bound_files_unchanged=phase_b['r5_bound_files_unchanged']),ensure_ascii=False))
