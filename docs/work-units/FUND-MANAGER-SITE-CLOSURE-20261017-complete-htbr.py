"""Root reviewer supplement: four own-code official summaries, manually read pages 1-2."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';E=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')
logs=[json.loads(s) for s in (E/'requests.jsonl').read_text('utf-8').split('\n') if s.strip()]
specs={
'513130':('恒生科技指数','HANG_SENG_OTHER_INDEX','南方东英恒生科技指数ETF','2026-03-18'),
'513730':('新交所泛东南亚科技指数','SGX_OTHER_INDEX','南方东英新交所泛东南亚科技ETF','2026-03-18'),
'520830':('富时沙特阿拉伯指数','FTSE_OTHER_INDEX','南方东英沙特阿拉伯ETF','2026-03-18'),
'020515':('新交所泛东南亚科技指数','SGX_OTHER_INDEX','华泰柏瑞南方东英新交所泛东南亚科技交易型开放式指数证券投资基金（QDII）','2025-06-25')}
file=D/(P+'-decisions-b.json');rows=json.loads(file.read_text('utf-8'))
for r in rows:
    code=r['primary_code']
    if code not in specs:continue
    identity,family,etf,date=specs[code]
    m=next(x for x in reversed(logs) if x.get('outcome')=='SUCCESS' and x.get('document_kind')=='PDF' and code in x.get('primary_codes',[]))
    ext=json.loads(Path(m['extracted_path']).read_text('utf-8'));pages=ext['pages']
    assert code in pages[0]
    title=pages[0].split('编制日期')[0].strip().replace('\n','')
    a=dict(source_url=m['source_url'],raw_path=m['raw_path'],sha256=m['sha256'],source_document_type='OFFICIAL_MANAGER_PRODUCT_SUMMARY',source_document_title=title,document_date=date,effective_date='',retrieved_at=m['retrieved_at'])
    identity_quote=pages[0][:pages[0].find('其他')]
    if code=='020515':
        start=pages[1].index('本基金为华泰柏瑞');end=pages[1].index('本基金主要通过',start)
        task_quote=pages[1][start:end]
    else:
        start=pages[1].index('本基金的标的ETF');end=pages[1].index('主要投资策略',start)
        task_quote=pages[1][start:end]
    evidence=[dict(a,page_or_anchor='PDF physical page 1；产品概况、exact-code及正式名称',quote=identity_quote),dict(a,page_or_anchor='PDF physical page 2；指定目标ETF与最终标的指数（非持仓推断）',quote=task_quote)]
    prior=[e for e in r['evidence'] if e.get('sha256')!=m['sha256']]
    r['evidence']=evidence+prior
    r.update(review_state='CLOSED',final_status='NON_TARGET_PROVEN',fund_manager_name='华泰柏瑞基金管理有限公司',resolved_index_identity=identity,resolved_index_family=family,target_etf_name=etf,channel_status='PROVEN_OTC_ACCESSIBLE' if code=='020515' else 'EXCHANGE_ETF_PRIMARY_CREATION_REDEMPTION_NOT_RETAIL_OTC',unresolved_reason='',decision_reason='官网自身精确代码产品资料概要物理页1确认法律身份；物理页2明确指定目标ETF/最终'+identity+'，任务为该非目标指数体系。ETF法定指定关系来自投资范围/风险收益描述，而非持仓或benchmark关键词；与自身2026年中期报告互证。',cutoff_basis='截止日前正式概要与自身2026年中期法律正文一致。另本轮正常浏览当前同码官网产品概况仍直接载明相同最终指数和指定目标关系；未从基金经理履历中抽取其他基金。')
    if code=='020515':r['target_etf_code']='513730'
    else:r['foreign_target_etf_code_scope']='Official summary identifies the foreign ETF by legal name; no numeric code is inferred.'
    if not (Path(m['raw_path']).read_bytes().rstrip().endswith(b'%%EOF')):r['evidence_integrity_note']='Server PDF tail lacks a normal EOF marker; saved exact bytes/hash and recoverable physical pages 1-2 carry the cited proof; corroborated with own EID 2026 body, not described as a pristine complete PDF.'
file.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
need=D/(P+'-needs-b.json');needs=json.loads(need.read_text('utf-8'));need.write_text(json.dumps([x for x in needs if x['primary_code'] not in specs],ensure_ascii=False,indent=2),encoding='utf-8')
print('root supplemental CLOSED',','.join(specs))
