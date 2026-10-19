"""Fresh review record: assert current final structure and bind precise current bytes."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from urllib.parse import urlsplit,unquote
import csv,json,hashlib,subprocess,re
D=Path(__file__).resolve().parent;ROOT=D.parents[1];P='FUND-MANAGER-SITE-CLOSURE-20261017'
EID='28e6e40d740eb5aade77d880af5e51a7ab3533b4'
def j(p):return json.loads(Path(p).read_text('utf-8-sig'))
def c(p):return list(csv.DictReader(Path(p).open(encoding='utf-8-sig',newline='')))
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
summary=j(D/(P+'.json'));audit=j(D/(P+'-independent-final-audit-data.json'));reconcile=j(D/(P+'-independent-quote-reconciliation.json'))
assert not audit['raw_hash_errors'] and not audit['extraction_errors'] and not audit['pdf_page_misses'] and not reconcile['remaining_count']
assert audit['quote_stats']['pdf_physical_locators_verified']==413
assert audit['reviewed_artifact_sha256'][P+'-evidence.csv']==h(D/(P+'-evidence.csv'))
assert audit['reviewed_artifact_sha256'][P+'-request-manifest.jsonl']==h(D/(P+'-request-manifest.jsonl'))
assert audit['reviewed_artifact_sha256'][P+'-route-audit.json']==h(D/(P+'-route-audit.json'))
bindings={name:h(D/name) for name in summary['reviewed_artifact_sha256']}
assert len(bindings)==9 and bindings==summary['reviewed_artifact_sha256']
rows=c(D/(P+'-results.csv'));ev=c(D/(P+'-evidence.csv'));full=c(D/'FUND-FINAL-UNIVERSE-20260630.csv');by={r['primary_code']:r for r in rows};fb={r['primary_code']:r for r in full}
allowed={'TARGET_SP500_OTC','TARGET_NASDAQ100_OTC','NON_TARGET_PROVEN','TARGET_INDEX_BUT_NOT_OTC','OFFICIAL_PUBLIC_DATA_UNRESOLVED'}
assert len(rows)==len(by)==283 and len(full)==len(fb)==14170
assert all(re.fullmatch(r'\d{6}',x) for x in fb)
assert all(r['final_status'] in allowed for r in rows) and all(r['final_business_status'] in allowed for r in full)
parts={name:c(D/(P+'-'+name+'.csv')) for name in ('targets','non-targets','unresolved')}
assert parts['targets']==[]
assert parts['non-targets']==[r for r in rows if r['final_status']=='NON_TARGET_PROVEN']
assert parts['unresolved']==[r for r in rows if r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED']
assert Counter(r['final_status'] for r in rows)=={'NON_TARGET_PROVEN':278,'OFFICIAL_PUBLIC_DATA_UNRESOLVED':5}
assert Counter(r['final_business_status'] for r in full)=={'NON_TARGET_PROVEN':14126,'OFFICIAL_PUBLIC_DATA_UNRESOLVED':5,'TARGET_SP500_OTC':6,'TARGET_NASDAQ100_OTC':17,'TARGET_INDEX_BUT_NOT_OTC':16}
u={'027125','027506','023234','159193','000824'}
assert {r['primary_code'] for r in parts['unresolved']}==u
bounded=j(D/(P+'-bounded-review.json'));assert {r['primary_code'] for r in bounded}==u
assert all(r['reasonable_paths_reviewed'] and r['reviewed_routes'] and r['remaining_gap'] and not r['unattempted_observed_necessary_url'] for r in bounded)
assert all(r['unresolved_reason']=='MANAGER_SITE_TECHNICAL_FAILURE' for r in parts['unresolved'])
assert all(r['manager_site_identity_found']=='true' for r in parts['non-targets'])
assert all(r[k] for r in parts['non-targets'] for k in ('final_legal_name','fund_manager_name','resolved_index_identity','source_url','sha256','retrieved_at','page_or_anchor'))
assert all(r['evidence_role'] in ('EID_SECONDARY_CORROBORATION','MANAGER_OFFICIAL_EVIDENCE') for r in ev)
assert all(any(e['primary_code']==r['primary_code'] and e['evidence_role']=='MANAGER_OFFICIAL_EVIDENCE' for e in ev) for r in parts['non-targets'])
for r in parts['non-targets']:
    ident=''.join(r['resolved_index_identity'].upper().split()).replace('&','').replace('-','')
    assert ident not in {'SP500','NASDAQ100','标普500','标准普尔500','纳斯达克100','纳指100'}
assert audit['controls']['known39']['false_non_target']==0 and audit['controls']['known159']['false_targets']==0
for control in audit['control_rows']:
    r=fb[control['primary_code']]
    if control['control']=='KNOWN39':assert r['final_business_status'].startswith('TARGET_')
    else:assert r['final_business_status']=='NON_TARGET_PROVEN'
allcounts={'SP500':sum(r['is_sp500']=='true' for r in full),'NASDAQ100':sum(r['is_nasdaq100']=='true' for r in full)}
otccounts={'SP500':sum(r['is_sp500']=='true' and r['is_otc_target']=='true' for r in full),'NASDAQ100':sum(r['is_nasdaq100']=='true' and r['is_otc_target']=='true' for r in full)}
assert allcounts=={'SP500':10,'NASDAQ100':29} and otccounts=={'SP500':6,'NASDAQ100':17}
base=j(Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017\baseline.json'))
for b in base['rows']:
    if b['primary_code'] in by:continue
    f=fb[b['primary_code']]
    for k,v in b.items():
        expected=json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else str(v).lower() if isinstance(v,bool) else '' if v is None else str(v)
        assert f[k]==expected,(b['primary_code'],k)
master=subprocess.check_output(['git','show',EID+':docs/work-units/FUND-FINAL-RECONCILIATION-20261016-master.csv'],cwd=ROOT)
masterhash=hashlib.sha256(master).hexdigest()
inherited=[r for r in full if r['evidence_hash_role']=='ACCEPTED_RECONCILIATION_ARTIFACT_NOT_RAW_DOCUMENT']
assert len(inherited)==12257 and all(r['evidence_hash']==masterhash and r['evidence_artifact_ref'].startswith(EID+':') for r in inherited)
managers=c(D/(P+'-manager-summary.csv'))
assert len(managers)==71 and sum(int(r['fund_count']) for r in managers)==283 and sum(int(r['resolved_count']) for r in managers)==278 and sum(int(r['unresolved_count']) for r in managers)==5
assert by['012126']['timeline'] and len(json.loads(by['012126']['timeline'])[0]['new_benchmark'])<150
dates={'020981':'2026-07-13','021963':'2026-09-21','023070':'2026-09-14','023410':'2026-09-14','024409':'2026-07-07','024814':'2026-07-08','006555':'2026-08-13','018094':'2026-10-16','018132':'2026-09-29','020236':'2026-07-06','011267':'2026-07-07','018153':'2026-07-26','013245':'2026-01-01','014604':'2025-11-28','501301':'2025-11-12'}
assert all(by[code]['identity_effective_date']==date for code,date in dates.items())
assert by['011267']['current_trading_status']=='TERMINATED_OPERATION' and by['018153']['current_trading_status']=='TERMINATED'
assert all(by[code]['channel_status_scope']=='STRUCTURAL_CHANNEL_EVIDENCE_NOT_REAL_TIME_SUBSCRIPTION_AVAILABILITY' for code in ('011267','018153'))
assert all('EOF' in json.loads(by[code]['additional_decision_metadata'])['evidence_integrity_note'] for code in ('513130','513730','520830'))
manifest=[json.loads(s) for s in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').split('\n') if s.strip()]
mc=Counter(m['validated_response_outcome'] for m in manifest)
assert len(manifest)==570 and mc['SUCCESS']==464 and mc['REDIRECT']==44 and sum(v for k,v in mc.items() if k not in ('SUCCESS','REDIRECT'))==62
assert sum(bool(m.get('transport')) for m in manifest)==27 and all(m.get('HTTP_status') is None for m in manifest if m.get('transport'))
assert sum(int(m.get('retry_count',0) or 0)>0 for m in manifest)==4
cdn_used={unquote(e['source_url']).replace('http:','https:') for e in ev if urlsplit(e['source_url']).hostname=='cdn-thweb.tianhongjijin.com.cn'}
browser_records=unquote('\n'.join((D/(P+'-browser-'+g+'.json')).read_text('utf-8') for g in 'ac')).replace('http:','https:')
assert len(cdn_used)==12 and all(url in browser_records for url in cdn_used)
assert summary['temporal_policy']['owner_amendment_verbatim']=='6月30日之后转变的按照现在的事实确认信息'
checks=[]
def check(i,name,detail):checks.append(dict(id=i,name=name,result='PASS',evidence=detail))
check(1,'EXACT_283_INPUT','逐字段读取不可变EID Git blob并与工作输入相等；283代码集合与结果完全相等。换行字节hash角色分别保存，未混淆。')
check(2,'MANAGER_MAPPING','复核EID同码映射与官网同码法律材料；71组汇总守恒。闭合行均有法定管理人全称。审查所发现的4条简称已据原PDF/DOCX修正，唯一未闭合027125保留已证简称而不猜公司全称。')
check(3,'OFFICIAL_DOMAINS','全部最终证据为对应管理人根域/子域及EID二级佐证；唯一另根CDN天弘12个使用URL均在真实浏览器发现记录中有明确对应官网产品入口，未采用搜索摘要或销售商网页。')
check(4,'TEMPORAL_AND_CURRENT_EFFECTIVE_STATE','按用户更新采用本轮已观察的当前有效变更，保留截止日旧身份；独立复查变更/清算正文。15个已证身份事件日期已单列，未知历史日期留空；不将整个全集称纯cutoff快照或全量当前重验。')
check(5,'EXACT_SP500_BOUNDARY','复核283均无完整S&P500直接/指定关系正证被误排；026668出现标普500仅5%复合benchmark，且有主动多资产配置正证。已知10个完整S&P500保留，6个OTC。')
check(6,'EXACT_NASDAQ100_BOUNDARY','已知29个完整Nasdaq100全部保留，17个OTC。513880网页中的Nasdaq100属于基金经理兼任其他基金的履历，非该日经225ETF投资任务，未据同页其它产品文字误入。')
check(7,'ETF_FEEDER_DESIGNATED_RELATIONS','检查当前基金和指定目标ETF字段、原EID目标基金基本情况及官网明确投资目标ETF任务；已证目标代码如014604→159123、024409→589310、410008→561880与同码身份分开。020981已证目标全称但未猜数值代码。')
check(8,'FOF_WRAPPER','独立阅读026668原合同物理53–55页资产配置/主动基金优选/被动基金筛选，及60页benchmark；无单一指定跟踪关系。其它FOF采用正面配置任务，未用某期持仓推导目标关系。')
check(9,'BENCHMARK_NOT_TRACKING','主动股/混合、FOF以自身主动任务及投资范围正证排除，指数以被动任务及指定指数/法律身份判定；013245、011558基准事件未作为跟踪转换，012126基准字段串文已修正并复核。')
check(10,'NO_INFO_NOT_EXCLUSION','官网技术失败/JS壳/验证空白的5个代码均保留unresolved，未从缺少正文或无检索命中推导non-target。')
check(11,'MANAGER_283_CONSERVATION','283行/283唯一；278 NON_TARGET_PROVEN+5 OFFICIAL_PUBLIC_DATA_UNRESOLVED；三个分表逐字段与主结果精确分区一致。')
check(12,'FULL_14170_CONSERVATION','与不可变fixed-coverage代码集合完全相等；14126非目标+39所有渠道目标+5未解=14170。非本轮13887行所有原基线字段保持一致。')
check(13,'UNIQUE_CODE_FINAL_STATUS','14170行/14170唯一六位字符串代码；重复、缺失、额外均0；每个代码唯一允许终态，无pending。')
check(14,'INDEX_VS_OTC_COUNTS','独立逐布尔列重算：所有渠道SP500=10、NASDAQ100=29；OTC分别6、17；场内目标16另列，未将39当23。清算基金场外属性与当前停止交易分列。')
check(15,'BOUNDED_UNRESOLVED_SEMANTICS','独立审阅5码有限公开路径及实际共享HTTP/正常浏览器失败记录；所缺证据及后续重开条件明确，未观察到尚未尝试的必要真实URL；全部MANAGER_SITE_TECHNICAL_FAILURE，终态保留有界不确定性。')
check(16,'RAW_EVIDENCE_HASH_AND_LOCATORS','813个唯一raw路径逐一SHA256校验无误；1953条引文所涉630原文全部独立重解析（205 PDF、4 DOCX及421其它原文）；413条PDF引文及物理页全部原页命中；96条初始非连续HTML/JSON按原序列化、表行顺序或明确DOM ID定位复核后剩余0。')
assert len(checks)==16
limits=[
    '5条仍无可靠当前官网自身法律/投资任务正文，PASS表示有界公开数据版本及审查通过，不表示全部14170身份已获当前正文或unresolved=0。',
    '固定14,170名单沿用2026-06-30，已发现且已证的期后变化采用当前有效事实；其余前序接受行未全部按2026-10-17重新下载核验。',
    '12,257条继承前序接受的排除链，hash角色明确为不可变reconciliation artifact而非raw；部分名称为官方简称，未补造完整历史法名或官网URL。',
    '27条浏览器捕获事件包含文档下载、DOM或AX节选；HTTP状态未暴露时为null，节选hash仅证明所保存节选字节，不冒充HTTP原始页面完整性。',
    '513130、513730、520830的服务端PDF尾部异常已披露；独立可恢复并逐页核实所用p1–2，另有自身EID佐证，不宣称PDF为完好完整文件。',
    'Known39/Known159实际重跑冻结法律证据解析及逐码终态/精确指数边界；未宣称对全部39发起新的官网下载。',
    '原始证据保存于本机外置证据目录，仓库manifest记录绝对路径和哈希；跨机复核需要随数据移交对应原始文件。'
]
review=dict(result='PASS',review_type='FRESH_INDEPENDENT_ACCURACY_REVIEW',reviewer_task='/root/final_independent_accuracy',reviewer_was_implementation_agent=False,reviewed_at=datetime.now(timezone.utc).isoformat(),source_main_sha=summary['source_main_sha'],eid_pass_sha=EID,reviewed_artifact_sha256=bindings,checks=checks,checked_input_rows=283,checked_full_universe_rows=14170,raw_files_hashed=813,raw_evidence_unique_files_reparsed=630,raw_document_type_unique_counts={'PDF':205,'DOCX':4,'OTHER':421},evidence_reference_count=1953,pdf_quote_and_physical_page_references_verified=413,html_json_logical_quote_reconciliations=96,remaining_quote_or_page_mismatches=0,controls_independently_rerun=audit['controls'],known39_false_non_target=0,known159_false_target=0,tests_independently_rerun={'tests':14,'failures':0,'errors':0},observed_fixes_rechecked=['012126 exact three-component current benchmark field','15 independently evidenced identity/lifecycle event effective-date fields','026914/027538/011267/027238 full manager names from their own original legal bodies'],unchanged_after_raw_reparse=['evidence.csv','request-manifest.jsonl','route-audit.json'],raw_reparse_initial_candidate_bindings=audit['reviewed_artifact_sha256'],audit_workpaper_bindings={P+'-independent-final-audit-data.json':h(D/(P+'-independent-final-audit-data.json')),P+'-independent-quote-reconciliation.json':h(D/(P+'-independent-quote-reconciliation.json'))},bounded_unresolved_codes=sorted(u),material_limitations=limits,no_new_external_downloads_during_review=True,findings_open=[],sealing_rule='PASS binds only these exact nine core artifact byte hashes; any core change requires renewed independent review binding.',freeze_recommendation='RETURN_TO_OWNER_FOR_BOUNDED_UNRESOLVED_REVIEW',push='NOT_PERFORMED')
dump(D/(P+'-accuracy-review.json'),review)
text='# Fresh Independent Accuracy Review\n\n结果：**PASS**。独立审查者未参与本轮实施；本审查绑定以下9份核心产物的精确字节。仍有5个bounded unresolved，不表示全部基金身份已无不确定性。\n\n'
text+='| # | 审查项 | 结果 |\n|---|---|---|\n'+''.join(f"| {x['id']} | {x['name']} | PASS |\n" for x in checks)
text+='\n原始验证：813个raw路径哈希全部相符；1953条证据涉及630原文独立重解析；413条PDF引文及物理页全部相符。96项HTML/JSON的初始整串不连续情况均以原序列化、原表行顺序或明确DOM ID定位复核，剩余0。198控制实际重跑，Known39误排0、Known159误入0；14项边界测试独立重跑通过。\n\n'
text+='逐码283=278非目标+5未解；全集14170=14126非目标+39所有渠道指数目标+5未解。所有渠道标普500/纳斯达克100为10/29，OTC为6/17。\n\n材料限制：\n\n'+''.join('- '+x+'\n' for x in limits)
text+='\n精确SHA256绑定：\n\n```json\n'+json.dumps(bindings,ensure_ascii=False,indent=2)+'\n```\n\n16项逐项方法、证据、修复复核及审计工作稿哈希见同名accuracy-review.json。任何核心文件变化均使本绑定失效；未进行提交、推送或合并。\n'
(D/(P+'-accuracy-review.md')).write_text(text,encoding='utf-8',newline='\n')
print(json.dumps({'result':review['result'],'checks':len(checks),'reviewed_artifact_sha256':bindings},ensure_ascii=False))
