"""Root review of the five bounded official-access gaps; normalize only new research text."""
from pathlib import Path
import json, subprocess

D=Path(__file__).resolve().parent
ROOT=D.parents[1]
P='FUND-MANAGER-SITE-CLOSURE-20261017'
E=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')
def read(p):return json.loads(p.read_text('utf-8-sig'))
decisions=sum([read(D/(P+'-decisions-'+g+'.json')) for g in 'abc'],[])
pending={r['primary_code'] for r in decisions if r.get('review_state')!='CLOSED'}
assert pending=={'027125','027506','023234','159193','000824'}
source=sum([read(D/(P+'-bounded-'+g+'.json')) for g in ('a','c')],[])
records=[json.loads(s) for s in (E/'requests.jsonl').read_text('utf-8').split('\n') if s.strip()]
review=[]
for s in source:
    code=s['primary_code']
    if code not in pending:continue
    routes=s.get('attempted_paths',s.get('reasonable_attempted_paths',[]))
    # The three Yinhua codes share the same observed homepage route. Reuse its
    # recorded failure rather than requesting the same blocked host again.
    home='www.yhfund.com.cn' if code in {'027506','023234','159193'} else ('www.gthtzg.com' if code=='027125' else 'www.gtsfund.com.cn')
    attempts=[{k:m.get(k) for k in ('source_url','retrieved_at','HTTP_status','outcome','sha256','transport','error')} for m in records if home in m.get('source_url','')]
    assert routes and attempts
    gap=s.get('remaining_material_gap',s.get('remaining_real_gap'))
    assert gap and not s.get('untried_observed_necessary_urls',s.get('unattempted_observed_necessary_urls',[]))
    review.append(dict(primary_code=code,root_review_date='2026-10-17',reasonable_paths_reviewed=True,unresolved_reason='MANAGER_SITE_TECHNICAL_FAILURE',reviewed_routes=routes,shared_official_host_request_records=attempts,remaining_gap=gap,unattempted_observed_necessary_url=[],search_boundary=s.get('search_boundary',s.get('bounded_suggestion')),root_assessment='已复核精确代码及名称导航、既有EID材料、官网首页实际公开跳转与正常浏览器访问记录；当前未观察到尚未尝试且必要的真实产品/法律文件URL。官网技术失败或验证空白不能作为不存在产品、非目标或已证明身份变更的证据。保留本码，不猜测路径、不绕访问防护、不把次级EID单独提升为本轮官网主证。',follow_up_condition='官网正常公开产品/公告入口恢复，或取得管理人官方可复核的同码有效法律正文后重新审查。'))
assert {r['primary_code'] for r in review}==pending
(D/(P+'-bounded-review.json')).write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
# Only untracked/new research artifacts may be normalized. Never touch raw evidence
# or immutable input/prior waves, whose actual byte hashes must remain unchanged.
untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=ROOT,text=True).split('\n')
changed=[]
for rel in untracked:
    f=ROOT/rel
    if not f.is_file() or f.parent!=D or not (f.name.startswith(P) or f.name.startswith('FUND-FINAL-UNIVERSE-20260630.')):continue
    if f.suffix not in ('.json','.jsonl','.csv','.md','.py','.txt'):continue
    old=f.read_bytes();new=old.replace(b'\r\n',b'\n')
    if old!=new:f.write_bytes(new);changed.append(f.name)
print(json.dumps({'bounded_codes':sorted(pending),'normalized_new_research_files':len(changed)},ensure_ascii=False))
